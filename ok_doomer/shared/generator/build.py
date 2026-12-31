"""A plan (`plan`) as a map: its walls, ceilings, areas and facings, its
doors and lifts. An ordinary GameMap, so everything that plays, checks or
draws a map file does the same with it."""

import math

from ok_doomer.shared.generator.plan import (
    BOSS,
    GENTS,
    LADIES,
    LOBBY,
    OFFICE,
    SUPPLY,
    Cell,
    Plan,
    Room,
)
from ok_doomer.shared.mapfile import (
    AREA_CHARS,
    DEFAULT_CEILING,
    DEFAULT_FACING,
    DEFAULT_WALL,
    EMPTY,
    EXECUTIVE,
    LIFT_CAR,
    SERVICE,
    WASHROOM,
    GameMap,
    Thing,
    format_map,
    parse_map,
)
from ok_doomer.shared.mapfile import LOBBY as LOBBY_AREA
from ok_doomer.shared.mapfile import OFFICE as OFFICE_AREA

WINDOW = 4  # wall types ([walls] characters: GAME.md, "Walls")
CAR_WALL = 20
TWO_STOREYS = 16  # units: the ceiling of `TALL` rooms
TALL = (BOSS,)
LINTEL = 6  # units: a doorway's ceiling, and a lift car's
AREAS = {
    LOBBY: LOBBY_AREA,
    BOSS: EXECUTIVE,
    OFFICE: EXECUTIVE,
    GENTS: WASHROOM,
    LADIES: WASHROOM,
    SUPPLY: SERVICE,
}
UNLIT = (LOBBY, GENTS, LADIES, SUPPLY)  # rooms with no windows
COMPASS = {(0, -1): 0, (1, 0): 1, (0, 1): 2, (-1, 0): 3}  # as [facing] counts
LIFT_LOCK = "gold"  # what the boss carries (GAME.md, Enemies)

assert len(AREA_CHARS) == 6


class Sheet:
    """A map being drawn: its grids, and the things placed so far."""

    def __init__(self, plan: Plan, storey: str, name: str) -> None:
        self.plan, self.storey, self.name = plan, storey, name

        def grid(value: int) -> list[list[int]]:
            return [[value] * plan.width for _ in range(plan.height)]

        self.walls, self.floor = grid(DEFAULT_WALL), grid(0)
        self.ceiling, self.facing = grid(DEFAULT_CEILING), grid(DEFAULT_FACING)
        self.areas = grid(OFFICE_AREA)
        self.things: list[Thing] = []
        self.used: set[Cell] = set()  # cells with something standing in them
        # Desks a pass could lie on, within reach of the floor: whose room,
        # and where; and where the boss stands (x, y, angle in degrees).
        self.perches: list[tuple[Room, float, float]] = []
        self.throne = (0.0, 0.0, 0)

    def put(self, thing: str, x: float, y: float, angle: float = 0.0, **props: str) -> None:
        """A thing at (x, y), its angle in degrees (as a map file has them:
        with `at=`, for the parser to place). Rounded, to keep the text short:
        it's sent to every client."""
        turn = math.radians(round(angle) % 360)
        self.things.append(Thing(thing, round(x, 2), round(y, 2), turn, tuple(props.items())))

    def game_map(self) -> GameMap:
        """The map, as its text says: through the parser, which places the
        things against walls and refuses what a map can't have."""

        def done(grid: list[list[int]]) -> tuple[tuple[int, ...], ...]:
            return tuple(tuple(row) for row in grid)

        drawn = GameMap(
            self.name,
            self.plan.width,
            self.plan.height,
            done(self.walls),
            done(self.floor),
            done(self.ceiling),
            tuple(self.things),
            done(self.facing),
            done(self.areas),
            self.storey,
        )
        return parse_map(format_map(drawn))


def draw(plan: Plan, storey: str, name: str) -> Sheet:
    """The plan's walls, doorways, doors and lifts."""
    sheet = Sheet(plan, storey, name)
    for corridor in plan.corridors:
        for x, y in corridor.cells():
            sheet.walls[y][x] = EMPTY
    for room in plan.rooms:
        for x, y in room.rect.cells():
            sheet.walls[y][x] = EMPTY
            sheet.areas[y][x] = AREAS.get(room.use, OFFICE_AREA)
            if room.use in TALL:
                sheet.ceiling[y][x] = TWO_STOREYS
        if room.use not in UNLIT:
            _windows(sheet, room.rect.cells())
        for doorway in room.doorways:
            x, y = doorway.cell
            sheet.walls[y][x] = EMPTY
            sheet.ceiling[y][x] = LINTEL
            if doorway.door:
                # Sliding doors open towards the room, the rest out of it
                # (LEVELS.md, "Doors and corridors").
                way = degrees(doorway.out) + (180 if doorway.door == "door_sliding" else 0)
                lock = {"lock": doorway.lock} if doorway.lock else {}
                sheet.put(doorway.door, x + 0.5, y + 0.5, way, **lock)
    for corridor in plan.corridors:
        _windows(sheet, corridor.cells())
    _lifts(sheet)
    return sheet


def _windows(sheet: Sheet, cells: list[Cell]) -> None:
    """Windows where these cells meet the outside."""
    w, h = sheet.plan.width, sheet.plan.height
    for x, y in cells:
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if nx in (0, w - 1) or ny in (0, h - 1):
                sheet.walls[ny][nx] = WINDOW


def _lifts(sheet: Sheet) -> None:
    """The lift cars, walled in steel; the team arrives in the middle one."""
    plan = sheet.plan
    out = plan.lift_out
    along = (out[1], out[0])  # the way the row of lifts runs
    away = (-out[0], -out[1])
    ends = [
        (x + k * along[0], y + k * along[1]) for x, y in plan.lifts for k in (-1, 1)
    ]  # (the cells between two cars come up twice)
    for x, y in ends:
        sheet.walls[y][x] = CAR_WALL
        sheet.facing[y][x] = COMPASS[away]
    for i, (x, y) in enumerate(plan.lifts):
        bx, by = x + away[0], y + away[1]
        sheet.walls[by][bx] = CAR_WALL
        sheet.facing[by][bx] = COMPASS[out]  # its mirror, into the car
        sheet.walls[y][x] = EMPTY
        sheet.ceiling[y][x] = LINTEL
        sheet.areas[y][x] = LIFT_CAR
        here = i == len(plan.lifts) // 2
        elsewhere = {} if here else {"car": ("B1", "5")[i > 0]}
        sheet.put("door_lift", x + 0.5, y + 0.5, degrees(out), lock=LIFT_LOCK, **elsewhere)
        sheet.put("ceiling_light", x + 0.5, y + 0.5)
        if here:
            sheet.put("coop_start", x + 0.5, y + 0.5, degrees(out))


def degrees(way: Cell) -> int:
    """A direction as a map file's angle."""
    return {(1, 0): 0, (0, 1): 90, (-1, 0): 180, (0, -1): 270}[way]
