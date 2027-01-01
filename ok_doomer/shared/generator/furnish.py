"""Furnishing a floor (docs/LEVELS.md, "Furniture and layout conventions"):
a function for each use of room, fitted to its size, and one for the
corridors. Lights, posters, plants, and what's useful in the furniture too:
coffee, coolers and the classes' charge sources, a set number a floor (the
supplies' other half, weapons and ammo, comes later).

A `Space` is the room's cells as they fill up. Things against a wall are
written with `at=`, so the map parser places them by their size.
"""

import random
from collections.abc import Callable, Iterable

from ok_doomer.shared.generator.build import COMPASS, WINDOW, Sheet, degrees
from ok_doomer.shared.generator.plan import (
    BOSS,
    BREAK,
    EAST,
    GENTS,
    LADIES,
    LOBBY,
    MEETING,
    NORTH,
    OFFICE,
    SOUTH,
    SUPPLY,
    WEST,
    WORK,
    Cell,
    Rect,
    Room,
)
from ok_doomer.shared.generator.schedule import FloorRules
from ok_doomer.shared.mapfile import DEFAULT_WALL, EMPTY
from ok_doomer.shared.things import POSTER_SLOTS

WAYS = {NORTH: "n", EAST: "e", SOUTH: "s", WEST: "w"}  # `at=`: the wall's side
PARTITION, TABLE, OFFICE_DESK, DESK_PAIR = 3, 10, 11, 13  # wall types (GAME.md, "Walls")
DESK_UNITS = 2  # their height
CABINETS, CABINET_UNITS = 22, 4  # a bank of filing cabinets, back to back: cover
# At most this many pods in one work area, three or four pairs of desks each:
# each desk has two Macs, and many in view are slow (LEVELS.md,
# "Performance budget"). Past it, partitions: cover, and shorter views.
MOST_PODS = 6
LIGHT_GAP = 5  # cells between ceiling lights, about
CUPS = 7  # coffee cups in the work area
FACES = ("employee_mar", "employee_apr", "employee_may")
MOTTOES = ("synergy", "teamwork", "excellence")

Spot = tuple[Cell, Cell]  # a cell, and the way to the wall beside it


