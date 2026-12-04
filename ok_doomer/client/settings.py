"""What the game remembers between runs (your name, how you look), in a small JSON file
in the game's data folder (client/paths.py): settings.json. Settings you
edit by hand are client.toml's; this is the game's.
Anything wrong with the file (missing, unreadable, odd) means defaults:
it's never worth failing to start over."""

import json
import logging
from pathlib import Path
from typing import Any

from ok_doomer.client.paths import data_dir
from ok_doomer.shared.looks import DEFAULT as DEFAULT_LOOK
from ok_doomer.shared.looks import parse as parse_look

log = logging.getLogger(__name__)

DEFAULT_NAME = "player"
MAX_NAME = 16  # as the server keeps


def settings_path() -> Path:
    return data_dir() / "settings.json"


def _load() -> dict[str, Any]:
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_name() -> str:
    name = _load().get("name")
    return name[:MAX_NAME] if isinstance(name, str) and name.strip() else DEFAULT_NAME


def save_name(name: str) -> None:
    _save("name", name[:MAX_NAME])


def load_look() -> str:
    """Your look's code (shared/looks.py); unknown parts read as defaults."""
    code = _load().get("look")
    return parse_look(code).code if isinstance(code, str) else DEFAULT_LOOK.code


def save_look(code: str) -> None:
    _save("look", parse_look(code).code)


def _save(key: str, value: str) -> None:
    data = _load()
    data[key] = value
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError as e:
        log.warning("couldn't save settings to %s: %s", path, e)
