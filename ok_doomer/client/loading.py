"""The loading screen: the window first, then everything slow, with a line
saying what's being done.

Most of starting up is making pictures and machine code that are kept for
next time (bakecache.py; numba's cache): seconds the first time a version
runs, a moment after. Before this, all of it happened before any window
(the bakes as modules were imported) or inside the first frame (numba
compiling the ray caster), so a first launch showed nothing, then froze.
Here the window opens at once (this module imports only what draws
letters), and each slow thing is a step: the screen says which, a bar
fills, and the hang watchdog is rested while a step runs (slow isn't
stuck). Nothing is done here that wouldn't be done anyway: each step only
makes it happen now.
"""

import logging
import time
from collections.abc import Callable, Sequence

import pygame

from ok_doomer.client import bakecache
from ok_doomer.client.config import ClientConfig
from ok_doomer.client.display import Display, make_frame_surface
from ok_doomer.client.palette import BLUE, GREEN, U8Array, colour_index
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.client.text import draw_bare

log = logging.getLogger(__name__)

BACKGROUND = colour_index(BLUE, 1)  # the start screen's navy
BRIGHT = colour_index(GREEN, 15)
DIM = colour_index(GREEN, 9)
TITLE = "OK DOOMER"
FIRST_RUN = "THE FIRST RUN TAKES A LITTLE LONGER"
SLOW_SECONDS = 2.0  # taking this long: say why, whatever the cache says
BAR = (200, 5)  # the bar's width and height, frame pixels

Step = tuple[str, Callable[[ClientConfig], None]]


def _staff(config: ClientConfig) -> None:
    """The people's sprites (models.py, people.py): baked as their module
    is imported, or read from the cache."""
    import ok_doomer.client.sprites  # noqa: F401


def _furniture(config: ClientConfig) -> None:
    """The box models and their textures (boxes/), painted on import."""
    from ok_doomer.client.boxes import box_textures

    box_textures()


def _renderer(config: ClientConfig) -> None:
    """A frame of the ground floor, thrown away: numba compiles the ray
    caster and the floor casting the first time each is called (or loads
    what it compiled before). The lobby from the start: its balcony and
    two-storey ceiling use every compiled part."""
    from ok_doomer.client.render import Camera, Renderer, sprites_from_things
    from ok_doomer.shared.building import floor_map_text
    from ok_doomer.shared.mapfile import parse_map

    game_map = parse_map(floor_map_text("G"))
    start = game_map.things_of_type("coop_start")[0]
    camera = Camera(start.x, start.y, start.angle, z=0.6)
    Renderer(config.render.view()).render_indices(game_map, camera, sprites_from_things(game_map))


def _weapons(config: ClientConfig) -> None:
    """The weapons as you hold them (viewmodel.py), every frame of each, in
    the look you've chosen (settings)."""
    from ok_doomer.client.settings import load_look
    from ok_doomer.client.viewmodel import HeldWeapon

    HeldWeapon(config.render.view(), load_look())


def _sounds(config: ClientConfig) -> None:
    """Every sound, made in code (sounds.py) at the mixer's rate, kept for
    the game (audio.py). No mixer (no sound device): nothing to make."""
    if not config.audio.enabled:
        return
    from ok_doomer.client.sounds import bank

    init = pygame.mixer.get_init()
    if init is not None:
        bank(init[0])


STEPS: tuple[Step, ...] = (
    ("DRAWING THE STAFF", _staff),
    ("BUILDING THE FURNITURE", _furniture),
    ("WARMING UP THE RENDERER", _renderer),
    ("POLISHING THE WEAPONS", _weapons),
    ("TUNING THE SOUNDS", _sounds),
)


def draw_screen(pixels: U8Array, label: str, done: float, first_run: bool) -> None:
    """The loading screen into the frame: the title, what's being done, a
    bar `done` (0-1) full, and on a slow start why."""
    w, h = pixels.shape
    pixels[:] = BACKGROUND
    draw_bare(pixels, TITLE, FONT_5X7, w / 2, 32, BRIGHT, scale=3)
    draw_bare(pixels, label, FONT_5X7, w / 2, h // 2 - 4, BRIGHT)
    bar_w, bar_h = BAR
    left, top = (w - bar_w) // 2, h // 2 + 6
    pixels[left : left + bar_w, top : top + bar_h] = DIM
    filled = round(bar_w * max(0.0, min(1.0, done)))
    pixels[left : left + filled, top : top + bar_h] = BRIGHT
    if first_run:
        draw_bare(pixels, FIRST_RUN, FONT_5X7, w / 2, h // 2 + 30, DIM)


def first_run() -> bool:
    """Will this start be a slow one? Nothing baked by this version is in
    the cache yet (numba's own cache can't be asked: the same first run)."""
    return not bakecache.kept("sprites")


def load(
    display: Display,
    config: ClientConfig,
    steps: Sequence[Step] = STEPS,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Do each step, the screen saying which; False if the window was closed
    meanwhile (nothing more should be shown)."""
    frame = make_frame_surface(config.render)
    started = clock()
    slow = first_run()
    for i, (label, step) in enumerate(steps):
        slow = slow or clock() - started > SLOW_SECONDS
        pixels = pygame.surfarray.pixels2d(frame)
        draw_screen(pixels, label, i / len(steps), slow)
        del pixels  # unlock the surface
        display.show(frame)
        pygame.display.flip()
        display.watchdog.rest()  # a step may take seconds: that's not a hang
        step(config)
        if any(event.type == pygame.QUIT for event in pygame.event.get()):
            return False
    log.info("loaded in %.1f s", clock() - started)
    return True


def boot(config: ClientConfig) -> Display | None:
    """Open the window and load the game into it: the display, ready for
    the start screen; None if the window was closed while loading."""
    pygame.init()
    display = Display(config.render)
    try:
        ready = load(display, config)
    except BaseException:
        display.close()
        pygame.quit()
        raise
    if not ready:
        display.close()
        pygame.quit()
        return None
    return display