class Space:
    """A room (or the corridors) being furnished."""

    def __init__(
        self, sheet: Sheet, rng: random.Random, cells: Iterable[Cell], rules: FloorRules
    ) -> None:
        self.sheet, self.rng, self.rules = sheet, rng, rules
        self.cells = set(cells)
        # Not to be stood in: just inside or outside a doorway.
        self.doors = {
            (d.cell[0] + k * d.out[0], d.cell[1] + k * d.out[1])
            for room in sheet.plan.rooms
            for d in room.doorways
            for k in (-1, 1)
        } & self.cells
        self.used = sheet.used  # something stands in it
        self.hung: set[Spot] = set()  # something's on that wall

    def free(self, cell: Cell) -> bool:
        return cell in self.cells and cell not in self.used and cell not in self.doors

    def spots(self, solid: bool = False, sides: Iterable[Cell] = WAYS) -> list[Spot]:
        """Free cells with a wall beside them, and which side; `solid`: not
        a window or a lift's."""
        out = []
        for x, y in sorted(self.cells):
            if not self.free((x, y)):
                continue
            for way in sides:
                if (x + way[0], y + way[1]) in self.cells:
                    continue  # a pillar or a partition: left clear, to fight round
                wall = self.sheet.walls[y + way[1]][x + way[0]]
                if (wall == DEFAULT_WALL or (wall == WINDOW and not solid)) and (
                    (x, y),
                    way,
                ) not in self.hung:
                    out.append(((x, y), way))
        return out

    def stand(self, thing: str, solid: bool = False, **props: str) -> Spot | None:
        """`thing` against a wall somewhere, in the middle of its cell."""
        spots = self.spots(solid)
        if not spots:
            return None
        spot = self.rng.choice(spots)
        self.put_at(thing, spot, 0.0, **props)
        return spot

    def put_at(self, thing: str, spot: Spot, along: float, **props: str) -> None:
        """`thing` against `spot`'s wall, `along` cells from its middle."""
        (x, y), way = spot
        px, py = x + 0.5 + along * abs(way[1]), y + 0.5 + along * abs(way[0])
        self.sheet.put(thing, px, py, degrees((-way[0], -way[1])), at=WAYS[way], **props)
        self.used.add((x, y))
        self.hung.add(spot)

    def pair(self, solid: bool = True, sides: Iterable[Cell] = WAYS) -> tuple[Spot, Spot] | None:
        """Two free spots side by side on one wall."""
        spots = self.spots(solid, sides)
        pairs = []
        for (x, y), way in spots:
            beside = ((x + abs(way[1]), y + abs(way[0])), way)
            if beside in spots:
                pairs.append((((x, y), way), beside))
        return self.rng.choice(pairs) if pairs else None

    def cabinets(self) -> None:
        """Two or three filing cabinets in a row; twice over in Accounts."""
        for _ in range(2 if self.rules.filing else 1):
            spots = self.spots()
            if not spots:
                return
            spot = self.rng.choice(spots)
            for along in self.rng.choice(((-0.34, 0.0, 0.34), (-0.17, 0.17))):
                self.put_at("filing_cabinet", spot, along)

    def plants(self, n: int) -> None:
        """Ficuses in `n` of its corners."""
        corners = [
            (cell, a, b)
            for cell in sorted(self.cells)
            if self.free(cell)
            for a in (NORTH, SOUTH)
            for b in (EAST, WEST)
            if (cell[0] + b[0], cell[1]) not in self.cells
            and (cell[0], cell[1] + a[1]) not in self.cells
            and self._full((cell[0] + b[0], cell[1]))
            and self._full((cell[0], cell[1] + a[1]))
        ]
        for (x, y), a, b in self.rng.sample(corners, min(n, len(corners))):
            if (x, y) not in self.used:
                self.sheet.put("ficus", x + 0.5, y + 0.5, 0, at=WAYS[a] + WAYS[b])
                self.used.add((x, y))

    def _full(self, cell: Cell) -> bool:
        return self.sheet.walls[cell[1]][cell[0]] != EMPTY

    def hang(self, *kinds: str) -> None:
        """Posters side by side on one wall cell: a set of three, or one."""
        spots = self.spots(solid=True)
        if spots:
            slots = POSTER_SLOTS if len(kinds) > 1 else (POSTER_SLOTS[1],)
            self.posters(self.rng.choice(spots), dict(zip(slots, kinds, strict=True)))

    def posters(self, spot: Spot, kinds: dict[float, str]) -> None:
        (x, y), way = spot
        for slot, kind in kinds.items():
            px = x + (slot if way[1] else 0.5)
            py = y + (slot if way[0] else 0.5)
            self.sheet.put("poster", px, py, degrees((-way[0], -way[1])), kind=kind, at=WAYS[way])
        self.hung.add(spot)

    def sofa(self, kind: str = "sofa_three") -> None:
        """A sofa, and a coffee table with a fern in front of it."""
        spots = [
            ((x, y), way)
            for (x, y), way in self.spots()
            if self.free((x - way[0], y - way[1])) and self.free((x - 2 * way[0], y - 2 * way[1]))
        ]
        if not spots:
            return
        spot = self.rng.choice(spots)
        (x, y), way = spot
        self.put_at(kind, spot, 0.0)
        tx, ty = x + 0.5 - 0.65 * way[0], y + 0.5 - 0.65 * way[1]
        self.sheet.put("coffee_table", tx, ty, 0 if way[1] else 90)
        self.sheet.put("fern", tx + 0.12 * abs(way[1]), ty + 0.12 * abs(way[0]), 0)
        self.used.add((x - way[0], y - way[1]))

    def block(self, cell: Cell, wall: int, units: int = 0, way: Cell = NORTH) -> None:
        """A cell of desk, table (`units` high) or wall (0)."""
        x, y = cell
        self.sheet.walls[y][x], self.sheet.floor[y][x] = wall, units
        self.sheet.facing[y][x] = COMPASS[way]
        self.used.add(cell)

    def lights(self, rect: Rect, gap: int = LIGHT_GAP) -> None:
        """Ceiling lights, evenly, but not in a wall."""
        nx, ny = max(1, round(rect.width / gap)), max(1, round(rect.height / gap))
        for i in range(nx):
            for j in range(ny):
                x = int(rect.x0 + (i + 0.5) * rect.width / nx)
                y = int(rect.y0 + (j + 0.5) * rect.height / ny)
                if self.sheet.floor[y][x] == 0 and self.sheet.walls[y][x] != EMPTY:
                    x += 1 if x + 1 < rect.x1 else -1
                if self.sheet.floor[y][x] > 0 or self.sheet.walls[y][x] == EMPTY:
                    self.sheet.put("ceiling_light", x + 0.5, y + 0.5)

    def by(self, x: float, y: float, way: Cell) -> "Frame":
        return Frame(self.sheet, x, y, way)

    def turn(self, least: float, most: float) -> float:
        """A few degrees off square, either way."""
        return self.rng.choice((-1, 1)) * self.rng.uniform(least, most)

    def jitter(self, most: float) -> float:
        return self.rng.uniform(-most, most)


