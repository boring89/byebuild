# devsweep 🧹

**Find and delete `node_modules`, `.venv`, `target/` and other dev junk across all your projects. Get your disk space back in seconds.**

<!-- Record with: vhs demo.tape  ->  demo.gif -->
![devsweep demo](demo.gif)

```console
$ devsweep ~/code
 #  Path                          Type           Size  Last activity
 1  old-hackathon/node_modules    node_modules  1.2 GB  2 years ago
 2  rust-playground/target        target        890.3 MB  8 months ago
 3  ml-experiments/.venv          .venv         2.1 GB  5 months ago
 ...

24 directories, 11.4 GB reclaimable

Delete which? (e.g. 1,3-5 · all · enter to quit): all
Permanently delete 24 directories (11.4 GB)? [y/n]: y

✨ You freed 11.4 GB!
```

## Why

Every side project leaves behind hundreds of MB of dependencies and build output. Tools like `npkill` only handle Node. **devsweep cleans every ecosystem in one pass**: Node, Python, Rust, Java/Kotlin, Flutter, iOS, Elixir, .NET and Terraform.

## Install

```bash
pipx install devsweep      # or: uv tool install devsweep
```

Or run it once without installing:

```bash
uvx devsweep ~/code
```

## Usage

```bash
devsweep                       # scan the current directory
devsweep ~/code ~/work         # scan several places
devsweep ~/code -o 90          # only projects untouched for 90+ days
devsweep ~/code -m 100MB       # hide anything smaller than 100 MB
devsweep ~/code --only node    # only node_modules, .next, ...
devsweep ~/code -n             # dry run: list, never delete
devsweep ~/code --json         # machine-readable output
devsweep --list-targets        # everything devsweep recognises
```

## What it cleans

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

## Safety first

Deleting folders is serious, so devsweep is careful:

- **Marker checks.** A folder named `target` is only offered if a `Cargo.toml` or `pom.xml` sits next to it. `.venv` must contain `pyvenv.cfg`. `build` needs a Gradle file. A random folder that happens to share a name is never touched.
- **Never follows symlinks**, and skips `.git`, `~/Library` and system folders.
- **Nothing is deleted without your choice and a final `y/N` confirmation** (unless you pass `--yes`).
- **"Last activity" ignores the junk folder itself**, so a fresh `npm install` won't make a 2-year-old project look recent.

Everything devsweep removes can be regenerated with `npm install`, `pip install`, `cargo build` and friends.

## Contributing

Missing an ecosystem? Adding one is a single line in [`src/devsweep/targets.py`](src/devsweep/targets.py). PRs welcome!

```bash
git clone https://github.com/<you>/devsweep && cd devsweep
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

If devsweep freed some space for you, a ⭐ would make my day!

## License

MIT
