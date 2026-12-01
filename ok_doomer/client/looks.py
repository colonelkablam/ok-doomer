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
