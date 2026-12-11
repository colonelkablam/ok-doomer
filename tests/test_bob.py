"""The view's bob and landing dip, and the held weapon's sway (client/bob.py)."""

import math

import pytest

from ok_doomer.client.bob import DIP, FULL_SPEED, LAND_MOST, LAND_PER_SPEED, SWAY, Bob

DT = 1 / 60


def _walk(bob: Bob, seconds: float, speed: float = FULL_SPEED, x: float = 0.0) -> float:
    """Walk along x for `seconds`; the deepest dip seen. Returns where it got to."""
    for _ in range(round(seconds / DT)):
        x += speed * DT
        bob.update(x, 0.0, True, 0.0, DT)
    return x


def _offsets(bob: Bob, seconds: float, speed: float = FULL_SPEED, x: float = 0.0) -> list[float]:
    out = []
    for _ in range(round(seconds / DT)):
        x += speed * DT
        bob.update(x, 0.0, True, 0.0, DT)
        out.append(bob.offset())
    return out


def test_standing_still_it_doesn_t_bob() -> None:
    bob = Bob()
    for _ in range(120):
        bob.update(3.0, 4.0, True, 0.0, DT)
    assert bob.offset() == 0.0 and bob.sway() == (0, 0)


def test_walking_the_eye_dips_once_a_step_never_rises() -> None:
    bob = Bob()
    x = _walk(bob, 1.0)  # up to speed
    offsets = _offsets(bob, 2.0, x=x)
    assert max(offsets) <= 0.0  # dips below the eye, never above
    assert min(offsets) == pytest.approx(-DIP, abs=0.002)
    # Dips (local lowest points): one a cell walked, 3.5 a second at full speed.
    lows = sum(
        1 for a, b, c in zip(offsets, offsets[1:], offsets[2:], strict=False) if b < a and b <= c
    )
    assert lows == pytest.approx(2.0 * FULL_SPEED, abs=1)


def test_it_fades_in_and_out_with_speed() -> None:
    bob = Bob()
    _walk(bob, 0.03)
    assert bob.size < 0.4  # just set off
    _walk(bob, 1.0)
    assert bob.size > 0.95
    for _ in range(60):  # stopped
        bob.update(10.0, 0.0, True, 0.0, DT)
    assert bob.size < 0.02


def test_crouch_walking_half_the_speed_bobs_half_as_much() -> None:
    bob = Bob()
    _walk(bob, 1.5, FULL_SPEED / 2)
    assert bob.size == pytest.approx(0.5, abs=0.02)


def test_in_the_air_it_doesn_t_bob() -> None:
    bob = Bob()
    x = _walk(bob, 1.0)
    for i in range(30):
        x += FULL_SPEED * DT
        bob.update(x, 0.0, False, 1.0 - i * 0.1, DT)
    assert bob.size < 0.02


def test_landing_dips_the_eye_and_it_comes_back() -> None:
    bob = Bob()
    bob.update(0.0, 0.0, True, 0.0, DT)
    for v in (2.0, 0.0, -1.0, -2.4):  # up, the top, down
        bob.update(0.0, 0.0, False, v, DT)
    bob.update(0.0, 0.0, True, 0.0, DT)
    assert bob.landed == pytest.approx(LAND_PER_SPEED * 2.4)
    lowest = 0.0
    for _ in range(30):  # half a second
        bob.update(0.0, 0.0, True, 0.0, DT)
        lowest = min(lowest, bob.offset())
    assert lowest == pytest.approx(-bob.landed, rel=0.15)
    assert abs(bob.offset()) < 0.002  # back
    # A long fall dips no deeper than LAND_MOST.
    bob.update(0.0, 0.0, False, -20.0, DT)
    bob.update(0.0, 0.0, True, 0.0, DT)
    assert bob.landed == LAND_MOST


def test_a_jump_in_place_isn_t_a_stride() -> None:
    bob = Bob()
    bob.update(0.0, 0.0, True, 0.0, DT)
    bob.update(20.0, 5.0, True, 0.0, DT)  # respawned
    assert bob.walked == 0.0 and bob.size == 0.0


def test_turned_off_nothing_moves() -> None:
    bob = Bob(scale=0.0)
    _walk(bob, 1.3)
    bob.update(5.0, 0.0, False, -2.0, DT)
    bob.update(5.0, 0.0, True, 0.0, DT)
    bob.update(5.0, 0.0, True, 0.0, DT)
    assert bob.offset() == 0.0 and bob.sway() == (0, 0)


def test_the_weapon_dips_with_the_eye_lowest_at_either_side() -> None:
    bob = Bob()
    x = _walk(bob, 1.0)
    seen = []
    for _ in range(60):
        x += FULL_SPEED * DT
        bob.update(x, 0.0, True, 0.0, DT)
        seen.append((bob.offset(), bob.sway()))
    deepest = min(seen, key=lambda s: s[0])
    assert abs(deepest[1][0]) == SWAY[0] and deepest[1][1] == SWAY[1]  # out to a side, down
    level = max(seen, key=lambda s: s[0])
    assert level[1] == (0, 0)  # the eye level: the weapon in the middle, up
    assert math.isclose(level[0], 0.0, abs_tol=0.002)
