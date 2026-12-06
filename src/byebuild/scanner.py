"""Walk directory trees, find cleanable directories and measure them."""

from __future__ import annotations

import os
import stat
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Optional, Set

from .targets import Target, match

# Directories that are never worth descending into. Installed packages
# (site-packages) can ship their own node_modules that are not regenerable.
SKIP_NAMES = {".git", ".hg", ".svn", ".Trash", ".cache", "System Volume Information",
              "site-packages", "dist-packages"}

# Folders directly in the home directory that belong to tools, not to the
# user's projects. The node_modules inside ~/.vscode/extensions or
# ~/.nvm/versions are part of installed software: deleting them breaks it.
# Hidden folders (~/.vscode, ~/.nvm, ~/.local, ~/.cursor, ...) are skipped too.
HOME_SKIP_NAMES = {"Library", "AppData", "Applications", "go", "miniconda3",
                   "anaconda3", "miniforge3", "mambaforge", "opt"}

SYSTEM_SKIP_PATHS = set()
if sys.platform == "darwin":
    SYSTEM_SKIP_PATHS = {Path("/System"), Path("/Library"), Path("/private"),
                         Path("/Volumes"), Path("/Applications")}


def is_tool_managed(path: Path, home: Path) -> bool:
    """True for folders that installed software owns, which are never scanned
    unless the user passes them as a root explicitly."""
    if path.name in SKIP_NAMES or path in SYSTEM_SKIP_PATHS:
        return True
    if path.parent == home:
        return path.name.startswith(".") or path.name in HOME_SKIP_NAMES
    return False


@dataclass
class Found:
    path: Path
    target: Target
    size: int = 0
    last_activity: float = 0.0  # unix time of the newest change in the project
    errors: int = 0
    is_global: bool = False  # a per-user cache rather than a project folder
    # For a grouped row: the directories that are actually deleted. ``path``
    # is then the project they belong to and must never be deleted itself.
    members: List[Path] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def paths_to_delete(self) -> List[Path]:
        return self.members or [self.path]

    @property
    def count(self) -> int:
        return len(self.members) or 1


# Small directories that projects scatter by the dozen. Each project's copies
# are shown as one row instead of one row per folder.
GROUPED_NAMES = {"__pycache__"}

PROJECT_MARKERS = (".git", "pyproject.toml", "setup.py", "setup.cfg",
                   "requirements.txt", "package.json", "Cargo.toml", "go.mod")


def project_root(path: Path, stop: Path, cache: dict) -> Path:
    """Nearest ancestor of ``path`` (up to ``stop``) that looks like a project."""
    current = path.parent
    walked = []
    while True:
        if current in cache:
            result = cache[current]
            break
        walked.append(current)
        if any((current / m).exists() for m in PROJECT_MARKERS):
            result = current
            break
        if current == stop or current.parent == current:
            # No project marker: group under the top-level folder of the
            # scan root rather than lumping everything into the root itself.
            result = walked[-2] if len(walked) >= 2 else stop
            break
        current = current.parent
    for p in walked:
        if p != stop:  # the root's answer depends on which child we came from
            cache[p] = result
    return result


def group_scattered(items: List[Found], roots: List[Path]) -> List[Found]:
    """Merge the GROUPED_NAMES folders of each project into one row."""
    cache: dict = {}
    groups: dict = {}
    result: List[Found] = []
    for item in items:
        if item.is_global or item.target.dir_name not in GROUPED_NAMES:
            result.append(item)
            continue
        stop = next((r for r in roots if r == item.path or r in item.path.parents),
                    item.path.parent)
        key = (project_root(item.path, stop, cache), item.target.dir_name)
        groups.setdefault(key, []).append(item)
    for (project, _), members in groups.items():
        if len(members) == 1:
            result.append(members[0])
            continue
        result.append(Found(
            path=project,
            target=members[0].target,
            size=sum(m.size for m in members),
            last_activity=max(m.last_activity for m in members),
            errors=sum(m.errors for m in members),
            members=sorted(m.path for m in members),
        ))
    return result


