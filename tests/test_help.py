"""F1: the controls (from the key bindings)."""

import numpy as np

from ok_doomer.client.config import ControlsConfig, RenderConfig
from ok_doomer.client.help import KEYS, LINE, control_lines, draw_help, hint
from ok_doomer.client.pixelart import FONT_5X7


def test_the_controls_are_read_from_the_bindings() -> None:
    lines = dict(control_lines(ControlsConfig()))
    assert lines["MOVE"] == "W A S D" and lines["FIRE"] == "LEFT MOUSE"
    assert lines["WEAPON"] == "1-5" and lines["USE"] == "E" and lines["THIS HELP"] == "F1"
    assert lines["SCOREBOARD"] == "F2" and lines["STATS"] == "F3"
    assert lines["CONSOLE"] == "BACKQUOTE" and lines["MAP"].startswith("TAB")
    rebound = dict(control_lines(ControlsConfig(use=("f",), fire=("left alt",), scoreboard=("q",))))
    assert rebound["USE"] == "F" and rebound["FIRE"] == "LEFT MOUSE / LEFT ALT"
    assert rebound["SCOREBOARD"] == "Q"


def test_the_hint_names_the_help_key() -> None:
    assert hint(ControlsConfig()) == "PRESS F1 FOR CONTROLS"
    assert hint(ControlsConfig(help=("h",))) == "PRESS H FOR CONTROLS"
    assert hint(ControlsConfig(help=())) == ""


def test_the_toggles_are_read_from_the_bindings() -> None:
    import pygame

    from ok_doomer.client.app import toggle_keys

    pygame.init()
    keys = toggle_keys(ControlsConfig())
    assert keys[pygame.K_F1] == "help" and keys[pygame.K_F2] == "scoreboard"
    assert keys[pygame.K_F3] == "stats" and keys[pygame.K_TAB] == "automap"
    assert keys[pygame.K_BACKQUOTE] == "console"
    assert toggle_keys(ControlsConfig(scoreboard=("q", "no such key")))[pygame.K_q] == "scoreboard"


def test_every_line_is_in_the_font() -> None:
    words = [w for line in control_lines(ControlsConfig()) for w in line]
    assert set("".join(words)) <= set(FONT_5X7)


def test_every_line_fits_the_frame() -> None:
    cfg = RenderConfig()
    drawn = np.zeros((cfg.width, cfg.height), dtype=np.uint8)
    draw_help(drawn, ControlsConfig())
    lines = control_lines(ControlsConfig())
    assert 14 + LINE * len(lines) < cfg.height - 2
    assert max(len(what) for what, _ in lines) * 6 <= KEYS
    assert drawn.any() and not drawn[-2:].any() and not drawn[:, -2:].any()


def test_drawn_over_the_game_darkened() -> None:
    cfg = RenderConfig()
    bright = np.full((cfg.width, cfg.height), 0x0F, dtype=np.uint8)  # grey, full brightness
    drawn = bright.copy()
    draw_help(drawn, ControlsConfig())
    assert (drawn != bright).mean() > 0.9  # darkened all over
