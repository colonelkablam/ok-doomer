"""Fixed views of the game, for measuring the renderer and for pinning what
it draws.

    python -m ok_doomer.client.bench                 # ms a frame, each view
    python -m ok_doomer.client.bench --stages        # and where the time goes
    python -m ok_doomer.client.bench --views lobby --frames 200

Each view is a place on a map, as the game draws it: lit and textured, the
furniture, doors and switches as the map starts them, the power as stated,
a player or two where there's room. `tests/test_golden_frames.py` renders the
same views and checks every pixel against frames kept in `tests/golden/`,
so a change meant only to make the renderer faster can be shown to change
nothing (docs/DESIGN.md, "Rendering speed").

The views cover what costs: the two-storey lobby with its stairs, balcony
and sign; desk pods and their screens; the washrooms' box models; the
arena; looking up, crouched, from the balcony, and in a power cut; a crowd
of Drones down the corridor, two flushed from a hit.
"""

import argparse
import cProfile
import math
import os
import platform
import pstats
import statistics
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache

from ok_doomer.client.headless import use_dummy_video

use_dummy_video()

import numpy as np  # noqa: E402

from ok_doomer.client.config import LightingConfig, RenderConfig  # noqa: E402
from ok_doomer.client.holding import holding  # noqa: E402
from ok_doomer.client.palette import U8Array  # noqa: E402
from ok_doomer.client.render import (  # noqa: E402
    Camera,
    Renderer,
    SpriteInstance,
    sprites_from_things,
)
from ok_doomer.client.session import world_boxes  # noqa: E402
from ok_doomer.client.sprites import (  # noqa: E402
    ENEMY_ART,
    PLAYER_SPRITE,
    PLAYER_WALK,
    armed_name,
)
from ok_doomer.shared.building import MAPS_DIR  # noqa: E402
from ok_doomer.shared.mapfile import GameMap, parse_map  # noqa: E402
from ok_doomer.shared.switches import POWER  # noqa: E402
from ok_doomer.shared.world import new_world  # noqa: E402

EYE = 0.6  # standing eye height above the floor (shared/sim.py's default)
CROUCHED_EYE = 0.35

Person = tuple[str, float, float, float]  # sprite name, x, y, angle (degrees)
# A Drone: its pose (a key of EnemyArt: "stand", "move0".., "wind_up",
# "strike"), x, y, angle (degrees), and whether it's just been hit (flushed).
Drone = tuple[str, float, float, float, bool]


@dataclass(frozen=True, slots=True)
class View:
    name: str
    map: str  # a file in maps/
    x: float
    y: float
    angle: float  # degrees, as in map files
    z: float = EYE  # the eye's height (a floor's height plus the eye's)
    pitch: float = 0.0  # radians, up positive
    power: bool = True
    people: tuple[Person, ...] = ()
    drones: tuple[Drone, ...] = ()


def _armed_with_gun() -> str:
    return holding(armed_name(PLAYER_SPRITE), "staple_gun")


VIEWS: tuple[View, ...] = (
    View("lobby", "office.map", 1.5, 3.5, 0),
    View("lobby-stairs", "office.map", 3.5, 5.5, 315),
    View("lobby-up", "office.map", 1.5, 3.5, 0, pitch=0.35),
    View("lobby-power-cut", "office.map", 1.5, 3.5, 0, power=False),
    View("balcony", "office.map", 3.5, 1.5, 70, z=1.0 + EYE, pitch=-0.3),
    View("open-plan", "office.map", 10.5, 4.5, 0),
    View("open-plan-crouched", "office.map", 10.5, 5.5, 20, z=CROUCHED_EYE),
    View(
        "corridor",
        "office.map",
        10.5,
        11.8,
        0,
        people=((PLAYER_WALK[0], 14.5, 11.4, 180), ("armed-gun", 17.0, 12.2, 200)),
    ),
    View(  # a crowd coming down the corridor (enemies' sprites: milestone 4)
        "corridor-drones",
        "office.map",
        10.5,
        11.8,
        0,
        drones=(
            ("wind_up", 12.2, 11.6, 180, False),
            ("strike", 12.6, 12.4, 200, True),
            ("move0", 13.6, 11.3, 170, False),
            ("move1", 14.4, 12.2, 190, True),
            ("move2", 15.5, 11.7, 180, False),
            ("stand", 16.8, 12.5, 160, False),
            ("move3", 18.0, 11.4, 200, False),
            ("move1", 19.5, 12.1, 180, False),
            ("stand", 21.5, 11.6, 180, False),
            ("move2", 24.0, 12.3, 170, False),
        ),
    ),
    View("executive", "office.map", 1.8, 11.5, 0),
    View("gents", "office.map", 25.5, 8.5, 270),
    View("store", "office.map", 28.2, 2.5, 0, power=False),  # the class exhibits, spotlit
    View("arena", "arena.map", 2.5, 4.5, 0),
    View("arena-far", "arena.map", 21.5, 14.5, 180),
)


@cache
def _map(file: str) -> GameMap:
    return parse_map((MAPS_DIR / file).read_text(encoding="utf-8"))


