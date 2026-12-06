# byebuild 🧹

[![CI](https://github.com/boring89/byebuild/actions/workflows/ci.yml/badge.svg)](https://github.com/boring89/byebuild/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/byebuild)](https://pypi.org/project/byebuild/)
[![Python](https://img.shields.io/pypi/pyversions/byebuild)](https://pypi.org/project/byebuild/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Find the projects you forgot about and delete their `node_modules`, `.venv`, `target/` and build output. Every language, one command.**

![byebuild demo](demo/demo.gif)

```console
$ byebuild ~/code --older-than 90
 # ┃ Path                       ┃ Type         ┃     Size ┃ Last activity
━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━
 1 │ ml-experiments/.venv       │ .venv        │   2.1 GB │  5 months ago
 2 │ old-hackathon/node_modules │ node_modules │   1.2 GB │   2 years ago
 3 │ rust-playground/target     │ target       │ 890.3 MB │  8 months ago
 4 │ portfolio-v1/.next         │ .next        │ 412.7 MB │    1 year ago
 5 │ flutter-todo/.dart_tool    │ .dart_tool   │ 301.5 MB │  7 months ago
 …

23 directories, 9.4 GB reclaimable

Delete which? (e.g. 1,3-5 · all · enter to quit): all
Permanently delete 23 directories (9.4 GB)? [y/n]: y

✨ You freed 9.4 GB!
```

## Why

Every side project leaves hundreds of MB of dependencies and build output behind, long after you stopped working on it. byebuild walks your code folders, finds those leftovers **in every ecosystem** (Node, Python, Rust, Java/Kotlin, Flutter, iOS, Elixir, .NET, Terraform), and shows **when each project was last touched**, so you can clear out the dead ones and leave active work alone.

- [npkill](https://github.com/voidcosmos/npkill) only handles `node_modules`.
- Cache cleaners only clear global caches, not the folders inside your projects.
- byebuild does projects first and global caches too (`--global`: npm, pip, cargo, Gradle, Xcode DerivedData, ...).

## Install

```bash
pipx install byebuild      # or: uv tool install byebuild
```

> **Renamed:** byebuild was published as `devjanitor` until 0.1.3. If you installed it under that name: `pipx uninstall devjanitor && pipx install byebuild`.

Or run it once without installing:

```bash
uvx byebuild ~/code
```

## Usage

```bash
byebuild                       # scan the current directory
byebuild ~/code ~/work         # scan several places
byebuild --global              # npm/pip/cargo/gradle caches, Xcode DerivedData, ...
byebuild ~/code -g             # projects and global caches together
byebuild ~/code -o 90          # only projects untouched for 90+ days
byebuild ~/code -m 100MB       # hide anything smaller than 100 MB
byebuild ~/code --only node    # only node_modules, .next, npm cache, ...
byebuild ~/code -n             # dry run: list, never delete
byebuild ~/code --json         # machine-readable output
byebuild --list-targets        # everything byebuild recognises
```

## What it cleans

### Project folders

| Ecosystem | Directories |
|---|---|
| Node | `node_modules`, `.next`, `.nuxt`, `.svelte-kit`, `.turbo`, `.parcel-cache`, `.angular` |
| Python | `.venv`, `venv`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.tox`, `.nox` |
| Rust | `target` |
| JVM | `build`, `.gradle` (Gradle), `target` (Maven) |
| Flutter / Dart | `.dart_tool` |
| iOS | `Pods` |
| Elixir | `_build`, `deps` |
| .NET | `obj` |
| Terraform | `.terraform` |

### Global caches (`--global`)

| Ecosystem | Caches |
|---|---|
| Node | npm, Yarn, pnpm store, Bun, Deno, Playwright browsers, Electron |
| Python | pip, uv, Poetry |
| Rust | cargo registry, cargo git checkouts |
| Go | build cache |
| JVM | Gradle caches, Maven `~/.m2/repository` |
| Apple | Xcode DerivedData, iOS DeviceSupport, CocoaPods, Homebrew |
| Dart / Flutter | pub cache |
| PHP | Composer |

Locations follow each tool's defaults on macOS, Linux (`$XDG_CACHE_HOME`) and Windows (`%LOCALAPPDATA%`).

## Safety first

Deleting folders is serious, so byebuild is careful:

- **Marker checks.** A folder named `target` is only offered if a `Cargo.toml` or `pom.xml` sits next to it. `.venv` must contain `pyvenv.cfg`. `build` needs a Gradle file. A random folder that happens to share a name is never touched.
- **Leaves installed software alone.** The `node_modules` inside `~/.vscode/extensions`, `~/.nvm` or a package's `site-packages` belong to programs you installed, so tool folders in your home directory (`~/.vscode`, `~/.nvm`, `~/.local`, `~/Library`, Conda installs, ...) are skipped unless you scan them explicitly.
- **Never follows symlinks**, and skips `.git` and system folders.
- **One row per project for `__pycache__`**, so a big Python repo shows up as `__pycache__ ×118` instead of 118 rows. Deleting it removes only those cache folders.
- **Nothing is deleted without your choice and a final `y/N` confirmation** (unless you pass `--yes`).
- **"Last activity" ignores the junk folder itself**, so a fresh `npm install` won't make a 2-year-old project look recent.

Everything byebuild removes is rebuilt or re-downloaded on demand by `npm install`, `pip install`, `cargo build` and friends.

## Contributing

Missing an ecosystem? Adding one is a single line in [`src/byebuild/targets.py`](src/byebuild/targets.py) (project folders) or [`src/byebuild/caches.py`](src/byebuild/caches.py) (global caches). PRs welcome!

```bash
git clone https://github.com/boring89/byebuild && cd byebuild
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

If byebuild freed some space for you, a ⭐ would make my day!

## License

MIT
