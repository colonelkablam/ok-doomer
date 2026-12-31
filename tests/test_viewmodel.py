"""The weapons' models (client/boxes/pickups.py) and the weapon in your hands
(client/viewmodel.py): baked from those models, drawn over the view."""

import numpy as np
import pytest

from ok_doomer.client.boxes import BOX_MODELS, MOP, SPINNING, STAPLE_GUN, STAPLE_GUN_PRESSED, Box
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.palette import U8Array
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


def test_squeezing_the_lever_brings_it_down() -> None:
    up = max(STAPLE_GUN, key=lambda b: b.z[1])  # the lever: the top of it all
    pressed = max(STAPLE_GUN_PRESSED, key=lambda b: b.z[1])
    assert up.x == pressed.x and pressed.z[1] < up.z[1] - 0.005


def test_each_weapon_has_its_frames_in_view(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    assert len(held["staple_gun"]) == 2  # at rest, firing
    from ok_doomer.client.viewmodel import MOP_BACK_FRAMES, MOP_SWING_FRAMES, MOP_WIND_FRAMES

    swing = MOP_WIND_FRAMES + MOP_SWING_FRAMES + MOP_BACK_FRAMES
    assert len(held["mop"]) == 1 + swing  # at rest, then the swing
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


def test_the_mop_sweeps_right_to_left_smoothly_and_comes_back() -> None:
    from ok_doomer.client.viewmodel import (
        MOP_REST,
        MOP_SWING_FRAMES,
        MOP_WIND_FRAMES,
        mop_poses,
    )

    poses = mop_poses()
    sweep = poses[MOP_WIND_FRAMES : MOP_WIND_FRAMES + MOP_SWING_FRAMES + 1]
    hands = [x for _, (x, _), _ in sweep]
    heads = [head for head, _, _ in sweep]
    assert hands == sorted(hands, reverse=True)  # the hands go right to left
    assert heads == sorted(heads)  # the head turns through
    steps = [b - a for a, b in zip(heads, heads[1:], strict=False)]
    assert max(steps) < 3 * min(steps) + 25  # no frame jumps far more than the rest
    assert poses[0] == MOP_REST and poses[-1] != MOP_REST  # back towards rest, the last not it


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
    uses = len(frames)
    assert [held.frame("mop", 20.0 + step * (k + 0.5)) for k in range(uses)] == [
        *frames[1:],
        frames[0],
    ]
    assert held.frame("mop", 19.0) is frames[0]  # (a clock that went back)


def test_the_held_view_tool_bakes_every_weapons_frames(tmp_path: object) -> None:
    """`python -m ok_doomer.client.heldview`: what its fresh process writes."""
    from pathlib import Path

    from ok_doomer.client.heldview import bake_to

    out = Path(str(tmp_path)) / "held.npz"
    bake_to(out)
    data = np.load(out)
    assert data["room"].shape == (CFG.width, CFG.height)
    assert "staple_gun/1/index" in data and "mop/0/opaque" in data


def test_your_fist_jabs_up_and_in_towards_the_middle(
    held: dict[str, tuple[HeldFrame, ...]],
) -> None:
    from ok_doomer.client.viewmodel import JAB

    fists = held["fists"]
    assert len(fists) == 1 + len(JAB)  # at rest, then the jab

    def middle(f: HeldFrame) -> float:
        """Across, the middle of its top."""
        cols = np.nonzero(f.opaque[:, :4].any(axis=1))[0]
        return f.left + float(cols.mean())

    rest, out = fists[0], fists[1 + JAB.index(1.0)]
    assert middle(rest) > CFG.width / 2  # one fist, your right
    assert out.top < rest.top  # out, it's higher up
    assert abs(middle(out) - CFG.width / 2) < abs(middle(rest) - CFG.width / 2)  # and nearer


def test_each_use_of_your_fist_plays_the_same_jab() -> None:
    from ok_doomer.client.viewmodel import USE_FRAME_SECONDS, HeldWeapon

    hands = HeldWeapon(CFG)
    fists = hands.frames["fists"]
    mid = USE_FRAME_SECONDS["fists"] * 1.5  # into the jab's second frame
    assert hands.frame("fists", 0.0) is fists[0]  # at rest
    for now in (1.0, 2.0):
        hands.fired(now)
        assert hands.frame("fists", now + mid) is fists[2]
        assert hands.frame("fists", now + 0.5) is fists[0]  # done


def test_your_hands_are_in_your_look_s_skin_and_top() -> None:
    from ok_doomer.client.viewmodel import Dress

    plain = bake_held(CFG)["fists"][0]
    other = bake_held(CFG, Dress("dark", "pink"))["fists"][0]
    assert plain.opaque.shape == other.opaque.shape  # the same shape,
    shown = plain.opaque & other.opaque
    assert (plain.index[shown] != other.index[shown]).mean() > 0.9  # other colours


def test_held_weapons_follow_a_change_of_look() -> None:
    from ok_doomer.client.viewmodel import Dress, HeldWeapon, dress_of
    from ok_doomer.shared.looks import Look

    hands = HeldWeapon(CFG)
    assert hands.dress == Dress()
    first = hands.frames
    hands.wear(Look().code)  # the same: nothing baked
    assert hands.frames is first
    look = Look(skin="brown", top="green")
    hands.wear(look.code)
    assert hands.dress == dress_of(look.code) == Dress("brown", "green")
    assert hands.frames is not first


def _at_levels(frame: HeldFrame) -> list[U8Array]:
    drawn = []
    for level in (1, 2, 3):
        pixels = np.zeros((CFG.width, CFG.height), dtype=np.uint8)
        draw_held(pixels, frame, level=level)
        drawn.append(pixels)
    return drawn


def test_a_token_on_the_guns_for_each_level_gained(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    for weapon in ("staple_gun", "nail_gun"):
        rest = held[weapon][0]
        assert all(len(frame.coins) == 2 and not frame.bands for frame in held[weapon])
        drawn = _at_levels(rest)
        for k, (column, row) in enumerate(rest.coins):  # on the weapon, in view, one a level
            assert rest.opaque[column - rest.left, row - rest.top], weapon
            around = np.s_[column - 4 : column + 5, row - 4 : row + 5]
            assert (drawn[k + 1][around] != drawn[k][around]).sum() > 40, weapon
        assert (drawn[2] != drawn[0]).sum() <= 2 * 69, weapon  # and nothing else changed


def test_gold_bands_on_the_rest(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    for weapon in ("mop", "keyboard", "disk_drive"):
        assert all(len(frame.bands) == 2 and not frame.coins for frame in held[weapon])
        rest = held[weapon][0]
        one, two, three = _at_levels(rest)
        body = (one != 0).sum()
        for before, after in ((one, two), (two, three)):  # each seen, neither hiding the weapon
            assert 20 < (after != before).sum() < 0.2 * body, weapon


def test_fists_have_neither(held: dict[str, tuple[HeldFrame, ...]]) -> None:
    assert not any(frame.coins or frame.bands for frame in held["fists"])