class Frame:
    """Placing things by where they are from a point, looking `way`: so many
    cells ahead, so many to the right."""

    def __init__(self, sheet: Sheet, x: float, y: float, way: Cell) -> None:
        self.sheet, self.x, self.y, self.way = sheet, x, y, way

    def at(self, ahead: float, right: float) -> tuple[float, float]:
        dx, dy = self.way
        return self.x + ahead * dx - right * dy, self.y + ahead * dy + right * dx

    def cell(self, ahead: float, right: float) -> Cell:
        x, y = self.at(ahead, right)
        return int(x), int(y)

    def put(self, thing: str, ahead: float, right: float, turn: float = 0, **props: str) -> None:
        x, y = self.at(ahead, right)
        self.sheet.put(thing, x, y, degrees(self.way) + turn, **props)


def furnish(sheet: Sheet, rng: random.Random, rules: FloorRules) -> None:
    """Furnish the whole floor."""
    for room in sheet.plan.rooms:
        ROOMS[room.use](Space(sheet, rng, room.rect.cells(), rules), room)
    _corridors(sheet, rng, rules)
    if rules.dark:
        _exit_signs(sheet)


def _exit_signs(sheet: Sheet) -> None:
    """The only light in a power cut, over the doorways that matter: the
    lobby's and the breaker room's (both sides), the boss's from the
    corridor, and the work area's from inside."""
    sides = {LOBBY: (1, -1), SUPPLY: (1, -1), BOSS: (1,), WORK: (-1,)}  # (1: the corridor's)
    for room in sheet.plan.rooms:
        for d in room.doorways:
            (x, y), (ox, oy) = d.cell, d.out
            for side in sides.get(room.use, ()):
                off = 0.52 * side  # just clear of the wall's face
                way = degrees((side * ox, side * oy))
                sheet.put("exit_sign", x + 0.5 + off * ox, y + 0.5 + off * oy, way)


def _back(room: Room) -> Cell:
    """The way from the room's (first) door to the wall across from it."""
    out = room.doorways[0].out
    return -out[0], -out[1]


def _lobby(s: Space, room: Room) -> None:
    lifts = tuple(-k for k in s.sheet.plan.lift_out)
    sides = [w for w in WAYS if w != lifts]
    pair = s.pair(sides=sides)
    if pair:  # the stock area: side by side
        s.put_at("coffee_machine", pair[0], 0.2)
        s.put_at("vending_machine", pair[1], -0.2)
    s.sofa("sofa_two")
    s.plants(2)
    s.hang("plan")
    s.stand("bin_tall", kind="steel")
    s.lights(room.rect)


