"""The weapons' models (client/boxes.py) and the weapon in your hands
(client/viewmodel.py): baked from those models, drawn over the view."""

import numpy as np
import pytest

from ok_doomer.client.boxes import BOX_MODELS, MOP, SPINNING, STAPLE_GUN, STAPLE_GUN_PRESSED, Box
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.viewmodel import HeldFrame, bake_held, draw_held
from ok_doomer.shared.things import THING_TYPES

CFG = RenderConfig()


@pytest.fixture(scope="module")
def held() -> dict[str, tuple[HeldFrame, ...]]:
    return bake_held(CFG)


def test_weapons_and_ammo_are_things_with_models() -> None:
    for name in ("staple_gun", "mop", "staples"):
        assert name in THING_TYPES and name in BOX_MODELS


def test_weapons_spin_and_ammo_does_not() -> None:
    assert "staple_gun" in SPINNING and "mop" in SPINNING
    assert "staples" not in SPINNING


def _size(boxes: tuple[Box, ...]) -> float:
    return max(b.x[1] for b in boxes) - min(b.x[0] for b in boxes)


def test_pickups_are_bigger_than_in_your_hands_and_hover() -> None:
    assert _size(BOX_MODELS["staple_gun"]) > 1.5 * _size(STAPLE_GUN)
    assert min(b.z[0] for b in BOX_MODELS["staple_gun"]) > 0.0
    assert min(b.z[0] for b in BOX_MODELS["mop"]) > 0.0
    assert len(BOX_MODELS["mop"]) == len(MOP)


def test_squeezing_the_lever_brings_its_back_down() -> None:
    back = min(STAPLE_GUN, key=lambda b: b.x[0])  # the lever's last step
    pressed = min(STAPLE_GUN_PRESSED, key=lambda b: b.x[0])
    assert pressed.z[1] < back.z[1] - 0.02


def test_each_weapon_has_its_frames_in_view(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    assert len(held["staple_gun"]) == 2  # at rest, firing
    assert len(held["mop"]) == 5  # at rest, four of the swing
    for name, frames in held.items():
        for frame in frames:
            assert frame.opaque.sum() > 300, name
            assert frame.left < CFG.width and frame.top < CFG.height, name
            assert frame.top + frame.index.shape[1] > CFG.height * 0.6, name  # low in the view


def test_the_gun_is_on_the_right_and_kicks_when_fired(
    held: dict[str, tuple[HeldFrame, ...]],
) -> None:
    rest, fired = held["staple_gun"]
    assert rest.left + rest.index.shape[0] / 2 > CFG.width / 2
    assert fired.top < rest.top  # kicked up
    assert fired.top + fired.index.shape[1] == CFG.height  # still off the bottom: no gap
    assert not np.array_equal(rest.opaque, fired.opaque[: rest.opaque.shape[0]])


def test_the_mop_sweeps_right_to_left(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    middles = [f.left + f.index.shape[0] / 2 for f in held["mop"][1:]]
    assert middles == sorted(middles, reverse=True)


def test_drawn_shaded_by_the_light_where_you_stand(
    held: dict[str, tuple[HeldFrame, ...]],
) -> None:
    frame = held["staple_gun"][0]
    nothing = 255  # debug magenta, full: no texture uses it
    bright = np.full((CFG.width, CFG.height), nothing, dtype=np.uint8)
    dark = bright.copy()
    draw_held(bright, frame, 1.0)
    draw_held(dark, frame, 0.2)
    shown = bright != nothing
    assert shown.sum() == frame.opaque.sum()
    # Shades are the low four bits of an index: darker in the dark.
    assert (dark[shown] & 15).mean() < (bright[shown] & 15).mean() - 3


def test_drawing_off_the_edge_is_clipped(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    pixels = np.zeros((CFG.width, CFG.height), dtype=np.uint8)
    draw_held(pixels, held["mop"][0], bob=(200, 0))  # mostly off to the right
    draw_held(pixels, held["mop"][0], bob=(-1000, 0))  # all off


def test_held_as_a_gun_its_base_points_away_and_its_nose_up() -> None:
    from ok_doomer.client.viewmodel import _pitched

    held = _pitched(STAPLE_GUN)
    base, nose = STAPLE_GUN[0], max(STAPLE_GUN, key=lambda b: b.x[1])
    held_base, held_nose = held[0], held[STAPLE_GUN.index(nose)]
    assert base.z[0] == 0.0 and held_base.x[1] == 0.0  # the base: frontmost
    assert held_base.x[1] == max(b.x[1] for b in held)
    assert held_nose.z[1] == max(b.z[1] for b in held)  # the nose block: on top
    assert all(h.y == b.y for h, b in zip(held, STAPLE_GUN, strict=True))


def test_held_before_it_is_ever_used_shows_at_rest() -> None:
    """Picked up, not yet swung: at rest (it once crashed: no use yet is an
    infinitely long time ago)."""
    from ok_doomer.client.viewmodel import USE_FRAME_SECONDS, HeldWeapon

    held = HeldWeapon(CFG)
    frames = held.frames["mop"]
    assert held.frame("mop", 12.0) is frames[0]
    pixels = np.zeros((CFG.width, CFG.height), dtype=np.uint8)
    held.draw(pixels, "mop", 12.0, 0.8)
    held.fired(20.0)
    step = USE_FRAME_SECONDS["mop"]
    assert [held.frame("mop", 20.0 + step * (k + 0.5)) for k in range(5)] == [
        *frames[1:],
        frames[0],
    ]
    assert held.frame("mop", 19.0) is frames[0]  # (a clock that went back)
