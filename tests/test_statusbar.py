"""The status bar under the 3D view (client/statusbar.py)."""

import numpy as np

from ok_doomer.client.config import RenderConfig
from ok_doomer.client.faces import GRID
from ok_doomer.client.statusbar import (
    AMMO,
    COFFEE,
    FACE,
    HEALTH,
    PASSES,
    SPECIAL,
    StatusBar,
    portrait,
)
from ok_doomer.shared.looks import Look
from ok_doomer.shared.player import PlayerState


def test_vitals_left_of_the_face_what_you_carry_right() -> None:
    windows = [HEALTH, COFFEE, SPECIAL, FACE, AMMO, PASSES]
    for (_, right), (left, _) in zip(windows, windows[1:], strict=False):
        assert right <= left  # in that order, none overlapping
    assert abs(sum(FACE) / 2 - RenderConfig().width / 2) <= 1  # the face in the middle
    assert FACE[1] - FACE[0] >= GRID + 2


def test_the_view_is_the_frame_less_the_bar() -> None:
    rc = RenderConfig()
    assert rc.view().height + rc.status_bar == rc.height
    assert rc.view().width == rc.width and rc.view().status_bar == 0


def test_the_face_is_your_own_and_greys_when_you_die() -> None:
    look = Look("2", "bob", "red", "tan", "pink", "grey")
    you = PlayerState(1, "ann", 2.5, 2.5, 0.0, look=look.code)
    bar = np.zeros((320, 32), np.uint8)
    StatusBar().draw(bar, you, set())
    top = (32 - GRID) // 2
    shown = bar[FACE[0] + 3 : FACE[0] + 3 + GRID, top : top + GRID].copy()
    assert (shown == portrait(look.code)).all()
    other = portrait(Look("1", "quiff", "dark", "dark", "white", "navy").code)
    assert (other != shown).any()
    you.respawn_at = 300  # dead until then
    StatusBar().draw(bar, you, set())
    assert (bar[FACE[0] + 3 : FACE[0] + 3 + GRID, top : top + GRID] != shown).any()
