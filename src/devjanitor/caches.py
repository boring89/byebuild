"""Global (per-user) caches that package managers and toolchains keep.

Unlike project folders these live at fixed locations, so there is no marker
check: a location is offered only if it exists. Every entry here is safe to
delete because the owning tool re-downloads or rebuilds it on demand.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Tuple

from .targets import Target, _always


@dataclass(frozen=True)
class Cache:
    name: str
    ecosystem: str
    description: str
    # Called at scan time (not import time) so HOME and env vars are current.
    locations: Callable[[], List[Path]]


def _home(*parts: str) -> Path:
    return Path.home().joinpath(*parts)


def _xdg_cache(*parts: str) -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(_home(".cache"))
    return Path(base).joinpath(*parts)


def _mac_cache(*parts: str) -> Path:
    return _home("Library", "Caches", *parts)


def _win_local(*parts: str) -> List[Path]:
    base = os.environ.get("LOCALAPPDATA")
    return [Path(base).joinpath(*parts)] if base else []


def _cache_dirs(*parts: str) -> Callable[[], List[Path]]:
    """The usual cache folder for a tool on macOS, Linux and Windows."""
    return lambda: [_mac_cache(*parts), _xdg_cache(*parts), *_win_local(*parts)]


def _paths(*parts_list: Tuple[str, ...]) -> Callable[[], List[Path]]:
    return lambda: [_home(*parts) for parts in parts_list]


CACHES: List[Cache] = [
    # JavaScript
    Cache("npm cache", "node", "npm download cache", _paths((".npm", "_cacache"))),
    Cache("yarn cache", "node", "Yarn download cache",
          lambda: [_mac_cache("Yarn"), _xdg_cache("yarn"), *_win_local("Yarn", "Cache")]),
    Cache("pnpm store", "node", "pnpm content-addressable store",
          lambda: [_home("Library", "pnpm", "store"),
                   _home(".local", "share", "pnpm", "store"),
                   *_win_local("pnpm", "store")]),
    Cache("bun cache", "node", "Bun install cache", _paths((".bun", "install", "cache"))),
    Cache("deno cache", "node", "Deno module cache", _cache_dirs("deno")),
    Cache("playwright", "node", "Playwright browser downloads",
          lambda: [_mac_cache("ms-playwright"), _xdg_cache("ms-playwright"),
                   *_win_local("ms-playwright")]),
    Cache("electron", "node", "Electron binary downloads", _cache_dirs("electron")),
    # Python
    Cache("pip cache", "python", "pip download and wheel cache",
          lambda: [_mac_cache("pip"), _xdg_cache("pip"), *_win_local("pip", "Cache")]),
    Cache("uv cache", "python", "uv package cache",
          lambda: [_xdg_cache("uv"), *_win_local("uv", "cache")]),
    Cache("poetry cache", "python", "Poetry package cache", _cache_dirs("pypoetry")),
    # Rust
    Cache("cargo registry", "rust", "downloaded crate archives and sources",
          _paths((".cargo", "registry", "cache"), (".cargo", "registry", "src"))),
    Cache("cargo git", "rust", "git dependency checkouts",
          _paths((".cargo", "git", "checkouts"))),
    # Go
    Cache("go build cache", "go", "compiled package cache",
          lambda: [_mac_cache("go-build"), _xdg_cache("go-build"),
                   *_win_local("go-build")]),
    # JVM
    Cache("gradle caches", "jvm", "Gradle dependency and build cache",
          _paths((".gradle", "caches"))),
    Cache("maven repo", "jvm", "Maven local repository", _paths((".m2", "repository"))),
    # Apple
    Cache("xcode derived data", "ios", "Xcode build products and indexes",
          _paths(("Library", "Developer", "Xcode", "DerivedData"))),
    Cache("ios device support", "ios", "debug symbols, re-copied when a device connects",
          _paths(("Library", "Developer", "Xcode", "iOS DeviceSupport"))),
    Cache("cocoapods cache", "ios", "CocoaPods download cache", _cache_dirs("CocoaPods")),
    Cache("homebrew cache", "system", "downloaded bottles and source archives",
          _cache_dirs("Homebrew")),
    # Dart / Flutter
    Cache("pub cache", "dart", "Dart/Flutter package cache (run pub get afterwards)",
          lambda: [_home(".pub-cache"), *_win_local("Pub", "Cache")]),
    # PHP
    Cache("composer cache", "php", "Composer download cache",
          lambda: [_home(".composer", "cache"), _xdg_cache("composer"),
                   *_win_local("Composer")]),
]


def find_caches(ecosystems=None):
    """Yield ``(path, Target)`` for every cache location that exists."""
    seen = set()
    for cache in CACHES:
        if ecosystems and cache.ecosystem not in ecosystems:
            continue
        target = Target(cache.name, cache.ecosystem, cache.description, _always)
        for path in cache.locations():
            try:
                if path.is_symlink() or not path.is_dir():
                    continue
                key = path.resolve()
            except OSError:
                continue
            if key in seen:
                continue
            seen.add(key)
            yield path, target
