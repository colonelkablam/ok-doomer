"""What a boss leaves behind (docs/DESIGN.md, "Runs"): weapons, each for one
player, new to them or one level up (weapons.LEVELS).

Together, one each, for their own class (or anyone's: the staple gun); one
they haven't got first. Alone, two of what you could have, and you take
one: the other goes. They're taken with E, facing one, not by walking over
it, so a choice is never an accident. Nobody sees or takes another's.

combat.py drops them (`offers` says which), sim.py takes them.
"""

import math
import random
from collections.abc import Iterable, Mapping

from ok_doomer.shared.pickups import HEIGHT_REACH, Loot
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.roles import role_of
from ok_doomer.shared.weapons import LEVELS, MAX_LEVEL, held

LOOT_REACH = 1.1  # cells
LOOT_CONE = math.cos(math.radians(50))  # roughly facing it


def next_level(weapons: str, levels: Mapping[str, int], name: str) -> int:
    """The level `name` would be, found now: 1 if they haven't got it."""
    return levels.get(name, 1) + 1 if name in held(weapons) else 1


def offers(player: PlayerState, classes: bool, rng: random.Random) -> list[str]:
    """What a boss drops for `player`: one weapon with `classes`, else two."""
    could = [
        name
        for name in LEVELS
        if (not classes or role_of(name) in (None, player.role))
        and next_level(player.weapons, player.levels, name) <= MAX_LEVEL
    ]
    rng.shuffle(could)
    if not classes:
        return could[:2]
    could.sort(key=lambda name: name in held(player.weapons))  # (stable: new ones first)
    return could[:1]


def in_reach(loot: Iterable[Loot], player: PlayerState) -> Loot | None:
    """The one of `player`'s that E would take: near, and the most nearly
    faced."""
    best, best_facing = None, LOOT_CONE
    for item in loot:
        if item.owner != player.id or player.dead or abs(item.z - player.z) > HEIGHT_REACH:
            continue
        dx, dy = item.x - player.x, item.y - player.y
        d = math.hypot(dx, dy)
        if d > LOOT_REACH:
            continue
        facing = 1.0 if d < 0.1 else (dx * math.cos(player.angle) + dy * math.sin(player.angle)) / d
        if facing > best_facing:
            best, best_facing = item, facing
    return best
