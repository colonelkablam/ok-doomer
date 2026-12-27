"""Using the boss's PC: tap E at its screen and you lean in to it, at its
DOS prompt (client/dos.py); Esc or EXIT and you're back.

The client's alone: the server sees a player standing still, and the game
goes on round you, so being hurt (or dying, or being shoved away) has you
straight out of it. A tap, E let go within TAP seconds: held, it's the IT
Guy's download from the same PC (shared/dispensers.py).

`DeskPC` keeps which PC you're at and how far in you've leaned; the game
loop gives it the use button (`use`) and time (`update`), and draws from
`lean` (the camera) and `draw` (the screen, once you're right in).
"""

import math
from dataclasses import replace

import numpy as np

from ok_doomer.client.dos import Dos
from ok_doomer.client.palette import CREAM, GREEN, GREY, U8Array, colour_index
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.client.render import Camera
from ok_doomer.client.text import Font, draw_bare
from ok_doomer.shared.dispensers import USE_CONE, USE_REACH
from ok_doomer.shared.furniture import resting_height
from ok_doomer.shared.mapfile import GameMap, Thing
from ok_doomer.shared.player import PlayerState

TAP = 0.3  # seconds
LEAN_SECONDS = 0.35  # in, or out
# The eye, leaned in: this far out from the PC's middle, this far over what
# it stands on (walls): the screen (client/boxes/computers.py) fills the view.
EYE_OUT, EYE_UP = 0.3, 0.205

# The glass in the frame (the rest is the monitor's bezel), and its text.
GLASS = (10, 8, 10, 14)  # pixels of bezel: left, top, right, bottom
MARGIN = 4  # pixels of dark glass round the text
CELL_H = 8
BEZEL = colour_index(CREAM, 11)
BEZEL_EDGE = colour_index(CREAM, 7)
DARK = colour_index(GREEN, 0)
PHOSPHOR = colour_index(GREEN, 15)
LABEL = colour_index(GREY, 3)
BLINK = 0.5  # seconds: the cursor, on and off

# What DOS needs that the game's font hasn't (kept out of FONT_5X7: names
# and chat are typed in what that has).
DOS_FONT: Font = {
    **FONT_5X7,
    "\\": (".....", "#....", ".#...", "..#..", "...#.", "....#", "....."),
    "%": ("##...", "##..#", "...#.", "..#..", ".#...", "#..##", "...##"),
    "$": ("..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."),
    "@": (".###.", "#...#", "#.###", "#.#.#", "#.###", "#....", ".####"),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    ";": (".....", ".##..", ".##..", ".....", ".##..", "..#..", ".#..."),
    '"': (".#.#.", ".#.#.", ".....", ".....", ".....", ".....", "....."),
}


def pc_at(game_map: GameMap, you: PlayerState, power: bool) -> Thing | None:
    """The PC you could use now: in reach, facing it, on its screen's side,
    and lit."""
    for t in game_map.things:
        if t.type != "pc" or not (power or t.prop("circuit") == "emergency"):
            continue
        dx, dy = t.x - you.x, t.y - you.y
        dist = math.hypot(dx, dy)
        if not 1e-9 < dist <= USE_REACH:
            continue
        facing = (dx * math.cos(you.angle) + dy * math.sin(you.angle)) / dist >= USE_CONE
        in_front = -dx * math.cos(t.angle) - dy * math.sin(t.angle) > 0.0
        if facing and in_front:
            return t
    return None


