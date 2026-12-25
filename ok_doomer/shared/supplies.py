"""Has a boss's floor the supplies for either class to win it? (LEVELS.md,
"Supplies"; the user, 25 Dec 2026: balance levels with the ammo and the
special charges.) The map checker (shared/validate.py) asks, and the
generator will place by it.

One number for each class, in points of damage. What's needed: the health of
the floor's ordinary enemies, plus its boss's times BOSS_NEED (for one
player). What's there: the ammo boxes for the class's heavy weapon, every
round at its full damage, plus its charge at CHARGE_WORTH a point. Misses
and splash are in the needs, which were measured, not worked out: scripted
fights, where these gave each class about nine wins in ten.
"""

from ok_doomer.shared.dispensers import charge_by_role
from ok_doomer.shared.enemies import ENEMY_TYPES
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.weapons import AMMO_PICKUPS, STAPLE_GUN, WEAPONS

# The IT Guy needs more for a boss: it's frozen for 1 s in 7, so his
# floppies there are only damage, and he has half the health to spend.
BOSS_NEED = {"caretaker": 1.5, "it_guy": 2.0}
# 100 charge did as much in a boss fight as 300 damage of ammo, for both.
CHARGE_WORTH = 3
MOST = 1.5  # times the need: more, and running out is never a worry
CHARGE_BAND = (100, 250)  # each class's charge on a floor
CHARGE_APART = 4 / 3  # neither class's more than this times the other's


def need(game_map: GameMap, role: str) -> float:
    """The damage `role` needs supplied to clear the floor."""
    total = 0.0
    for t in game_map.things:
        kind = ENEMY_TYPES.get(t.type)
        if kind is not None:
            total += kind.health * (BOSS_NEED[role] if kind.boss else 1.0)
    return total


def supplied(game_map: GameMap, role: str) -> float:
    """The damage the floor's boxes and charge give `role`."""
    total = float(CHARGE_WORTH * charge_by_role(game_map).get(role, 0))
    for name in _heavy(role):
        weapon = WEAPONS[name]
        for t in game_map.things:
            ammo, amount = AMMO_PICKUPS.get(t.type, ("", 0))
            if ammo == weapon.ammo:
                total += amount * weapon.damage
    return total


def _heavy(role: str) -> list[str]:
    return [w for w in ROLES[role].weapons if WEAPONS[w].ammo]


def check_supplies(game_map: GameMap) -> list[str]:
    """What's wrong with a boss's floor's supplies, a sentence each. A floor
    with no boss (the ground floor, a test room) isn't held to it."""
    kinds = [ENEMY_TYPES[t.type] for t in game_map.things if t.type in ENEMY_TYPES]
    if not any(k.boss for k in kinds):
        return []
    out = []
    types = {t.type for t in game_map.things}
    for name in (STAPLE_GUN.name, *(w for role in ROLES for w in _heavy(role))):
        if name not in types:  # dying, you lose yours: you must find another
            out.append(f"a boss's floor needs a {name}")
    for role in ROLES:
        want, have = need(game_map, role), supplied(game_map, role)
        if not want <= have <= want * MOST:
            few = "too little" if have < want else "too much"
            out.append(
                f"{few} ammo and charge for {ROLES[role].title}: worth {have:g} damage, "
                f"should be {want:g} to {want * MOST:g}"
            )
    charge = charge_by_role(game_map)
    each = [charge.get(role, 0) for role in ROLES]
    low, high = CHARGE_BAND
    if min(each) < low or max(each) > high:
        out.append(f"each class's charge should be {low} to {high}, not {each}")
    elif max(each) > min(each) * CHARGE_APART:
        out.append(f"the classes' charge is too far apart: {each}")
    return out