def _boss(s: Space, room: Room) -> None:
    """His desk at the far wall, a table in the middle, a pillar towards
    each corner: things to hide behind, and to charge him into."""
    r, back = room.rect, _back(room)
    out = (-back[0], -back[1])
    wide, deep = (r.width, r.height) if back[1] else (r.height, r.width)
    # From the middle of the far wall, looking to the door.
    mid_x, mid_y = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
    far = s.by(mid_x + back[0] * deep / 2, mid_y + back[1] * deep / 2, out)
    far.put("executive_desk", 1.6, 0.0)
    far.put("pc", 1.68, 0.45, 180 + 15)
    far.put("phone", 1.62, -0.5, 180 + s.jitter(10))
    for row in range(3):
        for right in (-1.4, -0.5, 0.5, 1.4):
            s.used.add(far.cell(row + 0.5, right))
    for row in (3, deep - 4):
        for side in (-1, 1):
            s.block(far.cell(row + 0.5, side * (wide / 2 - 3.5)), DEFAULT_WALL)
    s.sheet.throne = (*far.at(3.1, 0.0), degrees(out))
    start = deep // 2 - 1
    shift = 0.0 if wide % 2 else 0.5
    for row in (start, start + 1):
        for right in (-1, 0, 1):
            s.block(far.cell(row + 0.5, right + shift), TABLE, DESK_UNITS)
    for ahead, right in ((start + 0.14, -0.9), (start + 1.86, 0.2), (start + 0.9, 1.36)):
        far.put("coffee_cup", ahead, right + shift, s.rng.randrange(360))
    s.stand("water_cooler", solid=True)
    s.stand("bin_clinical", solid=True)
    s.cabinets()
    s.sofa()
    s.plants(2)
    s.hang("excellence")
    s.lights(r)


