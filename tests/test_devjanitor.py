import os
import time
from pathlib import Path

import pytest

from devjanitor.cli import main
from devjanitor.scanner import dir_size, find_targets, measure
from devjanitor.targets import match
from devjanitor.utils import human_size, parse_selection, parse_size, time_ago


def make(path: Path, content: bytes = b"x" * 4096) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    # Node project
    make(tmp_path / "web/package.json", b"{}")
    make(tmp_path / "web/node_modules/left-pad/index.js")
    make(tmp_path / "web/node_modules/a/node_modules/b/index.js")  # nested
    make(tmp_path / "web/.next/cache/x")
    # Python project
    make(tmp_path / "api/pyproject.toml", b"")
    make(tmp_path / "api/.venv/pyvenv.cfg", b"home = /usr/bin")
    make(tmp_path / "api/.venv/lib/site.py")
    make(tmp_path / "api/src/__pycache__/m.cpython-39.pyc")
    # Rust project
    make(tmp_path / "cli/Cargo.toml", b"")
    make(tmp_path / "cli/target/debug/cli")
    # Look-alikes that must NOT be matched
    make(tmp_path / "notes/target/keep.txt")          # no Cargo.toml
    make(tmp_path / "notes/.venv/keep.txt")           # no pyvenv.cfg
    make(tmp_path / "notes/build/keep.txt")           # no gradle file
    make(tmp_path / "docs/.next/keep.txt")            # no package.json
    return tmp_path


def names(found, root):
    return sorted(f.path.relative_to(root).as_posix() for f in found)


def test_finds_real_targets_only(tree):
    found = list(find_targets([tree]))
    assert names(found, tree) == [
        "api/.venv",
        "api/src/__pycache__",
        "cli/target",
        "web/.next",
        "web/node_modules",
    ]


