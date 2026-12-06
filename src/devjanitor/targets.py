"""Definitions of the directories devjanitor knows how to clean.

Every target has a directory name and a check that must pass before the
directory is reported. The checks look for a marker file (``package.json``,
``Cargo.toml``, ``pyvenv.cfg`` ...) so that a random folder that happens to be
called ``target`` or ``build`` is never offered for deletion.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional


def _always(path: Path) -> bool:
    return True


def _parent_has(*names: str) -> Callable[[Path], bool]:
    def check(path: Path) -> bool:
        parent = path.parent
        return any((parent / name).exists() for name in names)

    return check


def _parent_has_glob(pattern: str) -> Callable[[Path], bool]:
    def check(path: Path) -> bool:
        return any(path.parent.glob(pattern))

    return check


def _contains(*names: str) -> Callable[[Path], bool]:
    def check(path: Path) -> bool:
        return any((path / name).exists() for name in names)

    return check


@dataclass(frozen=True)
class Target:
    dir_name: str
    ecosystem: str
    description: str
    check: Callable[[Path], bool]

    def matches(self, path: Path) -> bool:
        if path.name != self.dir_name:
            return False
        try:
            return self.check(path)
        except OSError:
            return False


_JS = ("package.json",)

TARGETS: List[Target] = [
    # Node / JavaScript
    Target("node_modules", "node", "npm / yarn / pnpm dependencies", _always),
    Target(".next", "node", "Next.js build output", _parent_has(*_JS)),
    Target(".nuxt", "node", "Nuxt build output", _parent_has(*_JS)),
    Target(".svelte-kit", "node", "SvelteKit build output", _parent_has(*_JS)),
    Target(".turbo", "node", "Turborepo cache", _parent_has(*_JS)),
    Target(".parcel-cache", "node", "Parcel cache", _parent_has(*_JS)),
    Target(".angular", "node", "Angular CLI cache", _parent_has("angular.json")),
    # Python
    Target(".venv", "python", "virtual environment", _contains("pyvenv.cfg")),
    Target("venv", "python", "virtual environment", _contains("pyvenv.cfg")),
    Target("__pycache__", "python", "bytecode cache", _always),
    Target(".pytest_cache", "python", "pytest cache", _always),
    Target(".mypy_cache", "python", "mypy cache", _always),
    Target(".ruff_cache", "python", "ruff cache", _always),
    Target(".tox", "python", "tox environments", _always),
    Target(".nox", "python", "nox environments", _always),
    # Rust
    Target("target", "rust", "cargo build output", _parent_has("Cargo.toml")),
    # JVM
    Target("build", "jvm", "Gradle build output",
           _parent_has("build.gradle", "build.gradle.kts")),
    Target(".gradle", "jvm", "Gradle project cache",
           _parent_has("build.gradle", "build.gradle.kts", "settings.gradle",
                       "settings.gradle.kts")),
    # (Maven's output dir is also called "target", checked separately below.)
    # Dart / Flutter
    Target(".dart_tool", "dart", "Dart tool cache", _parent_has("pubspec.yaml")),
    # iOS
    Target("Pods", "ios", "CocoaPods dependencies", _parent_has("Podfile")),
    # Elixir
    Target("_build", "elixir", "Mix build output", _parent_has("mix.exs")),
    Target("deps", "elixir", "Mix dependencies", _parent_has("mix.exs")),
    # .NET
    Target("obj", "dotnet", ".NET intermediate output",
           _parent_has_glob("*.*proj")),
    # Terraform
    Target(".terraform", "terraform", "providers and modules",
           _parent_has_glob("*.tf")),
]

# Maven also builds into "target"; share the dir name with a second check.
TARGETS.append(Target("target", "jvm", "Maven build output", _parent_has("pom.xml")))

TARGETS_BY_NAME: Dict[str, List[Target]] = {}
for _t in TARGETS:
    TARGETS_BY_NAME.setdefault(_t.dir_name, []).append(_t)

ECOSYSTEMS = sorted({t.ecosystem for t in TARGETS})


def match(path: Path, ecosystems: Optional[set] = None) -> Optional[Target]:
    """Return the target ``path`` is an instance of, or ``None``."""
    for target in TARGETS_BY_NAME.get(path.name, ()):
        if ecosystems and target.ecosystem not in ecosystems:
            continue
        if target.matches(path):
            return target
    return None
