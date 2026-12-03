"""The window, and the 8-bit frame that's scaled into it. Apart from the
game (app.py) and the renderer so the loading screen can open the window
and write on it before either is imported: this needs only pygame."""

import logging
import math

import pygame

from ok_doomer.client.config import RenderConfig
from ok_doomer.client.palette import PALETTE
from ok_doomer.client.watchdog import Watchdog

log = logging.getLogger(__name__)


def make_frame_surface(config: RenderConfig) -> pygame.Surface:
    """An 8-bit surface carrying the game palette, for Renderer.render to fill."""
    surface = pygame.Surface((config.width, config.height), depth=8)
    surface.set_palette([tuple(int(c) for c in rgb) for rgb in PALETTE])
    return surface


class Display:
    """The window, shared by the start screen and the game: open, full
    screen or not (F11, Alt+Enter), and the 320x200 frame scaled into it."""

    def __init__(self, config: RenderConfig) -> None:
        self.config = config
        self.windowed_size = (
            config.width * config.window_scale,
            config.height * config.window_scale,
        )
        self.fullscreen = config.fullscreen
        self.window = _open_window(self.windowed_size, config.vsync, self.fullscreen)
        pygame.display.set_caption("OK Doomer")
        self.watchdog = Watchdog()  # a freeze is logged: hang.log in the data folder

    def toggle_fullscreen(self) -> None:
        """Full screen, or back to a window: the window's mode switched in
        place. Rebuilding it (set_mode again, vsync and all) froze on
        Windows; that's kept only for where switching in place isn't to be
        had."""
        self.fullscreen = not self.fullscreen
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error as e:
            log.info("switching in place failed (%s): making the window again", e)
            self.window = _open_window(self.windowed_size, self.config.vsync, self.fullscreen)
        self.window = pygame.display.get_surface() or self.window

    def close(self) -> None:
        self.watchdog.close()

    def show(self, frame: pygame.Surface) -> pygame.Surface:
        """The frame scaled into its place in the window (which may have been
        resized), black round it; that place, to draw more on before flip."""
        rc = self.config
        self.watchdog.pet()  # frames are coming: not frozen
        self.window = pygame.display.get_surface() or self.window
        rect = view_rect(self.window.get_size(), (rc.width, rc.height), rc.integer_scaling)
        if rect.size != self.window.get_size():
            self.window.fill((0, 0, 0))  # the borders
        view = self.window.subsurface(rect)
        pygame.transform.scale(frame.convert(self.window), rect.size, view)
        return view

    def to_frame(self, pos: tuple[int, int]) -> tuple[float, float]:
        """A point in the window (the mouse) in frame pixels."""
        rc = self.config
        rect = view_rect(self.window.get_size(), (rc.width, rc.height), rc.integer_scaling)
        return (pos[0] - rect.x) * rc.width / rect.w, (pos[1] - rect.y) * rc.height / rect.h


def view_rect(window: tuple[int, int], frame: tuple[int, int], integer: bool = True) -> pygame.Rect:
    """Where the scaled-up picture goes in a window: as large as fits keeping
    its shape, centred. `integer`: by a whole-number factor (at least 1), so
    every game pixel is the same size; else exactly as large as fits."""
    (ww, wh), (fw, fh) = window, frame
    scale = min(ww / fw, wh / fh)
    if integer:
        scale = max(1, math.floor(scale + 1e-9))
    w, h = min(ww, round(fw * scale)), min(wh, round(fh * scale))
    return pygame.Rect((ww - w) // 2, (wh - h) // 2, w, h)


def _open_window(size: tuple[int, int], vsync: bool, fullscreen: bool = False) -> pygame.Surface:
    """A resizable window of `size`, or the whole screen at its own resolution."""
    flags, mode = (pygame.FULLSCREEN, (0, 0)) if fullscreen else (pygame.RESIZABLE, size)
    if vsync:
        try:
            return pygame.display.set_mode(mode, flags, vsync=1)
        except pygame.error as e:
            log.warning("vsync unavailable (%s); continuing without it", e)
    return pygame.display.set_mode(mode, flags)