def test_ecosystem_filter(tree):
    found = list(find_targets([tree], ecosystems={"rust"}))
    assert names(found, tree) == ["cli/target"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin rights on Windows")
def test_does_not_follow_symlinks(tree, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    make(outside / "package.json", b"{}")
    make(outside / "node_modules/x.js")
    os.symlink(outside, tree / "link")
    assert "link/node_modules" not in names(find_targets([tree]), tree)


def test_measure_sizes_and_activity(tree):
    found = measure(list(find_targets([tree])))
    by_name = {f.path.name: f for f in found}
    assert by_name["node_modules"].size >= 2 * 4096
    assert by_name["target"].size >= 4096
    assert by_name["node_modules"].last_activity > 0


def test_last_activity_ignores_target_dir(tmp_path):
    old = time.time() - 400 * 86400
    pkg = make(tmp_path / "p/package.json", b"{}")
    os.utime(pkg, (old, old))
    make(tmp_path / "p/node_modules/x.js")  # freshly written
    (found,) = measure(list(find_targets([tmp_path])))
    assert abs(found.last_activity - old) < 5


@pytest.mark.skipif(os.name == "nt", reason="scandir() reports no inode or link count on Windows")
def test_dir_size_counts_hardlinks_once(tmp_path):
    f = make(tmp_path / "d/a", b"y" * 8192)
    os.link(f, tmp_path / "d/b")
    single, _ = dir_size(tmp_path / "d")
    f2 = make(tmp_path / "e/a", b"y" * 8192)
    only, _ = dir_size(tmp_path / "e")
    assert single == only


def test_match_rejects_wrong_name(tmp_path):
    p = tmp_path / "random"
    p.mkdir()
    assert match(p) is None


@pytest.mark.parametrize("text,count,expected", [
    ("", 5, []),
    ("all", 3, [0, 1, 2]),
    ("1,3", 5, [0, 2]),
    ("2-4", 5, [1, 2, 3]),
    ("4-2 1", 5, [0, 1, 2, 3]),
])
def test_parse_selection(text, count, expected):
    assert parse_selection(text, count) == expected


@pytest.mark.parametrize("text", ["0", "6", "1-9", "abc"])
def test_parse_selection_rejects(text):
    with pytest.raises(ValueError):
        parse_selection(text, 5)


def test_sizes():
    assert parse_size("1024") == 1024
    assert parse_size("1.5GB") == int(1.5 * 1024**3)
    assert parse_size("200k") == 200 * 1024
    assert human_size(512) == "512 B"
    assert human_size(1536) == "1.5 KB"
    with pytest.raises(ValueError):
        parse_size("lots")


def test_time_ago():
    now = 1_000_000_000
    assert time_ago(now - 3, now) == "just now"
    assert time_ago(now - 86400 * 3, now) == "3 days ago"
    assert time_ago(now - 86400 * 400, now) == "1 year ago"
    assert time_ago(0) == "unknown"


def test_cli_dry_run_deletes_nothing(tree, capsys):
    assert main([str(tree), "--dry-run"]) == 0
    assert (tree / "web/node_modules").exists()


def test_cli_yes_deletes_only_targets(tree):
    assert main([str(tree), "--yes"]) == 0
    assert not (tree / "web/node_modules").exists()
    assert not (tree / "cli/target").exists()
    assert (tree / "web/package.json").exists()
    assert (tree / "notes/target/keep.txt").exists()
    assert (tree / "notes/.venv/keep.txt").exists()


def test_cli_older_than_filters(tree):
    # Everything was just created, so nothing is 30 days old.
    assert main([str(tree), "--older-than", "30", "--yes"]) == 0
    assert (tree / "web/node_modules").exists()


def test_cli_json(tree, capsys):
    import json
    assert main([str(tree), "--json", "--only", "python"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {d["type"] for d in data} == {".venv", "__pycache__"}


def _interactive(monkeypatch, selection, confirm):
    import devjanitor.cli as cli
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.Prompt, "ask", lambda *a, **k: selection)
    monkeypatch.setattr(cli.Confirm, "ask", lambda *a, **k: confirm)


def test_cli_interactive_deletes_selected(tree, monkeypatch):
    _interactive(monkeypatch, "all", True)
    assert main([str(tree), "--only", "rust"]) == 0
    assert not (tree / "cli/target").exists()
    assert (tree / "web/node_modules").exists()


def test_cli_interactive_declined_keeps_everything(tree, monkeypatch):
    _interactive(monkeypatch, "all", False)
    assert main([str(tree)]) == 0
    assert (tree / "cli/target").exists()
    assert (tree / "web/node_modules").exists()


def test_cli_rejects_unknown_ecosystem(tree):
    assert main([str(tree), "--only", "cobol"]) == 2


# --- --global ---------------------------------------------------------------

@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    make(home / ".npm/_cacache/index/x")
    make(home / ".cache/pip/http/y")
    make(home / ".cargo/registry/cache/z.crate")
    make(home / "Library/Developer/Xcode/DerivedData/App-abc/Build/out")
    make(home / ".npm/_logs/keep.log")  # npm logs are not the cache
    return home


def test_find_caches(fake_home):
    from devjanitor.caches import find_caches
    found = {t.dir_name: p for p, t in find_caches()}
    assert set(found) == {"npm cache", "pip cache", "cargo registry", "xcode derived data"}
    assert found["npm cache"] == fake_home / ".npm/_cacache"


def test_find_caches_ecosystem_filter(fake_home):
    from devjanitor.caches import find_caches
    assert [t.dir_name for _, t in find_caches({"rust"})] == ["cargo registry"]


def test_xdg_cache_home_respected(fake_home, tmp_path, monkeypatch):
    from devjanitor.caches import find_caches
    xdg = tmp_path / "xdg"
    make(xdg / "uv/wheels/w")
    monkeypatch.setenv("XDG_CACHE_HOME", str(xdg))
    assert ("uv cache", xdg / "uv") in [(t.dir_name, p) for p, t in find_caches()]


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin rights on Windows")
def test_symlinked_cache_is_skipped(fake_home, tmp_path):
    from devjanitor.caches import find_caches
    real = tmp_path / "elsewhere"
    make(real / "a")
    os.symlink(real, fake_home / ".gradle")
    os.symlink(real, fake_home / ".m2")
    assert "gradle caches" not in [t.dir_name for _, t in find_caches()]


def test_cli_global_only_scans_caches(fake_home, tree):
    import json
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert main(["--global", "--json"]) == 0
    data = json.loads(buf.getvalue())
    assert all(d["global"] for d in data)
    assert len(data) == 4


def test_cli_global_with_path_and_older_than(fake_home, tree, capsys):
    import json
    assert main([str(tree), "--global", "--older-than", "30", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    # Fresh projects are filtered out, caches are kept.
    assert data and all(d["global"] for d in data)


def test_cli_global_delete(fake_home):
    assert main(["--global", "--only", "node", "--yes"]) == 0
    assert not (fake_home / ".npm/_cacache").exists()
    assert (fake_home / ".npm/_logs/keep.log").exists()
    assert (fake_home / ".cache/pip").exists()


def test_delete_read_only_files(tmp_path):
    import stat as st
    make(tmp_path / "p/package.json", b"{}")
    f = make(tmp_path / "p/node_modules/mod/file.go")
    os.chmod(f, st.S_IRUSR)
    os.chmod(f.parent, st.S_IRUSR | st.S_IXUSR)
    assert main([str(tmp_path), "--yes"]) == 0
    assert not (tmp_path / "p/node_modules").exists()


# --- tool-managed folders ---------------------------------------------------

def test_skips_tool_managed_folders_in_home(fake_home):
    # Installed software: deleting these node_modules would break it.
    make(fake_home / ".vscode/extensions/ms-python/node_modules/x.js")
    make(fake_home / ".vscode/extensions/ms-python/package.json", b"{}")
    make(fake_home / ".nvm/versions/node/v22/lib/node_modules/npm/index.js")
    make(fake_home / "miniconda3/pkgs/x/node_modules/y.js")
    make(fake_home / "venvs/tool/lib/python3.12/site-packages/jupyterlab/node_modules/z.js")
    # A real project in the home folder is still found.
    make(fake_home / "code/app/package.json", b"{}")
    make(fake_home / "code/app/node_modules/a.js")
    found = names(find_targets([fake_home]), fake_home)
    assert found == ["code/app/node_modules"]


def test_explicit_root_inside_hidden_home_folder_is_scanned(fake_home):
    make(fake_home / ".config/myproj/package.json", b"{}")
    make(fake_home / ".config/myproj/node_modules/a.js")
    root = fake_home / ".config"
    assert names(find_targets([root]), root) == ["myproj/node_modules"]


# --- grouping scattered __pycache__ -----------------------------------------

@pytest.fixture
def pycache_tree(tmp_path):
    make(tmp_path / "comfy/pyproject.toml", b"")
    for pkg in ["nodes", "models", "utils/io", "utils/net"]:
        make(tmp_path / f"comfy/{pkg}/mod.py", b"print()")
        make(tmp_path / f"comfy/{pkg}/__pycache__/mod.cpython-312.pyc")
    make(tmp_path / "other/requirements.txt", b"")
    make(tmp_path / "other/a/__pycache__/x.pyc")
    make(tmp_path / "other/b/__pycache__/y.pyc")
    make(tmp_path / "solo/setup.py", b"")
    make(tmp_path / "solo/__pycache__/z.pyc")
    return tmp_path


def test_group_scattered_per_project(pycache_tree):
    from devjanitor.scanner import group_scattered
    items = measure(list(find_targets([pycache_tree])))
    rows = {r.path.relative_to(pycache_tree).as_posix(): r
            for r in group_scattered(items, [pycache_tree])}
    assert set(rows) == {"comfy", "other", "solo/__pycache__"}
    assert rows["comfy"].count == 4
    assert rows["other"].count == 2
    assert rows["solo/__pycache__"].members == []
    assert rows["comfy"].size == sum(i.size for i in items
                                    if "comfy" in i.path.parts)


def test_deleting_group_keeps_project(pycache_tree):
    assert main([str(pycache_tree), "--yes"]) == 0
    assert (pycache_tree / "comfy/pyproject.toml").exists()
    assert (pycache_tree / "comfy/nodes/mod.py").exists()
    assert (pycache_tree / "other/a").exists()
    assert not list(pycache_tree.rglob("__pycache__"))


def test_json_is_not_grouped(pycache_tree, capsys):
    import json
    assert main([str(pycache_tree), "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 7


def test_table_shows_group_count(pycache_tree, capsys):
    assert main([str(pycache_tree), "-n"]) == 0
    out = capsys.readouterr().out
    assert "×4" in out and "×2" in out
    assert "7 directories" in out


def test_group_without_marker_uses_top_level_folder(tmp_path):
    from devjanitor.scanner import group_scattered
    for sub in ["env/lib/a", "env/lib/b", "tools/x", "tools/y"]:
        make(tmp_path / sub / "__pycache__/m.pyc")
    rows = group_scattered(measure(list(find_targets([tmp_path]))), [tmp_path])
    assert sorted(r.path.name for r in rows) == ["env", "tools"]
