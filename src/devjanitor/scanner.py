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

# Directories that are never worth descending into.
SKIP_NAMES = {".git", ".hg", ".svn", ".Trash", ".cache", "System Volume Information"}

# Large, system-managed trees under the home directory. Walking them is slow
# and, on macOS, can trigger privacy permission prompts.
_HOME = Path.home()
SKIP_PATHS = {
    _HOME / "Library",
    _HOME / ".Trash",
    _HOME / "AppData",
    _HOME / ".local" / "share" / "Trash",
}
if sys.platform == "darwin":
    SKIP_PATHS |= {Path("/System"), Path("/Library"), Path("/private"), Path("/Volumes")}


@dataclass
class Found:
    path: Path
    target: Target
    size: int = 0
    last_activity: float = 0.0  # unix time of the newest change in the project
    errors: int = 0
    is_global: bool = False  # a per-user cache rather than a project folder
    extra: dict = field(default_factory=dict)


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
                if entry.name in SKIP_NAMES or path in SKIP_PATHS:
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
