"""Each player drawn as they look: sprites baked for each look met, on a thread.

A player's look is a few bytes in their state (shared/looks.py). The first
time a look is met its sprites (every pose, every view: ~0.7 s) are baked on
a background thread (or loaded from the bake cache: a look met before is
there at once) and added to the sprites the renderer draws from; until then
that player's drawn in the default look. One thread, one look at a time, so
a room filling up doesn't bake them all at once.
"""

import logging
import queue
import threading

import numpy as np

from ok_doomer.client import people
from ok_doomer.client.models import bake
from ok_doomer.client.palette import U8Array
from ok_doomer.client.pixelart import BoolArray
from ok_doomer.client.sprites import SPRITES, bake_look, look_name
from ok_doomer.shared.looks import DEFAULT, parse

log = logging.getLogger(__name__)


class LookSprites:
    def __init__(self) -> None:
        self.ready: set[str] = {DEFAULT.code}  # looks whose sprites are in SPRITES
        self._asked: set[str] = {DEFAULT.code}
        self._todo: queue.Queue[str] = queue.Queue()
        self._thread = threading.Thread(target=self._bake, name="looks", daemon=True)
        self._thread.start()

    def name(self, pose: str, code: str) -> str:
        """The sprite to draw a pose in a look: its own once baked (asked
        for, the first time), the default look's until then."""
        code = parse(code).code
        if code in self.ready:
            return look_name(pose, code)
        if code not in self._asked:
            self._asked.add(code)
            self._todo.put(code)
        return pose

    def _bake(self) -> None:
        while True:
            code = self._todo.get()
            try:
                SPRITES.update(bake_look(parse(code)))  # names unique to the look: no clash
                self.ready.add(code)
            except Exception:  # a look that won't bake stays the default; the game goes on
                log.exception("couldn't bake the look %s", code)


_SHARED: list[LookSprites] = []


def look_sprites() -> LookSprites:
    """The one baker every game shares (its thread, and what it's baked)."""
    if not _SHARED:
        _SHARED.append(LookSprites())
    return _SHARED[0]


class FigurePreview:
    """Your figure turning (the menu's look page): the standing pose in the
    look chosen, baked on a thread as you change it (~80 ms), the last one
    turning meanwhile, so the page never stutters."""

    TURN_SECONDS = 6.0  # once round
    SCALE = 2  # texels to frame pixels

    def __init__(self) -> None:
        self.code = ""  # the look shown
        self.views: tuple[U8Array, BoolArray] | None = None
        self._wanted = ""
        self._lock = threading.Lock()
        self._busy = False

    def want(self, code: str) -> None:
        """Show this look (baked now, on a thread, if it isn't already)."""
        with self._lock:
            self._wanted = code
            if self._busy or code == self.code:
                return
            self._busy = True
        threading.Thread(target=self._bake, name="figure", daemon=True).start()

    def _bake(self) -> None:
        while True:
            with self._lock:
                code = self._wanted
            baked = bake(people.office_worker(people.STAND, parse(code)))
            with self._lock:
                self.views, self.code = (baked.index, baked.opaque), code
                if self._wanted == code:
                    self._busy = False
                    return

    def draw(self, pixels: U8Array, now: float, middle: tuple[int, int]) -> None:
        """Into the frame, its middle at `middle`, turning by the clock."""
        if self.views is None:
            return
        index, opaque = self.views
        view = int(now / self.TURN_SECONDS * len(index)) % len(index)
        k = self.SCALE
        picture = np.repeat(np.repeat(index[view], k, axis=0), k, axis=1)
        shown = np.repeat(np.repeat(opaque[view], k, axis=0), k, axis=1)
        size = picture.shape[0]
        left, top = middle[0] - size // 2, middle[1] - size // 2
        w, h = pixels.shape
        c0, r0 = max(0, -left), max(0, -top)
        c1, r1 = min(size, w - left), min(size, h - top)
        if c0 >= c1 or r0 >= r1:
            return
        region = pixels[left + c0 : left + c1, top + r0 : top + r1]
        show = shown[c0:c1, r0:r1]
        region[show] = picture[c0:c1, r0:r1][show]
