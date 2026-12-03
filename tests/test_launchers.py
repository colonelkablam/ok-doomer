"""play.sh and play.bat: committed runnable, with the line endings their
shells need (bash chokes on Windows ones, cmd misreads Unix ones)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


def test_play_sh_is_executable_in_git_and_has_unix_line_endings() -> None:
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    mode = _git("ls-files", "--stage", "play.sh").split()[0]
    assert mode == "100755"  # so ./play.sh runs after a clone
    attrs = _git("check-attr", "eol", "play.sh", "play.bat")
    assert "play.sh: eol: lf" in attrs and "play.bat: eol: crlf" in attrs


def test_play_sh_parses() -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash here")
    subprocess.run([bash, "-n", str(ROOT / "play.sh")], check=True)


@pytest.mark.skipif(sys.platform == "win32", reason="play.sh is Linux's")
@pytest.mark.parametrize(
    ("folders", "environ", "expected"),
    [
        ((), {}, ".local/share/ok-doomer"),  # a fresh machine: the new place
        ((".ok-doomer",), {}, ".ok-doomer"),  # an older machine: its folder kept
        ((".ok-doomer", ".local/share/ok-doomer"), {}, ".local/share/ok-doomer"),
        ((), {"XDG_DATA_HOME": "xdg"}, "xdg/ok-doomer"),
        ((".ok-doomer",), {"OK_DOOMER_HOME": "mine"}, "mine"),
    ],
)
def test_play_sh_logs_to_the_game_s_own_data_folder(
    tmp_path: Path, folders: tuple[str, ...], environ: dict[str, str], expected: str
) -> None:
    """play.sh's log goes where the game keeps its files, by the same rule:
    were it to make ~/.ok-doomer first, a fresh machine's game would take
    that old folder for good."""
    from ok_doomer.client.paths import data_dir

    for folder in folders:
        (tmp_path / folder).mkdir(parents=True)
    env = {k: (str(tmp_path / v) if not Path(v).is_absolute() else v) for k, v in environ.items()}
    text = (ROOT / "play.sh").read_text(encoding="utf-8")
    rule = text.split("# --- data folder ---\n")[1].split("# --- end ---")[0]
    out = subprocess.run(
        ["bash", "-c", rule + 'printf %s "$data"'],
        env={"HOME": str(tmp_path), "PATH": os.environ.get("PATH", ""), **env},
        capture_output=True,
        text=True,
        check=True,
    )
    assert Path(out.stdout) == tmp_path / expected
    assert (
        data_dir("linux", {"HOME": str(tmp_path), **env}) == tmp_path / expected
    )  # the game agrees
