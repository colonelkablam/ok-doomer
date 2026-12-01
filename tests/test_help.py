"""F1: the controls (from the key bindings)."""

import numpy as np

from ok_doomer.client.config import ControlsConfig, RenderConfig
from ok_doomer.client.help import control_lines, draw_help
from ok_doomer.client.pixelart import FONT_5X7


def test_the_controls_are_read_from_the_bindings() -> None:
    lines = dict(control_lines(ControlsConfig()))
    assert lines["MOVE"] == "W A S D" and lines["FIRE"] == "LEFT MOUSE"
    assert lines["WEAPON"] == "1-5" and lines["USE"] == "E" and lines["THIS HELP"] == "F1"
    assert lines["SCOREBOARD"] == "F3" and lines["NET STATS"] == "F4"
    rebound = dict(control_lines(ControlsConfig(use=("f",), fire=("left alt",))))
    assert rebound["USE"] == "F" and rebound["FIRE"] == "LEFT MOUSE / LEFT ALT"


def test_every_line_is_in_the_font() -> None:
    words = [w for line in control_lines(ControlsConfig()) for w in line]
    assert set("".join(words)) <= set(FONT_5X7)


def test_drawn_over_the_game_darkened() -> None:
    cfg = RenderConfig()
    bright = np.full((cfg.width, cfg.height), 0x0F, dtype=np.uint8)  # grey, full brightness
    drawn = bright.copy()
    draw_help(drawn, ControlsConfig())
    assert (drawn != bright).mean() > 0.9  # darkened all over
