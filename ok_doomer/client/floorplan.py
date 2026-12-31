"""Draw floors from above, to look at what the generator makes.

    python -m ok_doomer.client.floorplan --seed 41327 --storey 1
    python -m ok_doomer.client.floorplan --seed 1 --count 12 --out out/floors.png
    python -m ok_doomer.client.floorplan maps/floor1.map

Rooms by kind (colour, and a label for a generated one), walls dark, windows
blue; doors as bars (red: needs the red pass), lifts steel, furniture grey,
enemies red, the boss a big one, things to pick up yellow, health green.
`--count`: that many runs from `--seed` on, side by side. `--text` writes
the map file, to play it: python -m ok_doomer.client out/floor.map.
"""

import argparse
import math
from pathlib import Path

from ok_doomer.client.headless import save_png, use_dummy_video

use_dummy_video()

import pygame  # noqa: E402

from ok_doomer.shared.dispensers import DISPENSERS  # noqa: E402
from ok_doomer.shared.enemies import ENEMY_TYPES  # noqa: E402
from ok_doomer.shared.generator.floor import generate  # noqa: E402
from ok_doomer.shared.generator.plan import Room  # noqa: E402
from ok_doomer.shared.mapfile import (  # noqa: E402
    EXECUTIVE,
    LIFT_CAR,
    LOBBY,
    OFFICE,
    SERVICE,
    WASHROOM,
    GameMap,
    Thing,
    format_map,
    load_map,
)
from ok_doomer.shared.pickups import pickups_from_map  # noqa: E402
from ok_doomer.shared.placement import extents  # noqa: E402
from ok_doomer.shared.things import PASS_COLOURS, THING_TYPES  # noqa: E402

Colour = tuple[int, int, int]
SCALE = 20  # pixels a cell, one floor; ACROSS side by side, half that
ACROSS = 4
MARGIN = 10
PAPER, INK, WALL, WINDOW = (246, 244, 238), (40, 40, 44), (74, 76, 84), (112, 160, 206)
STEEL, FURNITURE, TABLE = (140, 146, 156), (128, 122, 116), (168, 140, 108)
ENEMY, PICKUP, HEALTH = (206, 52, 44), (232, 172, 20), (46, 150, 84)
FLOORS: dict[int, Colour] = {
    OFFICE: (226, 220, 206),
    EXECUTIVE: (222, 200, 196),
    LOBBY: (204, 216, 224),
    SERVICE: (206, 206, 200),
    LIFT_CAR: (190, 196, 206),
    WASHROOM: (200, 226, 222),
}
PASSES: dict[str, Colour] = {
    "blue": (44, 90, 200),
    "green": (40, 150, 70),
    "red": (210, 40, 40),
    "gold": (206, 156, 20),
}
NO_SIZE = 0.12  # cells: half a dot for things with no footprint


