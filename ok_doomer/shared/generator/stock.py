"""What a floor's played for: its enemies and boss, the red pass and the
boss's gold one, weapons, ammo and lives, by the run's schedule
(`schedule`). Put in once it's furnished, in what's left clear.

The team's only known as the lift leaves the ground floor, so a floor's
stocked and checked for every class, and what's for the absent ones is
taken out at the end (`for_team`): taking boxes out can't spoil a floor,
and it's the same for any team but for them. Alone, it's another's count.
"""

import math
import random
from collections.abc import Collection
from dataclasses import replace

from ok_doomer.shared.dispensers import DISPENSERS
from ok_doomer.shared.enemies import ENEMY_TYPES
from ok_doomer.shared.generator.build import Sheet, degrees
from ok_doomer.shared.generator.plan import (
    BOSS,
    BOSS_PASS,
    BREAK,
    GENTS,
    LADIES,
    LOBBY,
    MEETING,
    SUPPLY,
    WORK,
    Cell,
    Misfit,
    Room,
)
from ok_doomer.shared.generator.schedule import FloorRules, Team, ammo_box, heavy_weapon
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.routes import Routes
from ok_doomer.shared.run_checks import CONTRACT_OFF, LIFT_CLEAR
from ok_doomer.shared.supplies import BOSS_NEED, CHARGE_WORTH
from ok_doomer.shared.things import BREAKER
from ok_doomer.shared.weapons import AMMO_PICKUPS, WEAPONS

NO_ENEMIES = (LOBBY, GENTS, LADIES, SUPPLY, BOSS)  # (his guards are put with him)
BOSS_SHARE = 1 / 3  # of the boxes: in his room (LEVELS.md, "Supplies")
STAPLES = 2  # boxes: the slack
BREAKER_WALK = 25  # cells from the lift, at least (the boss is about 50)
ENEMY_GAP = 3  # cells between two enemies' places
CLIMB = 0.125  # walls: what enemies step up


