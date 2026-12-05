"""Box models as rows (client/boxrows.py) give exactly what the boxes did
one at a time: render._placed (spinning pickups, by the clock) and
render._powered (lamps by the clock and the power, screens in a power cut)
stay as the reference, and the culling is checked against the per-box
version it replaced. The golden frames (test_golden_frames.py) check the
whole frame, at time 0."""

import math

import numpy as np
import pytest

from ok_doomer.client import boxrows
from ok_doomer.client.boxes import BOX_MODELS, SPINNING, PlacedBox
from ok_doomer.client.boxrows import FIELDS, Rows, ThingBoxes, box_reach, rows_of
from ok_doomer.client.render import (
    NEAR_PLANE,
    Camera,
    Renderer,
    SpriteInstance,
    _placed,
    _powered,
    sprites_from_things,
)
from ok_doomer.client.session import world_boxes
from ok_doomer.shared.mapfile import load_map
from ok_doomer.shared.world import new_world

OFFICE = load_map("maps/office.map")
ARENA = load_map("maps/arena.map")
NOWS = (0.0, 0.37, 1.9, 12.5, 61.03)


def _same(a: Rows, b: Rows) -> None:
    assert len(a) == len(b)
    for name in FIELDS:
        assert np.array_equal(getattr(a, name), getattr(b, name)), name


def _all_boxes(game_map, now: float) -> list[PlacedBox]:  # type: ignore[no-untyped-def]
    world = new_world(game_map, "coop" if game_map is OFFICE else "deathmatch")
    things = [
        _placed(s, box, now)
        for s in sprites_from_things(game_map)
        for box in BOX_MODELS.get(s.name, ())
    ]
    return world_boxes(world) + things


@pytest.mark.parametrize("power", [True, False])
@pytest.mark.parametrize("now", NOWS)
def test_powered_rows_are_the_boxes_powered_one_at_a_time(power: bool, now: float) -> None:
    boxes = _all_boxes(OFFICE, now)
    assert any(b.box.indicator and b.box.blink for b in boxes)  # blinking lamps in it
    assert any(b.box.off_faces for b in boxes)  # and screens
    expected = rows_of([q for p in boxes if (q := _powered(p, power, now)) is not None])
    expected.glow = np.array(
        [q.box.glow for p in boxes if (q := _powered(p, power, now)) is not None], dtype=bool
    )
    _same(boxrows.powered(rows_of(boxes), power, now), expected)


@pytest.mark.parametrize("now", NOWS)
def test_things_gathered_are_placed_as_one_at_a_time(now: float) -> None:
    """Including the spinning pickups, turned and bobbed by the clock."""
    sprites = sprites_from_things(ARENA)
    assert any(s.name in SPINNING for s in sprites)
    expected = rows_of(
        [_placed(s, box, now) for s in sprites for box in BOX_MODELS.get(s.name, ())],
        culled=True,
    )
    things = ThingBoxes()
    things.gather(sprites, 0.0)  # kept from an earlier frame: spin put right now
    gathered = things.gather(sprites, now)
    assert gathered is not None
    _same(gathered, expected)


def test_a_taken_pickup_s_boxes_go_with_it() -> None:
    sprites = sprites_from_things(ARENA)
    things = ThingBoxes()
    full = things.gather(sprites, 0.0)
    gun = next(i for i, s in enumerate(sprites) if s.name == "staple_gun")
    without = things.gather(sprites[:gun] + sprites[gun + 1 :], 0.0)
    assert full is not None and without is not None
    assert len(full) - len(without) == len(BOX_MODELS["staple_gun"])
    expected = rows_of(
        [
            _placed(s, b, 0.0)
            for s in sprites[:gun] + sprites[gun + 1 :]
            for b in BOX_MODELS.get(s.name, ())
        ],
        culled=True,
    )
    _same(without, expected)


def test_nothing_with_a_model_is_none() -> None:
    assert ThingBoxes().gather([SpriteInstance("exit", 1.0, 1.0)], 0.0) is None


def test_the_cache_starts_again_rather_than_grow_for_ever(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(boxrows, "MAX_THINGS", 3)
    things = ThingBoxes()
    for i in range(10):  # a chair at a new place each frame: never seen again
        rows = things.gather([SpriteInstance("chair", 1.0 + i, 1.0)], 0.0)
        assert rows is not None and len(rows) == len(BOX_MODELS["chair"])
        assert len(things._seen) <= 4


def test_a_new_map_forgets_the_last_one_s_things() -> None:
    r = Renderer.__new__(Renderer)  # only the box caches are wanted
    r._map_boxes_map = None
    r._things = ThingBoxes()
    r._map_boxes_for(OFFICE)
    r._things.gather(sprites_from_things(OFFICE), 0.0)
    assert r._things._seen
    r._map_boxes_for(ARENA)
    assert not r._things._seen


def _in_view_one_at_a_time(
    r: Renderer, boxes: list[PlacedBox], camera: Camera
) -> tuple[list[int], list[int], list[int]]:
    """The culling as it was, a box at a time (the reference)."""
    w = r.config.width
    cos_a, sin_a = math.cos(camera.angle), math.sin(camera.angle)
    half_fov = math.atan((w / 2) / r.projection)
    kept, c0s, c1s = [], [], []
    for i, p in enumerate(boxes):
        reach = box_reach(p.box)
        dx, dy = p.x - camera.x, p.y - camera.y
        depth = dx * cos_a + dy * sin_a
        lateral = -dx * sin_a + dy * cos_a
        dist = math.hypot(depth, lateral)
        if dist <= reach + NEAR_PLANE:
            lo, hi = -half_fov, half_fov
        else:
            centre, spread = math.atan2(lateral, depth), math.asin(reach / dist)
            lo, hi = max(centre - spread, -half_fov), min(centre + spread, half_fov)
            if lo >= hi:
                continue
        c0 = max(0, math.floor(w / 2 + math.tan(lo) * r.projection - 1))
        c1 = min(w, math.ceil(w / 2 + math.tan(hi) * r.projection + 1))
        if c0 < c1:
            kept.append(i)
            c0s.append(c0)
            c1s.append(c1)
    return kept, c0s, c1s


def test_culling_all_at_once_keeps_what_one_at_a_time_kept() -> None:
    from ok_doomer.client.bench import VIEWS, renderer

    r = renderer()
    boxes = _all_boxes(OFFICE, 0.0)
    marked = rows_of(boxes)
    marked.blink = np.arange(len(boxes), dtype=np.float64)  # each row's index, to read back
    cameras = [Camera(v.x, v.y, math.radians(v.angle)) for v in VIEWS if v.map == "office.map"]
    cameras += [Camera(3.3, 11.9, a) for a in np.linspace(0, math.tau, 13)]
    for camera in cameras:
        kept, c0, c1 = r._in_view(marked, camera)
        expected = _in_view_one_at_a_time(r, boxes, camera)
        assert kept.blink.astype(int).tolist() == expected[0]
        assert c0.tolist() == expected[1] and c1.tolist() == expected[2]