def draw_floor(
    game_map: GameMap, scale: int = SCALE, rooms: list[Room] | None = None
) -> pygame.Surface:
    """The floor from above, `scale` pixels a cell, `rooms` labelled."""
    out = pygame.Surface((game_map.width * scale, game_map.height * scale))
    out.fill(PAPER)
    for y in range(game_map.height):
        for x in range(game_map.width):
            pygame.draw.rect(
                out, _cell_colour(game_map, x, y), (x * scale, y * scale, scale, scale)
            )
    taken = {p.type for p in pickups_from_map(game_map)}
    for thing in game_map.things:
        _draw_thing(out, thing, scale, taken)
    font = pygame.font.Font(None, max(14, round(scale * 1.1)))
    for room in rooms or []:
        label = font.render(room.use.upper(), True, INK)
        r = room.rect
        if label.get_width() > r.width * scale:
            label = pygame.transform.rotate(label, 90)
        middle = ((r.x0 + r.x1) * scale // 2, (r.y0 + r.y1) * scale // 2)
        out.blit(label, label.get_rect(center=middle))
    return out


def _cell_colour(m: GameMap, x: int, y: int) -> Colour:
    if m.is_low_block(x, y):
        return TABLE
    if not m.is_solid(x, y):
        return FLOORS[m.area_at(x, y)]
    return {4: WINDOW, 20: STEEL}.get(m.wall_at(x, y), WALL)


def _draw_thing(out: pygame.Surface, t: Thing, scale: int, pickups: set[str]) -> None:
    def box(x0: float, x1: float, y0: float, y1: float, colour: Colour) -> None:
        left, top = round((t.x + x0) * scale), round((t.y + y0) * scale)
        w, h = round((x1 - x0) * scale), round((y1 - y0) * scale)
        pygame.draw.rect(out, colour, (left, top, max(2, w), max(2, h)))

    kind = THING_TYPES[t.type]
    if t.type.startswith("door_"):
        lock = t.prop("lock")
        colour = PASSES[lock] if lock in PASS_COLOURS and lock else INK
        dx, dy = round(math.cos(t.angle)), round(math.sin(t.angle))
        px, py = t.x + dx * 0.4, t.y + dy * 0.4  # it stands at one end of its doorway
        if t.type == "door_sliding" or t.type == "door_lift":
            px, py = t.x + dx * 0.45, t.y + dy * 0.45
        a = (round((px - dy * 0.5) * scale), round((py - dx * 0.5) * scale))
        b = (round((px + dy * 0.5) * scale), round((py + dx * 0.5) * scale))
        pygame.draw.line(out, colour, a, b, max(2, scale // 6))
    elif t.type in ENEMY_TYPES:
        size = 0.6 if ENEMY_TYPES[t.type].boss else 0.32
        at = (round(t.x * scale), round(t.y * scale))
        pygame.draw.circle(out, ENEMY, at, round(size * scale))
        nose = (at[0] + math.cos(t.angle) * scale * 0.8, at[1] + math.sin(t.angle) * scale * 0.8)
        pygame.draw.line(out, ENEMY, at, nose, 2)
    elif t.type in DISPENSERS:
        box(*extents(t.type, t.angle), HEALTH if DISPENSERS[t.type].meter != "charge" else PICKUP)
    elif t.type in pickups:
        colour = PASSES.get(t.type.removeprefix("pass_"), PICKUP)
        box(-NO_SIZE, NO_SIZE, -NO_SIZE, NO_SIZE, colour)
    elif kind.blocking:
        box(*extents(t.type, t.angle), FURNITURE)
    elif t.type == "ceiling_light":
        at = (round(t.x * scale), round(t.y * scale))
        pygame.draw.circle(out, (250, 236, 150), at, max(2, scale // 6), 1)


def draw_runs(seed: int, storey: str, count: int) -> pygame.Surface:
    """`count` runs' floors side by side, from run `seed` on."""
    scale = SCALE if count == 1 else SCALE // 2
    font = pygame.font.Font(None, 22)
    tiles = []
    for n in range(seed, seed + count):
        floor = generate(n, storey)
        picture = draw_floor(floor.game_map, scale, floor.plan.rooms)
        title = font.render(f"run {n}, floor {storey}: {floor.plan.shape}", True, INK)
        tiles.append((title, picture))
    top = font.get_height() + 4
    width = max(max(t.get_width(), p.get_width()) for t, p in tiles) + MARGIN
    height = max(p.get_height() for _, p in tiles) + top + MARGIN
    columns = min(ACROSS, count)
    sheet = pygame.Surface((width * columns + MARGIN, height * math.ceil(count / columns) + MARGIN))
    sheet.fill(PAPER)
    for i, (title, picture) in enumerate(tiles):
        x, y = MARGIN + i % columns * width, MARGIN + i // columns * height
        sheet.blit(title, (x, y))
        sheet.blit(picture, (x, y + top))
    return sheet


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m ok_doomer.client.floorplan")
    parser.add_argument("map", nargs="?", type=Path, help="a map file (default: a generated floor)")
    parser.add_argument("--seed", type=int, default=0, help="the run")
    parser.add_argument("--storey", default="1")
    parser.add_argument("--count", type=int, default=1, help="this many runs, from --seed on")
    parser.add_argument("--out", type=Path, default=Path("out/floor.png"))
    parser.add_argument("--text", type=Path, help="write the generated floor's map file here too")
    args = parser.parse_args(argv)
    pygame.font.init()
    if args.map:
        print(save_png(draw_floor(load_map(args.map)), args.out))
        return
    print(save_png(draw_runs(args.seed, args.storey, args.count), args.out))
    if args.text:
        args.text.parent.mkdir(parents=True, exist_ok=True)
        args.text.write_text(format_map(generate(args.seed, args.storey).game_map), "utf-8")
        print(args.text)


if __name__ == "__main__":
    main()
