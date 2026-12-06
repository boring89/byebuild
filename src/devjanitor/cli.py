"""Command-line interface for devjanitor."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import time
from pathlib import Path
from typing import List, Optional

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.prompt import Confirm, Prompt
from rich.table import Table

from . import __version__
from .caches import CACHES, find_caches
from .scanner import Found, find_targets, group_scattered, measure
from .targets import TARGETS
from .utils import display_path, human_size, parse_selection, parse_size, time_ago

console = Console()
err = Console(stderr=True)

ECOSYSTEMS = sorted({t.ecosystem for t in TARGETS} | {c.ecosystem for c in CACHES})

ECO_STYLE = {
    "node": "green", "python": "yellow", "rust": "red", "jvm": "magenta",
    "dart": "cyan", "ios": "blue", "elixir": "bright_magenta",
    "dotnet": "bright_blue", "terraform": "bright_cyan", "go": "bright_cyan",
    "php": "bright_blue", "system": "white",
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="devjanitor",
        description="Find and delete dependency folders, build output and caches "
                    "(node_modules, .venv, target, __pycache__, ...) to free disk space.",
        epilog="examples:\n"
               "  devjanitor ~/code                  scan and pick what to delete\n"
               "  devjanitor ~/code --older-than 90  only projects untouched for 90 days\n"
               "  devjanitor . --only node,python -n list without deleting\n"
               "  devjanitor --global                package manager and Xcode caches\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("paths", nargs="*", metavar="PATH",
                   help="directories to scan (default: current directory, "
                        "or none with --global)")
    p.add_argument("-g", "--global", dest="global_", action="store_true",
                   help="also clean per-user caches: npm, pip, cargo, gradle, "
                        "Xcode DerivedData, ...")
    p.add_argument("-o", "--older-than", type=int, metavar="DAYS",
                   help="only show projects with no changes for DAYS days "
                        "(global caches are always shown)")
    p.add_argument("-m", "--min-size", type=parse_size, default=0, metavar="SIZE",
                   help="hide entries smaller than SIZE, e.g. 50MB")
    p.add_argument("--only", metavar="LIST",
                   help=f"comma-separated ecosystems: {','.join(ECOSYSTEMS)}")
    p.add_argument("-n", "--dry-run", action="store_true",
                   help="list what would be cleaned, delete nothing")
    p.add_argument("-y", "--yes", action="store_true",
                   help="delete everything found without asking")
    p.add_argument("--json", action="store_true",
                   help="print results as JSON (implies --dry-run)")
    p.add_argument("--list-targets", action="store_true",
                   help="show every directory type devjanitor recognises")
    p.add_argument("-V", "--version", action="version", version=f"devjanitor {__version__}")
    return p


def print_targets() -> None:
    table = Table(title="Recognised directories", header_style="bold")
    table.add_column("Directory")
    table.add_column("Ecosystem")
    table.add_column("What it is")
    for t in TARGETS:
        style = ECO_STYLE.get(t.ecosystem, "")
        table.add_row(t.dir_name, f"[{style}]{t.ecosystem}[/]", t.description)
    console.print(table)
    table = Table(title="Global caches (--global)", header_style="bold")
    table.add_column("Cache")
    table.add_column("Ecosystem")
    table.add_column("What it is")
    for c in CACHES:
        style = ECO_STYLE.get(c.ecosystem, "")
        table.add_row(c.name, f"[{style}]{c.ecosystem}[/]", c.description)
    console.print(table)


def scan(roots: List[Path], ecosystems: Optional[set],
         include_global: bool = False) -> List[Found]:
    found: List[Found] = []
    if include_global:
        for path, target in find_caches(ecosystems):
            found.append(Found(path=path, target=target, is_global=True))
    dirs_seen = 0
    with console.status("[bold]Scanning…", spinner="dots") as status:
        def on_dir(path: str) -> None:
            nonlocal dirs_seen
            dirs_seen += 1
            if dirs_seen % 200 == 0:
                status.update(f"[bold]Scanning…[/] {dirs_seen:,} folders, "
                              f"{len(found)} found  [dim]{path[-60:]}[/]")

        for item in find_targets(roots, ecosystems, on_dir):
            found.append(item)

    if not found:
        return found

    with Progress(SpinnerColumn(), TextColumn("[bold]Measuring"), BarColumn(),
                  TextColumn("{task.completed}/{task.total}"),
                  console=console, transient=True) as progress:
        task = progress.add_task("measure", total=len(found))
        measure(found, on_done=lambda _: progress.advance(task))
    return found


def render(items: List[Found], root: Optional[Path]) -> None:
    table = Table(header_style="bold", show_edge=False, pad_edge=False)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Path", overflow="fold")
    table.add_column("Type")
    table.add_column("Size", justify="right")
    table.add_column("Last activity", justify="right", style="dim")
    biggest = items[0].size if items else 1
    for i, item in enumerate(items, 1):
        style = ECO_STYLE.get(item.target.ecosystem, "")
        size_style = "bold red" if item.size >= max(biggest * 0.5, 500 * 1024**2) else ""
        kind = item.target.dir_name
        if item.members:
            kind += f" [dim]×{item.count}[/]"
        table.add_row(
            str(i),
            display_path(item.path, root),
            f"[{style}]{kind}[/]",
            f"[{size_style}]{human_size(item.size)}[/]" if size_style else human_size(item.size),
            time_ago(item.last_activity),
        )
    console.print(table)
    total = sum(i.size for i in items)
    count = sum(i.count for i in items)
    noun = "directory" if count == 1 else "directories"
    console.print(f"\n[bold]{count}[/] {noun}, "
                  f"[bold green]{human_size(total)}[/] reclaimable\n")


def _make_writable_and_retry(func, path, _exc_info):
    # Some tools write read-only files (Go modules, git objects on Windows).
    # Make the file and its folder writable, then try once more.
    os.chmod(os.path.dirname(path), stat.S_IRWXU)
    if os.path.lexists(path) and not os.path.islink(path):
        os.chmod(path, stat.S_IRWXU)
    func(path)


def delete(items: List[Found]) -> int:
    freed = 0
    failed = []
    with Progress(SpinnerColumn(), TextColumn("[bold]Deleting"), BarColumn(),
                  TextColumn("{task.description}"), console=console,
                  transient=True) as progress:
        task = progress.add_task("", total=len(items))
        for item in items:
            progress.update(task, description=item.path.name)
            ok = True
            # A grouped row deletes its member folders, never item.path itself.
            for path in item.paths_to_delete:
                try:
                    if sys.version_info >= (3, 12):
                        shutil.rmtree(path, onexc=_make_writable_and_retry)
                    else:
                        shutil.rmtree(path, onerror=_make_writable_and_retry)
                except OSError as exc:
                    failed.append((path, exc))
                    ok = False
            if ok:
                freed += item.size
            progress.advance(task)
    for path, exc in failed:
        err.print(f"[red]✗ could not delete {path}: {exc}[/]")
    return freed


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    if args.list_targets:
        print_targets()
        return 0

    ecosystems = None
    if args.only:
        ecosystems = {e.strip().lower() for e in args.only.split(",") if e.strip()}
        unknown = ecosystems - set(ECOSYSTEMS)
        if unknown:
            err.print(f"[red]Unknown ecosystem(s): {', '.join(sorted(unknown))}. "
                      f"Choose from: {', '.join(ECOSYSTEMS)}[/]")
            return 2

    paths = args.paths or ([] if args.global_ else ["."])
    roots = []
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.is_dir():
            err.print(f"[red]Not a directory: {raw}[/]")
            return 2
        roots.append(path.resolve())

    started = time.monotonic()
    items = scan(roots, ecosystems, include_global=args.global_)

    if args.older_than is not None:
        cutoff = time.time() - args.older_than * 86400
        items = [i for i in items
                 if i.is_global or (i.last_activity and i.last_activity < cutoff)]

    if args.json:
        # One entry per directory: scripts get exact paths, never groups.
        items = [i for i in items if i.size >= args.min_size]
        items.sort(key=lambda i: i.size, reverse=True)
        print(json.dumps([{
            "path": str(i.path), "type": i.target.dir_name,
            "ecosystem": i.target.ecosystem, "bytes": i.size,
            "last_activity": i.last_activity, "global": i.is_global,
        } for i in items], indent=2))
        return 0

    items = group_scattered(items, roots)
    items = [i for i in items if i.size >= args.min_size]
    items.sort(key=lambda i: i.size, reverse=True)

    elapsed = time.monotonic() - started
    if not items:
        console.print(f"[green]✨ Nothing to clean[/] [dim](scanned in {elapsed:.1f}s)[/]")
        return 0

    root = roots[0] if len(roots) == 1 else None
    render(items, root)

    if args.dry_run:
        return 0

    if args.yes:
        chosen = items
    else:
        if not sys.stdin.isatty():
            err.print("[yellow]Not a terminal: pass --yes to delete, or --dry-run to list.[/]")
            return 1
        while True:
            answer = Prompt.ask("Delete which? [dim](e.g. 1,3-5 · all · enter to quit)[/]",
                                default="", show_default=False)
            try:
                indexes = parse_selection(answer, len(items))
                break
            except ValueError as exc:
                err.print(f"[red]{exc}[/]")
        if not indexes:
            console.print("Nothing deleted.")
            return 0
        chosen = [items[i] for i in indexes]
        size = human_size(sum(i.size for i in chosen))
        count = sum(i.count for i in chosen)
        if not Confirm.ask(f"Permanently delete [bold]{count}[/] directories "
                           f"([bold]{size}[/])?", default=False):
            console.print("Nothing deleted.")
            return 0

    freed = delete(chosen)
    console.print(f"\n[bold green]✨ You freed {human_size(freed)}![/] "
                  "[dim]Reinstall anytime with npm install / pip install / cargo build.[/]",
                  highlight=False)
    return 0


def run() -> None:
    try:
        # Legacy Windows code pages can't encode ✨ or box-drawing characters;
        # replace them instead of crashing when output is redirected.
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(errors="replace")
            except (AttributeError, ValueError):
                pass
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        err.print("\n[dim]Interrupted, nothing more deleted.[/]")
        sys.exit(130)
