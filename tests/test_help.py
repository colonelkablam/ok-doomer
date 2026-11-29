"""F1: the controls (from the key bindings) and, with others, who's playing."""

import numpy as np

from ok_doomer.client.config import ControlsConfig, RenderConfig
from ok_doomer.client.help import NAME_FITS, control_lines, draw_help, player_lines
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.shared.player import PlayerState


def _players() -> list[PlayerState]:
    ann, bob, cath = (
        PlayerState(i, n, 1.0, 1.0, 0.0) for i, n in ((1, "ann"), (2, "bob"), (3, "c" * 20))
    )
    ann.frags, bob.frags, cath.frags = 2, 5, -1
    return [ann, bob, cath]


def test_the_controls_are_read_from_the_bindings() -> None:
    lines = dict(control_lines(ControlsConfig()))
    assert lines["MOVE"] == "W A S D" and lines["FIRE"] == "LEFT MOUSE"
    assert lines["WEAPON"] == "1-5" and lines["USE"] == "E" and lines["THIS HELP"] == "F1"
    rebound = dict(control_lines(ControlsConfig(use=("f",), fire=("left alt",))))
    assert rebound["USE"] == "F" and rebound["FIRE"] == "LEFT MOUSE / LEFT ALT"


def test_every_line_is_in_the_font() -> None:
    words = [w for line in control_lines(ControlsConfig()) for w in line]
    words += [w for line in player_lines(_players(), 1, True) for w in line]
    assert set("".join(words)) <= set(FONT_5X7)


def test_deathmatch_lists_the_best_first_with_frags_and_marks_you() -> None:
    assert player_lines(_players(), 1, True) == [
        (" BOB", "5"),
        (">ANN", "2"),
        (" " + "C" * NAME_FITS, "-1"),
    ]


def test_the_campaign_lists_who_joined_first_without_frags() -> None:
    assert [n for n, f in player_lines(_players(), 2, False) if not f] == [
        " ANN",
        ">BOB",
        " " + "C" * NAME_FITS,
    ]


def test_drawn_over_the_game_darkened() -> None:
    cfg = RenderConfig()
    bright = np.full((cfg.width, cfg.height), 0x0F, dtype=np.uint8)  # grey, full brightness
    alone, together = bright.copy(), bright.copy()
    draw_help(alone, ControlsConfig(), _players()[:1], 1, False, solo=True)
    draw_help(together, ControlsConfig(), _players(), 1, True, solo=False)
    assert (alone != bright).all() or (alone != bright).mean() > 0.9  # darkened all over
    right = slice(2 * cfg.width // 3, cfg.width)
    assert not np.array_equal(alone[right], together[right])  # the players' column