def _disk_usage(st: os.stat_result) -> int:
    # st_blocks reflects the space actually freed on deletion (sparse files,
    # small files rounded up to a block). Not available on Windows.
    blocks = getattr(st, "st_blocks", None)
    if blocks is not None:
        return blocks * 512
    return st.st_size


def dir_size(path: Path) -> tuple:
    """Return ``(bytes, error_count)`` for everything under ``path``.

    Symlinks are counted but not followed. Hard-linked files are counted once
    (except on Windows, where scandir() reports no link count).
    """
    total = 0
    errors = 0
    seen_inodes: Set[tuple] = set()
    stack = [str(path)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        errors += 1
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(entry.path)
                        total += _disk_usage(st)
                        continue
                    if st.st_nlink > 1:
                        key = (st.st_dev, st.st_ino)
                        if key in seen_inodes:
                            continue
                        seen_inodes.add(key)
                    total += _disk_usage(st)
        except OSError:
            errors += 1
    return total, errors


def last_activity(project_dir: Path, exclude: Path) -> float:
    """Newest mtime among the entries directly inside ``project_dir``.

    The cleanable directory itself is excluded: installing dependencies
    should not make a long-abandoned project look recently active.
    """
    newest = 0.0
    try:
        with os.scandir(project_dir) as it:
            for entry in it:
                if entry.name == exclude.name or entry.name in SKIP_NAMES - {".git"}:
                    continue
                try:
                    newest = max(newest, entry.stat(follow_symlinks=False).st_mtime)
                except OSError:
                    pass
    except OSError:
        pass
    if not newest:
        # Nothing else in the project folder: fall back to the folder itself.
        try:
            newest = exclude.stat().st_mtime
        except OSError:
            pass
    return newest


def newest_child_mtime(path: Path) -> float:
    """Newest mtime of ``path`` and the entries directly inside it."""
    try:
        newest = path.stat().st_mtime
    except OSError:
        return 0.0
    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    newest = max(newest, entry.stat(follow_symlinks=False).st_mtime)
                except OSError:
                    pass
    except OSError:
        pass
    return newest


def find_targets(
    roots: Iterable[Path],
    ecosystems: Optional[Set[str]] = None,
    on_dir: Optional[Callable[[str], None]] = None,
) -> Iterator[Found]:
    """Yield every cleanable directory below ``roots`` (no sizes yet).

    Matched directories are not descended into, so ``node_modules`` nested
    inside ``node_modules`` is reported only once, as part of its parent.
    """
    seen: Set[str] = set()
    try:
        home = Path.home().resolve()
    except (OSError, RuntimeError):
        home = Path("/nonexistent")
    for root in roots:
        root = Path(root).expanduser().resolve()
        stack = [root]
        while stack:
            current = stack.pop()
            key = str(current)
            if key in seen:
                continue
            seen.add(key)
            if on_dir:
                on_dir(key)
            try:
                entries = list(os.scandir(current))
            except OSError:
                continue
            for entry in entries:
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                path = Path(entry.path)
                target = match(path, ecosystems)
                if target is not None:
                    yield Found(path=path, target=target)
                    continue
                if is_tool_managed(path, home):
                    continue
                stack.append(path)


def measure(found: List[Found], workers: int = 8,
            on_done: Optional[Callable[[Found], None]] = None) -> List[Found]:
    """Fill in size and last activity for every item, in parallel."""

    def work(item: Found) -> Found:
        item.size, item.errors = dir_size(item.path)
        if item.is_global:
            item.last_activity = newest_child_mtime(item.path)
        else:
            item.last_activity = last_activity(item.path.parent, item.path)
        return item

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for item in pool.map(work, found):
            if on_done:
                on_done(item)
    return found
