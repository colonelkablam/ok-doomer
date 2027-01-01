"""Enemies by team size (LEVELS.md, "Enemies by team size"; agreed with the
user 28 Dec 2026): a floor's map has the enemies for one player, and each
player more brings as many ordinary ones again, standing by the first.
Bosses don't multiply: they've more health (EnemyType.health_per_player).

Done once, as the lift arrives (spawn.arrive_on_floor): the team's fixed for
the run by then. They go after the map's own, so those keep their ids (what
each carries is worked out by both ends: World.drops), and carry nothing.
"""

import math
from dataclasses import replace

from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.steering import move_by
from ok_doomer.shared.world import World

RINGS = (0.8, 1.2, 1.6, 2.2, 3.0)  # cells from the first: the nearest with room
WAYS = 12  # spots round each ring
GAP = 0.15  # cells between bodies
STRIDE = 0.2  # cells: how it's walked out there, a step at a time


def reinforce(world: World, more: int) -> None:
    """`more` of each ordinary enemy, beside it."""
    for first in [e for e in world.enemies if not e.kind.boss]:
        for _ in range(more):
            put_another(world, first)


def put_another(world: World, first: Enemy) -> None:
    """One more of `first`, beside it."""
    world.enemies.append(_beside(world, first))
    world.next_id += 1


def _beside(world: World, first: Enemy) -> Enemy:
    """Another of `first`, at the nearest clear spot it could walk to in a
    straight line without a step up or down; none: on the same spot (they
    push apart as they move)."""
    others = world.enemies
    for ring in RINGS:
        for way in range(WAYS):
            angle = first.angle + math.tau * way / WAYS
            x, y = first.x + math.cos(angle) * ring, first.y + math.sin(angle) * ring
            another = replace(first, id=world.next_id)
            if any(
                math.hypot(o.x - x, o.y - y) < o.kind.radius + first.kind.radius + GAP
                for o in others
            ):
                continue
            world.enemies = []  # (only what's built is in its way)
            steps = math.ceil(ring / STRIDE)
            for _ in range(steps):
                move_by(world, another, (x - first.x) / steps, (y - first.y) / steps)
            world.enemies = others
            if math.hypot(another.x - x, another.y - y) < 0.02 and another.z == first.z:
                return another
    return replace(first, id=world.next_id)
