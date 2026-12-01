"""Where the game keeps what's its own between runs (settings, baked
pictures, logs): one folder, where the platform keeps such things.

- Windows: %APPDATA%\\OK Doomer
- macOS: ~/Library/Application Support/OK Doomer
- Linux and the rest: $XDG_DATA_HOME/ok-doomer, else ~/.local/share/ok-doomer

Earlier versions used ~/.ok-doomer everywhere; a machine that has one (and
no new folder yet) keeps using it, so nobody's name is forgotten by an
update. OK_DOOMER_HOME names a folder instead (the tests use it)."""

import os
import sys
from collections.abc import Mapping
from pathlib import Path

ENV = "OK_DOOMER_HOME"
LEGACY = ".ok-doomer"


def platform_data_dir(
    platform: str = sys.platform, environ: Mapping[str, str] = os.environ
) -> Path:
    """The platform's place for an application's data, for this game."""
    home = Path(environ.get("HOME") or Path.home()) if platform != "win32" else Path.home()
    if platform == "win32":
        appdata = environ.get("APPDATA")
        return (Path(appdata) if appdata else home / "AppData" / "Roaming") / "OK Doomer"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "OK Doomer"
    xdg = environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else home / ".local" / "share") / "ok-doomer"


def data_dir(platform: str = sys.platform, environ: Mapping[str, str] = os.environ) -> Path:
    """The folder the game's own files go in (not made here)."""
    if setting := environ.get(ENV):
        return Path(setting)
    chosen = platform_data_dir(platform, environ)
    legacy = Path(environ.get("HOME") or Path.home()) / LEGACY
    if not chosen.exists() and legacy.is_dir():
        return legacy
    return chosen


def frozen() -> bool:
    """Running as an installed build (PyInstaller), not from a checkout."""
    return bool(getattr(sys, "frozen", False))
