"""Small parsing and formatting helpers."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import List, Optional

_UNITS = ["B", "KB", "MB", "GB", "TB"]
_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT]?)i?B?\s*$", re.IGNORECASE)


def human_size(n: float) -> str:
    for unit in _UNITS:
        if abs(n) < 1024 or unit == _UNITS[-1]:
            if unit == "B":
                return f"{int(n)} B"
            return f"{n:.1f} {unit}"
        n /= 1024
    raise AssertionError("unreachable")


def parse_size(text: str) -> int:
    """Parse ``"500MB"``, ``"1.5G"``, ``"200k"`` or ``"1024"`` into bytes."""
    m = _SIZE_RE.match(text)
    if not m:
        raise ValueError(f"invalid size: {text!r} (try 100MB or 1.5GB)")
    number, unit = float(m.group(1)), m.group(2).upper()
    power = " KMGT".index(unit) if unit else 0
    return int(number * 1024 ** power)


def time_ago(timestamp: float, now: Optional[float] = None) -> str:
    if not timestamp:
        return "unknown"
    seconds = max(0.0, (now or time.time()) - timestamp)
    for limit, unit_seconds, name in (
        (60, 1, "second"),
        (3600, 60, "minute"),
        (86400, 3600, "hour"),
        (86400 * 30, 86400, "day"),
        (86400 * 365, 86400 * 30, "month"),
        (float("inf"), 86400 * 365, "year"),
    ):
        if seconds < limit:
            value = int(seconds // unit_seconds)
            if name == "second" and value < 10:
                return "just now"
            return f"{value} {name}{'' if value == 1 else 's'} ago"
    raise AssertionError("unreachable")


def parse_selection(text: str, count: int) -> List[int]:
    """Turn ``"1,3-5"``, ``"all"`` or ``""`` into sorted 0-based indexes.

    Raises ``ValueError`` on anything out of range or malformed.
    """
    text = text.strip().lower()
    if text in ("", "none", "n", "q"):
        return []
    if text in ("all", "a", "*"):
        return list(range(count))
    chosen = set()
    for part in re.split(r"[,\s]+", text):
        if not part:
            continue
        if "-" in part:
            lo_s, _, hi_s = part.partition("-")
            lo, hi = int(lo_s), int(hi_s)
            if lo > hi:
                lo, hi = hi, lo
        else:
            lo = hi = int(part)
        if lo < 1 or hi > count:
            raise ValueError(f"{part} is out of range (1-{count})")
        chosen.update(range(lo - 1, hi))
    return sorted(chosen)


def display_path(path: Path, root: Optional[Path] = None) -> str:
    """Show ``path`` relative to the scan root, or with ``~`` for home."""
    if root is not None:
        try:
            rel = path.relative_to(root)
            return str(rel) if str(rel) != "." else str(path)
        except ValueError:
            pass
    home = Path.home()
    try:
        return "~/" + str(path.relative_to(home))
    except ValueError:
        return str(path)