class DeskPC:
    def __init__(self) -> None:
        self.pc: Thing | None = None  # the one you're at, or leaning back from
        self.using = False  # the keys are its
        self.leaned = 0.0  # 0 standing .. 1 at the screen
        self.dos = Dos()
        self._eye = (0.0, 0.0, 0.0)  # where you lean to
        self._pressed: float | None = None  # E went down at a PC: how long ago
        self._was = False  # E held last frame
        self._clock = 0.0
        self._drawn: tuple[list[str], U8Array] | None = None

    def use(self, held: bool, dt: float, here: Thing | None, game_map: GameMap) -> None:
        """E, each frame you're not at a PC (`here`: the one you could use,
        None if none, or you're typing): a tap sits you at it."""
        pressed, self._was = held and not self._was, held
        if here is None:
            self._pressed = None
        elif pressed:
            self._pressed = 0.0
        elif self._pressed is not None:
            self._pressed += dt
            if not held:
                if self._pressed <= TAP:
                    self._sit(here, game_map)
                self._pressed = None

    def _sit(self, pc: Thing, game_map: GameMap) -> None:
        if pc != self.pc:  # another PC: its own DOS, booting
            self.dos = Dos()
        self.pc, self.using, self.dos.left = pc, True, False
        self._eye = (
            pc.x + EYE_OUT * math.cos(pc.angle),
            pc.y + EYE_OUT * math.sin(pc.angle),
            resting_height(game_map, pc) + EYE_UP,
        )

    def leave(self, at_once: bool = False) -> None:
        """Get up; `at_once`: no leaning back (you've been hit)."""
        self.using = False
        self._was = True  # an E being typed isn't a tap till it's let go
        if at_once:
            self.leaned = 0.0

    def update(self, dt: float, you: PlayerState | None, hurt: bool) -> None:
        """`dt` seconds go by: leaning in or back, DOS, and thrown out of it
        if you're `hurt`, dead or no longer beside it."""
        self._clock += dt
        if self.using and self.pc is not None:
            away = you is None or math.hypot(self.pc.x - you.x, self.pc.y - you.y) > USE_REACH
            if hurt or you is None or you.dead or away:
                self.leave(at_once=True)
            elif self.dos.left:
                self.leave()
        step = dt / LEAN_SECONDS
        self.leaned = min(1.0, max(0.0, self.leaned + (step if self.using else -step)))
        if self.at_screen:
            self.dos.tick(dt)

    @property
    def at_screen(self) -> bool:
        return self.using and self.leaned >= 1.0

    def lean(self, camera: Camera) -> Camera:
        """The view, `leaned` of the way from yours to the screen's front."""
        if self.leaned <= 0.0 or self.pc is None:
            return camera
        k = self.leaned * self.leaned * (3.0 - 2.0 * self.leaned)
        x, y, z = self._eye
        turn = math.remainder(self.pc.angle + math.pi - camera.angle, math.tau)
        return replace(
            camera,
            x=camera.x + (x - camera.x) * k,
            y=camera.y + (y - camera.y) * k,
            z=camera.z + (z - camera.z) * k,
            angle=camera.angle + turn * k,
            pitch=camera.pitch * (1.0 - k),
        )

    def draw(self, pixels: U8Array) -> None:
        """The monitor, filling the frame (kept till what's on it changes:
        a screenful of letters is slow to draw)."""
        lines = self.dos.screen(self._clock % (2 * BLINK) < BLINK)
        if self._drawn is None or self._drawn[0] != lines or self._drawn[1].shape != pixels.shape:
            self._drawn = lines, np.empty_like(pixels)
            self._paint(self._drawn[1], lines)
        pixels[:] = self._drawn[1]

    def _paint(self, pixels: U8Array, lines: list[str]) -> None:
        w, h = pixels.shape
        left, top, right, bottom = GLASS
        pixels[:] = BEZEL
        pixels[left - 2 : w - right + 2, top - 2 : h - bottom + 2] = BEZEL_EDGE
        pixels[left : w - right, top : h - bottom] = DARK
        for row, line in enumerate(lines):
            y = top + MARGIN + row * CELL_H + CELL_H - 1
            draw_bare(pixels, line, DOS_FONT, left + MARGIN, y, PHOSPHOR, centre=False)
        draw_bare(pixels, "ESC: GET UP", FONT_5X7, w // 2, h - 3, LABEL)
