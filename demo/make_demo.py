"""Create a fake ~/code folder for recording the README demo (see demo.tape).

    python demo/make_demo.py /tmp/devjanitor-demo/code

Writes about 3 GB of zero-filled files and backdates each project so that
``--older-than`` has something to show. Delete the folder when done.
"""

import os
import shutil
import sys
import time
from pathlib import Path

MB = 1024 * 1024
DAY = 86400

# project, marker files, junk dir, files inside junk dir, size in MB, days since last change
PROJECTS = [
    ("ml-experiments", ["pyproject.toml", "train.py"], ".venv",
     ["pyvenv.cfg", "lib/python3.12/site-packages/torch/lib/libtorch_cpu.dylib"], 900, 150),
    ("old-hackathon", ["package.json", "index.js"], "node_modules",
     ["next/dist/compiled/bundle.js", "@swc/core/swc.node"], 610, 730),
    ("current-project", ["package.json", "src.ts"], "node_modules",
     ["typescript/lib/typescript.js"], 480, 0),
    ("rust-playground", ["Cargo.toml", "main.rs"], "target",
     ["debug/deps/librustc.rlib", "debug/playground"], 430, 240),
    ("android-app", ["build.gradle", "settings.gradle"], "build",
     ["intermediates/dex/classes.dex"], 310, 300),
    ("portfolio-v1", ["package.json", "next.config.js"], ".next",
     ["cache/webpack/client.pack"], 180, 400),
    ("flutter-todo", ["pubspec.yaml", "main.dart"], ".dart_tool",
     ["flutter_build/app.dill"], 120, 210),
]


def write(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    chunk = b"\0" * MB
    with open(path, "wb") as f:
        for _ in range(size // MB):
            f.write(chunk)
        f.write(b"\0" * (size % MB))


def main(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    now = time.time()
    for name, markers, junk, files, size_mb, age_days in PROJECTS:
        project = root / name
        for marker in markers:
            write(project / marker, 2048)
        big = [f for f in files if f != "pyvenv.cfg"]
        for rel in files:
            write(project / junk / rel, size_mb * MB // len(big) if rel in big else 64)
        old = now - age_days * DAY
        for entry in project.iterdir():
            if entry.name != junk:
                os.utime(entry, (old, old))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).expanduser())