def _people(view: View) -> list[SpriteInstance]:
    out = []
    for name, x, y, angle in view.people:
        sprite = _armed_with_gun() if name == "armed-gun" else name
        out.append(SpriteInstance(sprite, x, y, 0.0, math.radians(angle)))
    art = ENEMY_ART["drone"]
    for pose, x, y, angle, flash in view.drones:
        name = art.move[int(pose[4:])] if pose.startswith("move") else getattr(art, pose)
        out.append(SpriteInstance(name, x, y, 0.0, math.radians(angle), flash=flash))
    return out


class Scene:
    """Everything a view's frame is drawn from, made once: the map, its
    sprites, the doors and switches as boxes, the camera."""

    def __init__(self, view: View) -> None:
        self.view = view
        self.map = _map(view.map)
        mode = "deathmatch" if view.map == "arena.map" else "coop"
        world = new_world(self.map, mode)
        if view.power:
            world.flags.add(POWER)
        else:
            world.flags.discard(POWER)
        for switch in world.switches:
            switch.on = view.power
        self.sprites = sprites_from_things(self.map) + _people(view)
        self.boxes = world_boxes(world)
        self.camera = Camera(view.x, view.y, math.radians(view.angle), z=view.z, pitch=view.pitch)

    def render(self, renderer: Renderer, now: float = 0.0) -> U8Array:
        """The frame, palette indices [column][row]: a copy, so the next
        render doesn't change it."""
        frame = renderer.render_indices(
            self.map, self.camera, self.sprites, self.boxes, self.view.power, now
        )
        return np.array(frame, copy=True)


def renderer() -> Renderer:
    """The game's renderer, as the game makes it (lit, textured)."""
    return Renderer(RenderConfig().view(), LightingConfig())  # as the game draws it


def frames() -> dict[str, U8Array]:
    """Every view's frame, at time 0 (models that move by the clock at rest)."""
    r = renderer()
    return {v.name: Scene(v).render(r) for v in VIEWS}


# Where a frame's time goes: the renderer's stages, by the function that is
# each. Measured with the profiler on, so slower than without, but in
# proportion; "light lookups" happen inside the others (so the column
# doesn't add up to the total).
STAGES = (
    ("ray casting", "fastcast.py", "cast_columns"),
    ("floor and ceiling", "render.py", "_textured_background"),
    ("walls", "render.py", "_draw_walls"),
    ("changes of space", "render.py", "_draw_span_layer"),
    ("ceiling lights", "render.py", "_draw_ceiling_lights"),
    ("box models", "render.py", "_draw_boxes"),
    ("sprites", "render.py", "_draw_sprites"),
    ("light lookups (inside the rest)", "lighting.py", "at"),
)


def _timings(scene: Scene, r: Renderer, count: int) -> list[float]:
    for i in range(3):  # the first frames compile and fill caches
        scene.render(r, i * 0.016)
    out = []
    for i in range(count):
        started = time.perf_counter()
        scene.render(r, i * 0.016)
        out.append((time.perf_counter() - started) * 1000)
    return out


def _stages(scene: Scene, r: Renderer, count: int) -> dict[str, float]:
    profile = cProfile.Profile()
    profile.enable()
    for i in range(count):
        scene.render(r, i * 0.016)
    profile.disable()
    stats = pstats.Stats(profile).stats  # type: ignore[attr-defined]
    out = {}
    for label, file, function in STAGES:
        seconds = sum(
            cumulative
            for (path, _, name), (_, _, _, cumulative, _) in stats.items()
            if name == function and path.endswith(os.sep + file)
        )
        out[label] = seconds * 1000 / count
    return out


def _percentile(values: Sequence[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ok_doomer.client.bench", description=__doc__)
    parser.add_argument("--frames", type=int, default=60, help="frames timed per view")
    parser.add_argument("--views", nargs="*", help="only these (a name, or part of one)")
    parser.add_argument("--stages", action="store_true", help="where each view's time goes")
    args = parser.parse_args(argv)
    chosen = [v for v in VIEWS if not args.views or any(w in v.name for w in args.views)]
    if not chosen:
        print(f"no such view; the views: {', '.join(v.name for v in VIEWS)}", file=sys.stderr)
        return 1

    print(
        f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs, "
        f"Python {platform.python_version()}, numpy {np.__version__}"
    )
    r = renderer()
    print(f"\n{'view':<20}{'median ms':>10}{'p90 ms':>8}{'fps':>6}")
    medians = []
    scenes = [Scene(v) for v in chosen]
    for scene in scenes:
        times = _timings(scene, r, args.frames)
        median = statistics.median(times)
        medians.append(median)
        print(
            f"{scene.view.name:<20}{median:>10.2f}{_percentile(times, 0.9):>8.2f}"
            f"{1000 / median:>6.0f}"
        )
    worst = max(medians)
    print(f"{'worst':<20}{worst:>10.2f}{'':>8}{1000 / worst:>6.0f}")

    if args.stages:
        print("\nms a frame by stage, with the profiler on (slower, in proportion):")
        labels = [label for label, _, _ in STAGES]
        print(f"{'view':<20}" + "".join(f"{label.split()[0][:9]:>10}" for label in labels))
        for scene in scenes:
            split = _stages(scene, r, max(10, args.frames // 3))
            print(f"{scene.view.name:<20}" + "".join(f"{split[label]:>10.2f}" for label in labels))
        print("(columns: " + "; ".join(labels) + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