def _work(s: Space, room: Room) -> None:
    """Pods of desks back to back in rows, an aisle round each."""
    r = room.rect
    across = r.width >= 8 and (r.height < 8 or s.rng.random() < 0.5)
    # `long`: the way a pod runs; `deep`: across the rows of them.
    long, deep = (r.width, r.height) if across else (r.height, r.width)
    size = s.rng.choice((3, 4)) if long >= 12 else 3
    gap = 2
    columns = max(1, (long - 4 + gap) // (size + gap))
    rows = max(1, (deep - 1) // 3)
    pitch = 4 if 4 * (rows - 1) + 5 <= deep else 3
    first = 2 + (deep - (pitch * (rows - 1) + 4)) // 2
    left = (long - columns * size - (columns - 1) * gap) // 2
    sites = [
        [(left + c * (size + gap) + k, first + n * pitch) for k in range(size)]
        for c in range(columns)
        for n in range(rows)
    ]
    s.rng.shuffle(sites)
    seats: list[Frame] = []
    filing = s.rules.filing
    pods = min(MOST_PODS, max(1, len(sites) // 2)) if filing else MOST_PODS
    for i, site in enumerate(sites):
        cells = [(r.x0 + a, r.y0 + b) if across else (r.x0 + b, r.y0 + a) for a, b in site]
        if any(c in s.doors for c in cells):
            continue
        if i >= pods and filing:
            for c in cells:
                s.block(c, CABINETS, CABINET_UNITS, NORTH if across else EAST)
            continue
        if i >= pods:
            if i % 3 != 2:  # a partition where a pod would be, or a gap
                for c in cells:
                    s.block(c, PARTITION)
            continue
        for c in cells:
            seats += _desk_pair(s, c, NORTH if across else EAST)
    for seat in s.rng.sample(seats, min(CUPS, len(seats))):
        seat.put("coffee_cup", 0.28, 0.32, s.rng.randrange(360))
    s.stand("water_cooler", solid=True)
    for _ in range(2 + r.area // 60):
        s.cabinets()
    s.plants(2)
    s.stand("bin", kind="steel")
    s.stand("bin", kind="steel")
    s.hang(*FACES)
    s.hang(s.rng.choice(MOTTOES))
    s.lights(r)


def _desk_pair(s: Space, cell: Cell, way: Cell) -> list[Frame]:
    """Two desks back to back, a Mac and a chair for each sitter (a few
    empty); the sitters' places."""
    s.block(cell, DESK_PAIR, DESK_UNITS, way)
    out = []
    for side in (way, (-way[0], -way[1])):
        seat = s.by(cell[0] + 0.5, cell[1] + 0.5, side)
        out.append(seat)
        if s.rng.random() < 0.85:
            seat.put("mac", 0.25 + s.jitter(0.012), 0.18 + s.jitter(0.04), s.turn(3, 10))
        seat.put("chair", 0.8 + s.jitter(0.05), 0.15 + s.jitter(0.05), 180 + s.jitter(25))
        s.used.add((cell[0] + side[0], cell[1] + side[1]))
    return out


def _office(s: Space, room: Room) -> None:
    r, back = room.rect, _back(room)
    deep = r.height if back[1] else r.width
    mid_x, mid_y = r.x0 + r.width // 2 + 0.5, r.y0 + r.height // 2 + 0.5
    if back[1]:
        y = r.y0 + 2.5 if back[1] < 0 else r.y1 - 2.5
        desk = s.by(mid_x, y, back)
    else:
        desk = s.by(r.x0 + 2.5 if back[0] < 0 else r.x1 - 2.5, mid_y, back)
    s.block(desk.cell(0, 0), OFFICE_DESK, DESK_UNITS, back)
    desk.put("mac", 0.24, 0.0, s.turn(3, 8))
    desk.put("phone", 0.05, 0.36, s.jitter(12))
    desk.put("chair", 0.8, s.jitter(0.05), 180 + s.jitter(20))
    s.sheet.perches.append((room, *desk.at(-0.3, -0.2)))
    s.used.add(desk.cell(1, 0))
    s.used.add(desk.cell(-1, 0))  # (room to walk up to it)
    s.cabinets()
    s.stand("bin", kind="wood")
    s.plants(1)
    if deep >= 6:
        s.stand("sofa_two")
    s.hang(s.rng.choice((*MOTTOES, "founder")))
    s.lights(r)


def _meeting(s: Space, room: Room) -> None:
    r = room.rect
    across = r.width >= r.height
    long, short = (r.width, r.height) if across else (r.height, r.width)
    n, thick = min(long - 4, 6), 2 if short >= 7 else 1
    a0, b0 = (long - n) // 2, (short - thick) // 2

    def cell(a: int, b: int) -> Cell:
        return (r.x0 + a, r.y0 + b) if across else (r.x0 + b, r.y0 + a)

    for a in range(a0, a0 + n):
        for b in range(b0, b0 + thick):
            s.block(cell(a, b), TABLE, DESK_UNITS)
        for b, turn in ((b0 - 1, -1), (b0 + thick, 1)):
            c = cell(a, b)
            if s.free(c):
                way = (0, turn) if across else (turn, 0)
                seat = s.by(c[0] + 0.5, c[1] + 0.5, way)  # looking away from the table
                seat.put("chair", -0.2 + s.jitter(0.06), s.jitter(0.12), 180 + s.jitter(25))
                s.used.add(c)
    end = s.by(cell(a0, b0)[0] + 0.5, cell(a0, b0)[1] + 0.5, WEST if across else NORTH)
    s.sheet.perches.append((room, *end.at(0.25, 0.0)))
    if short >= 10:  # a big one: pillars, to fight round
        for a in (2, long - 3):
            for b in (2, short - 3):
                if s.free(cell(a, b)):
                    s.block(cell(a, b), DEFAULT_WALL)
    s.cabinets()
    s.plants(2)
    s.stand("bin", kind="wood")
    s.hang(*MOTTOES)
    s.lights(r)


def _break(s: Space, room: Room) -> None:
    r = room.rect
    s.stand("coffee_machine", solid=True)
    s.stand("water_cooler", solid=True)
    s.sofa()
    s.sofa("sofa_two")
    if min(r.width, r.height) >= 6:
        c = (r.x0 + r.width // 2, r.y0 + r.height // 2)
        if s.free(c):
            s.block(c, TABLE, DESK_UNITS)
            for way in WAYS:
                seat = s.by(c[0] + 0.5, c[1] + 0.5, way)
                seat.put("chair", 0.78 + s.jitter(0.05), s.jitter(0.08), 180 + s.jitter(30))
                s.used.add(seat.cell(1, 0))
    s.plants(1)
    s.stand("bin_tall", kind="orange")
    s.hang("teamwork")
    s.lights(r)


def _washroom(s: Space, room: Room) -> None:
    """Three cells wide: cubicles across the far wall, basins down one side,
    urinals down the other (Gents)."""
    r, back = room.rect, _back(room)
    deep = r.height if back[1] else r.width
    door = room.doorways[0].cell
    # From the middle of the near wall, looking in.
    if back[1]:
        near = s.by(r.x0 + 1.5, door[1] + 0.5, back)
    else:
        near = s.by(door[0] + 0.5, r.y0 + 1.5, back)
    left, right = (back[1], -back[0]), (-back[1], back[0])
    s.put_at("cubicles_five", (near.cell(deep, 0), back), 0.0, kind=room.use)
    for side in (-1, 0, 1):
        s.used.add(near.cell(deep, side))
        s.used.add(near.cell(deep - 1, side))  # their doors swing out here
    along = s.rng.choice((-1, 1))
    walls = {-1: left, 1: right}
    s.put_at("basins_three", (near.cell(2, along), walls[along]), 0.0)
    if room.use == GENTS:
        s.put_at("urinals_two", (near.cell(3, -along), walls[-along]), 0.0)
        s.put_at("bin_clinical", (near.cell(1, -along), walls[-along]), 0.0)
        near.put("wet_floor_sign", 3.2, along * 0.4, 20)
    else:
        s.put_at("bin", (near.cell(1, -along), walls[-along]), 0.0, kind="chrome")
    dryer = (near.cell(1, along), walls[along])
    for off in (-0.12, 0.12):
        s.put_at("hand_dryer", dryer, off)
    s.posters((near.cell(2, -along), walls[-along]), {POSTER_SLOTS[1]: "wash_hands"})
    s.lights(r)


def _supply(s: Space, room: Room) -> None:
    """Files, and a run of minicomputer cabinets: the IT Guy's charge. In a
    power cut, the breaker."""
    if s.rules.dark:
        s.stand("breaker", solid=True)
    pair = s.pair()
    if pair:
        for i, kind in enumerate(("tape", "disk", "disk", "tape")):
            from_first = 0.5 + (i - 1.5) * 0.38  # cells: they stand across the two
            s.put_at("server", pair[i // 2], from_first - i // 2, kind=kind)
    for _ in range(3):
        s.cabinets()
    s.stand("mop_bucket")
    s.hang("high_voltage" if s.rules.dark else "accident")
    s.lights(room.rect)


def _corridors(sheet: Sheet, rng: random.Random, rules: FloorRules) -> None:
    corridors = sheet.plan.corridors
    s = Space(sheet, rng, (c for r in corridors for c in r.cells()), rules)
    for room in sheet.plan.rooms:  # what's what, on the wall by its door
        supply = "high_voltage" if rules.dark else "store"
        plate = {GENTS: "gents", LADIES: "ladies", SUPPLY: supply}.get(room.use)
        for d in room.doorways if plate else ():
            (x, y), out = d.cell, d.out
            for step in (-1, 1):
                cell = (x + out[0] + step * abs(out[1]), y + out[1] + step * abs(out[0]))
                spot = (cell, (-out[0], -out[1]))
                if plate and spot in s.spots(solid=True):
                    s.posters(spot, {POSTER_SLOTS[1 - step]: plate})
                    break
    s.stand("water_cooler", solid=True)
    s.stand("bin_tall", kind="orange")
    s.stand("bin_tall", kind="steel")
    s.plants(2)
    for kind in ("plan", *MOTTOES):
        s.hang(kind)
    if rules.filing:
        for _ in range(3):
            s.cabinets()
    lit: list[Cell] = []
    for r in corridors:  # one row of lights down each, none doubled at a turn
        n = max(1, round(max(r.width, r.height) / (LIGHT_GAP - 0.5)))
        for i in range(n):
            x = int(r.x0 + (i + 0.5) * r.width / n) if r.width >= r.height else r.x0
            y = int(r.y0 + (i + 0.5) * r.height / n) if r.height > r.width else r.y0
            if all(abs(x - a) + abs(y - b) >= 3 for a, b in lit):
                lit.append((x, y))
                sheet.put("ceiling_light", x + 0.5, y + 0.5)


ROOMS: dict[str, Callable[[Space, Room], None]] = {
    LOBBY: _lobby,
    BOSS: _boss,
    WORK: _work,
    BREAK: _break,
    GENTS: _washroom,
    LADIES: _washroom,
    SUPPLY: _supply,
    OFFICE: _office,
    MEETING: _meeting,
}
