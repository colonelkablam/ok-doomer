"""An installed build (packaging/) and what it changes: one version, the
game's data folder per platform, the dispatcher, hosting's server command,
the bake cache's key without source files."""

import tomllib
from pathlib import Path
from typing import Any

from ok_doomer.__main__ import pick
from ok_doomer.client import bakecache, hosting
from ok_doomer.client.paths import LEGACY, data_dir, platform_data_dir
from ok_doomer.version import VERSION

ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_says_the_same_version() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == VERSION


def test_data_dir_per_platform(tmp_path: Path) -> None:
    home = {"HOME": str(tmp_path)}
    assert platform_data_dir("linux", home) == tmp_path / ".local" / "share" / "ok-doomer"
    assert platform_data_dir("linux", home | {"XDG_DATA_HOME": "/xdg"}) == Path("/xdg/ok-doomer")
    assert (
        platform_data_dir("darwin", home)
        == tmp_path / "Library" / "Application Support" / "OK Doomer"
    )
    win = platform_data_dir("win32", {"APPDATA": str(tmp_path / "Roaming")})
    assert win == tmp_path / "Roaming" / "OK Doomer"


def test_data_dir_keeps_an_old_folder_and_takes_an_override(tmp_path: Path) -> None:
    home = {"HOME": str(tmp_path)}
    fresh = data_dir("linux", home)
    assert fresh == tmp_path / ".local" / "share" / "ok-doomer"
    (tmp_path / LEGACY).mkdir()  # an earlier version's folder: keep using it
    assert data_dir("linux", home) == tmp_path / LEGACY
    fresh.mkdir(parents=True)  # once the new one exists, it wins
    assert data_dir("linux", home) == fresh
    assert data_dir("linux", home | {"OK_DOOMER_HOME": "/elsewhere"}) == Path("/elsewhere")


def test_dispatcher_picks_a_program_by_its_first_word() -> None:
    assert pick([]) == ("client", [])
    args = ["maps/office.map", "--seed", "3"]
    assert pick(args) == ("client", args)
    assert pick(["server", "--port", "5030"]) == ("server", ["--port", "5030"])
    assert pick(["bot", "--connect", "h:1"]) == ("bot", ["--connect", "h:1"])
    assert pick(["client", "--find"]) == ("client", ["--find"])


def test_hosting_runs_the_server_the_right_way() -> None:
    assert hosting.server_command(installed=False)[1:] == ["-m", "ok_doomer.server"]
    assert hosting.server_command(installed=True)[1:] == ["server"]


def test_bake_key_without_sources_is_the_version(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bakecache, "_KEY", [])
    from_sources = bakecache.source_key()
    monkeypatch.setattr(bakecache, "_KEY", [])
    monkeypatch.setattr(bakecache, "frozen", lambda: True)
    installed = bakecache.source_key()
    assert installed != from_sources and len(installed) == 16
    monkeypatch.setattr(bakecache, "_KEY", [])
    monkeypatch.setattr(bakecache, "VERSION", "9.9.9")
    assert bakecache.source_key() != installed  # a new version bakes again


def _check_version() -> Any:
    """packaging/check_version.py, loaded by path: `packaging` is also an
    installed library's name, so it can't be imported as a package."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "check_version", ROOT / "packaging" / "check_version.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _project(root: Path, code: str, listed: str) -> Path:
    (root / "ok_doomer").mkdir()
    (root / "ok_doomer" / "version.py").write_text(f'"""x"""\n\nVERSION = "{code}"\n')
    (root / "pyproject.toml").write_text(f'[project]\nname = "x"\nversion = "{listed}"\n')
    return root


def test_a_release_tag_must_be_the_code_s_version(tmp_path: Path) -> None:
    check = _check_version()
    root = _project(tmp_path, "0.2.0", "0.2.0")
    assert check.problems("v0.2.0", root) == []
    [wrong] = check.problems("v0.3.0", root)  # tagged without bumping
    assert "v0.3.0" in wrong and "0.2.0" in wrong and "ok_doomer/version.py" in wrong
    assert "isn't a version" in check.problems("0.2.0", root)[0]  # the v is needed
    assert "isn't a version" in check.problems("v0.2", root)[0]


def test_a_version_in_work_is_never_released(tmp_path: Path) -> None:
    check = _check_version()
    root = _project(tmp_path, "0.2.0.dev0", "0.2.0.dev0")
    [wrong] = check.problems("v0.2.0", root)
    assert "version in work" in wrong and ".dev0" in wrong
    assert "isn't a version" in check.problems("v0.2.0.dev0", root)[0]


def test_pyproject_and_the_code_must_agree_for_a_release(tmp_path: Path) -> None:
    check = _check_version()
    root = _project(tmp_path, "0.2.0", "0.1.0")  # bumped in one place only
    assert any("pyproject.toml says 0.1.0" in p for p in check.problems("v0.2.0", root))


def test_the_check_fails_the_build_with_a_message(capsys, monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    check = _check_version()
    monkeypatch.setattr(check, "ROOT", _project(tmp_path, "0.2.0", "0.2.0"))
    assert check.main(["v0.2.0"]) == 0
    assert check.main(["v999.0.0"]) == 1
    assert "error: tag v999.0.0" in capsys.readouterr().err
    assert check.main([]) == 2