class Stock:
    """Placing on a furnished floor."""

    def __init__(self, sheet: Sheet, rng: random.Random) -> None:
        self.sheet, self.rng = sheet, rng
        plan = sheet.plan
        self.ways = Routes(sheet.game_map(), climb=CLIMB, radius=0.25)
        self.lift = plan.lifts[len(plan.lifts) // 2]
        self.walk = self.ways.distances(self.lift)
        self.doors = {
            (d.cell[0] + k * d.out[0], d.cell[1] + k * d.out[1])
            for room in plan.rooms
            for d in room.doorways
            for k in (-1, 0, 1)
        }

    def clear(self, cells: list[Cell]) -> list[Cell]:
        """Those with nothing in them, not in anyone's way."""
        return [
            c
            for c in cells
            if self.sheet.walls[c[1]][c[0]] == 0
            and c not in self.sheet.used
            and c not in self.doors
            and c in self.walk
        ]

    def roomy(self, cells: list[Cell]) -> list[Cell]:
        """Clear cells with clear ones nearly all round: for an enemy, and a
        bigger team's extras beside it."""
        clear = set(self.clear(cells))
        return [
            (x, y)
            for x, y in sorted(clear)
            if sum((x + i, y + j) in clear for i in (-1, 0, 1) for j in (-1, 0, 1)) >= 6
        ]

    def put(self, thing: str, cell: Cell, turn: float = 0.0, **props: str) -> None:
        self.sheet.put(thing, cell[0] + 0.5, cell[1] + 0.5, turn, **props)
        self.sheet.used.add(cell)

    def spread(self, thing: str, n: int, cells: list[Cell]) -> None:
        """`n` of `thing` over `cells`, each the furthest from the others of
        a few places tried."""
        taken: list[Cell] = []
        for _ in range(n):
            free = self.clear(cells)
            if not free:
                raise Misfit(f"no room for the {thing}")
            tried = self.rng.sample(free, min(8, len(free)))
            cell = max(tried, key=lambda c: min((math.dist(c, t) for t in taken), default=0.0))
            self.put(thing, cell)
            taken.append(cell)


def populate(sheet: Sheet, rng: random.Random, rules: FloorRules) -> None:
    """The enemies, the boss and the passes."""
    s = Stock(sheet, rng)
    if rules.dark:
        _check_breaker(s)
    boss = sheet.plan.room(BOSS)
    x, y, turn = sheet.throne
    sheet.put(rules.boss, x, y, turn, drops="pass_gold")
    sheet.used.add((int(x), int(y)))
    room, px, py = rng.choice(sheet.perches)
    sheet.put(f"pass_{BOSS_PASS}", px, py)
    kinds = ["manager"] * rules.managers + ["drone"] * (rules.drones - rules.guards)
    guards = ["drone"] * rules.guards
    placed: list[Cell] = [(int(x), int(y))]

    def post(kind: str, cells: list[Cell]) -> bool:
        spots = [
            c
            for c in s.roomy(cells)
            if s.walk[c] >= LIFT_CLEAR + 1 and all(math.dist(c, p) >= ENEMY_GAP for p in placed)
        ]
        if not spots:
            return False
        cell = rng.choice(spots)
        s.put(kind, cell, rng.randrange(0, 360, 15))
        placed.append(cell)
        return True

    for kind in guards:
        if not post(kind, boss.rect.cells()):
            raise Misfit("no room for the boss's guards")
    # One with the pass; the rest by how big the rooms are, a corridor too.
    post(kinds.pop(0), room.rect.cells())
    places = [r.rect.cells() for r in sheet.plan.rooms if r.use not in NO_ENEMIES]
    places.append([c for r in sheet.plan.corridors for c in r.cells()])
    rng.shuffle(kinds)
    for kind in kinds:
        for _ in range(12):
            if post(kind, rng.choices(places, [len(p) for p in places])[0]):
                break
        else:
            raise Misfit("no room for the enemies")


def _check_breaker(s: Stock) -> None:
    """There's a breaker, and it's a trip through the dark to it."""
    walks = [s.walk.get((int(t.x), int(t.y)), 0) for t in s.sheet.things if t.type == BREAKER.name]
    if not walks or min(walks) < BREAKER_WALK:
        raise Misfit("the breaker's too near the lift")


def supply(sheet: Sheet, rng: random.Random, rules: FloorRules, team: Team, seed: int) -> None:
    """The weapons, ammo and lives (`team`: every class, or someone alone.
    What's for a class not there is taken out after: `for_team`)."""
    s = Stock(sheet, rng)
    plan = sheet.plan
    boss = plan.room(BOSS).rect.cells()
    about = [
        c for r in plan.rooms if r.use not in (LOBBY, BOSS, GENTS, LADIES) for c in r.rect.cells()
    ]
    about += [c for r in plan.corridors for c in r.cells()]
    if rules.contracts:
        _contracts(s, rules)
    stocked = team.stocked(seed)
    if rules.heavy:
        _by_the_first_doorway(s, [heavy_weapon(role) for role in stocked])
    s.spread("staples", STAPLES, about)
    for role in stocked:
        weapon = WEAPONS[heavy_weapon(role)]
        box = ammo_box(role)
        worth = AMMO_PICKUPS[box][1] * weapon.damage
        n = round((rules.ammo * _need(rules, role) - _charge(sheet, role, team)) / worth)
        by_boss = round(n * BOSS_SHARE)
        s.spread(box, by_boss, boss)
        s.spread(box, n - by_boss, about)


def for_team(game_map: GameMap, roles: Collection[str]) -> GameMap:
    """A floor stocked for every class, less what's for those not in `roles`
    (none: nobody's chosen, or they're alone; all of it)."""
    absent = [role for role in ROLES if roles and role not in roles]
    theirs = {thing for role in absent for thing in (heavy_weapon(role), ammo_box(role))}
    return replace(game_map, things=tuple(t for t in game_map.things if t.type not in theirs))


def _need(rules: FloorRules, role: str) -> float:
    """As `supplies.need`, from the schedule."""
    health = {"manager": rules.managers, "drone": rules.drones}
    ordinary = sum(ENEMY_TYPES[kind].health * n for kind, n in health.items())
    return ordinary + BOSS_NEED[role] * ENEMY_TYPES[rules.boss].health


def _charge(sheet: Sheet, role: str, team: Team) -> float:
    if team.alone:
        return 0.0  # the Newb can't use it
    kinds = [DISPENSERS.get(t.type) for t in sheet.things]
    return CHARGE_WORTH * sum(k.allowance for k in kinds if k is not None and k.role == role)


def _by_the_first_doorway(s: Stock, weapons: list[str]) -> None:
    """Weapons just inside the open doorway nearest the lift: seen from the
    corridor, going by."""
    doorways = [
        (s.walk[d.cell], room, d)
        for room in s.sheet.plan.rooms
        if room.use in (WORK, BREAK)
        for d in room.doorways
    ]
    _, room, doorway = min(doorways, key=lambda found: found[0])
    x, y = doorway.cell[0] - 2 * doorway.out[0], doorway.cell[1] - 2 * doorway.out[1]
    near = sorted(s.clear(room.rect.cells()), key=lambda c: math.dist(c, (x, y)))
    if len(near) < len(weapons):
        raise Misfit("no room for the weapons")
    for weapon, cell in zip(weapons, near, strict=False):
        s.put(weapon, cell, degrees(doorway.out))


def _contracts(s: Stock, rules: FloorRules) -> None:
    """Lives: in the supply room if that's far enough off the way to the
    boss, else in another room that is. Not by the breaker: everyone goes
    there, and it's to be found."""
    plan = s.sheet.plan
    r = plan.room(BOSS).rect
    to_boss = s.ways.distances(((r.x0 + r.x1) // 2, (r.y0 + r.y1) // 2))
    straight = to_boss[s.lift]

    def off(cell: Cell) -> float:
        return (s.walk[cell] + to_boss.get(cell, 0) - straight) / 2

    def places(room: Room) -> list[Cell]:
        return [c for c in s.clear(room.rect.cells()) if off(c) >= CONTRACT_OFF]

    nowhere = (LOBBY, BOSS, MEETING, GENTS, LADIES, *((SUPPLY,) if rules.dark else ()))
    rooms = [r for r in plan.rooms if r.use not in nowhere]
    s.rng.shuffle(rooms)
    rooms.sort(key=lambda r: r.use != SUPPLY)
    for _ in range(rules.contracts):
        cells = next((found for r in rooms if (found := places(r))), None)
        if cells is None:
            raise Misfit("nowhere off the way for the contract")
        s.put("contract", s.rng.choice(cells))
