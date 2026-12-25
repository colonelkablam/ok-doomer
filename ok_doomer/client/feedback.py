"""Telling you that a hit landed: yours on someone, or someone's on you.

Both come from the `Hurt` events the server sends everyone; nothing new on
the wire.

- **A hit marker**: your swing or staple hurt someone (or an enemy), so for HIT_SECONDS
  four short diagonal ticks show round the crosshair, an X, as shooters
  have long done.
- **A flinch**: you were hurt. The view washes red (as Doom's did) and
  fades over PAIN_SECONDS, and the camera jerks up and to one side and
  settles over JOLT_SECONDS, both by how hard the hit was (FULL_HIT: a
  mop's is more than a staple's). The jolt moves only the view: your aim,
  and what's sent to the server, are your own.
- **Recoil**: you fired (the user, 20 Dec 2026: a small kick after a
  shot). The view jumps up by the weapon's RECOIL within RECOIL_RISE and
  settles over RECOIL_SECONDS: the view only, like the jolt, and back
  well before the next shot (the staple gun's one a second).
"""

import math
import random

import numpy as np
import pygame

from ok_doomer.client.hud import NAME_COLOUR
from ok_doomer.client.palette import U8Array
from ok_doomer.shared.events import EnemyHurt, Event, Hurt

HIT_SECONDS = 0.2
PAIN_SECONDS = 0.4
JOLT_SECONDS = 0.2
FULL_HIT = 30  # damage that flinches you fully (more doesn't flinch you more)
PAIN_RED = (200, 20, 10)
PAIN_ALPHA = 140  # at a full hit, at its start
JOLT = (0.06, 0.035)  # radians at a full hit: up, to one side
HIT_GAP, HIT_ARM = 4, 3  # pixels: the marker's ticks, from the middle, and long
# Berserk (shared/specials.py): the view's edges glow in the class's
# colour, pulsing: TURBO a screen's green, OVERTIME a hazard orange.
BOOST_COLOUR = {"it_guy": (40, 230, 70), "caretaker": (255, 140, 0)}
BOOST_EDGE = 0.12  # of the view's height: how far in the glow comes
BOOST_ALPHA = (70, 130)  # its least and most, as it pulses
BOOST_PULSE = 1.5  # pulses a second

# Radians up, by weapon (0.03: ~1.7 degrees; none: no kick). The nail
# gun's is a judder: ten a second, each cutting the last one short.
RECOIL = {"staple_gun": 0.03, "nail_gun": 0.007, "disk_drive": 0.055}
RECOIL_RISE = 0.03  # seconds to the top of the kick
RECOIL_SECONDS = 0.3  # then back down


class Feedback:
    def __init__(self, seed: int = 0) -> None:
        self.hit_at = -math.inf  # when you last hurt someone
        self.hurt_at = -math.inf  # when you were last hurt
        self.hurt = 0.0  # how hard (0..1)
        self.side = 1.0  # which way the jolt goes
        self.fired_at = -math.inf  # when you last fired
        self.kick = 0.0  # its recoil (radians)
        self._rng = random.Random(seed)

    def handle(self, events: list[Event], me: int, now: float) -> None:
        for e in events:
            if isinstance(e, EnemyHurt) and e.by == me:
                self.hit_at = now
            if not isinstance(e, Hurt):
                continue
            if e.by == me and e.player_id != me:
                self.hit_at = now
            if e.player_id == me:
                self.hurt_at, self.hurt = now, min(1.0, e.amount / FULL_HIT)
                self.side = self._rng.choice((-1.0, 1.0))

    def fired(self, weapon: str, now: float) -> None:
        """You fired `weapon` (as it's shown: on the click)."""
        self.fired_at, self.kick = now, RECOIL.get(weapon, 0.0)

    def jolt(self, now: float) -> tuple[float, float]:
        """(turn, pitch) to add to the view now: a jerk up and aside,
        settling; and the recoil's kick up."""
        return self._flinch(now)[0], self._flinch(now)[1] + self.recoil(now)

    def _flinch(self, now: float) -> tuple[float, float]:
        t = (now - self.hurt_at) / JOLT_SECONDS
        if not 0.0 <= t < 1.0:
            return 0.0, 0.0
        left = self.hurt * (1.0 - t) ** 2
        return self.side * JOLT[1] * left, JOLT[0] * left

    def recoil(self, now: float) -> float:
        """The kick up the view has now (radians)."""
        t = now - self.fired_at
        if not 0.0 <= t < RECOIL_RISE + RECOIL_SECONDS:
            return 0.0
        if t < RECOIL_RISE:
            return self.kick * t / RECOIL_RISE
        u = (t - RECOIL_RISE) / RECOIL_SECONDS
        return self.kick * (1.0 - u * u * (3.0 - 2.0 * u))  # eased back down

    def draw_marker(self, pixels: U8Array, now: float) -> None:
        """The hit marker round the crosshair (the frame's middle)."""
        if not 0.0 <= now - self.hit_at < HIT_SECONDS:
            return
        w, h = pixels.shape
        cx, cy = w // 2, h // 2
        for d in range(HIT_GAP, HIT_GAP + HIT_ARM):
            for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                pixels[cx + sx * d, cy + sy * d] = NAME_COLOUR

    def draw_pain(self, view: pygame.Surface, now: float) -> None:
        """The red wash over the view (the window's picture), fading."""
        t = (now - self.hurt_at) / PAIN_SECONDS
        if not 0.0 <= t < 1.0:
            return
        alpha = round(PAIN_ALPHA * self.hurt * (1.0 - t))
        if alpha > 0:
            wash = pygame.Surface(view.get_size())
            wash.fill(PAIN_RED)
            wash.set_alpha(alpha)
            view.blit(wash, (0, 0))


_GLOWS: dict[tuple[tuple[int, int], str], pygame.Surface] = {}


def boost_glow(size: tuple[int, int], role: str) -> pygame.Surface:
    """The berserk glow for a view of `size`: the class's colour, opaque at
    the edges and fading to nothing BOOST_EDGE in (kept: made once a size)."""
    key = (size, role)
    if key not in _GLOWS:
        w, h = size
        edge = max(1.0, BOOST_EDGE * h)
        x = np.minimum(np.arange(w), np.arange(w)[::-1])[:, None]
        y = np.minimum(np.arange(h), np.arange(h)[::-1])[None, :]
        fade = np.clip(1.0 - np.minimum(x, y) / edge, 0.0, 1.0) ** 2
        glow = pygame.Surface(size, pygame.SRCALPHA)
        glow.fill(BOOST_COLOUR.get(role, (255, 255, 255)))
        alpha = pygame.surfarray.pixels_alpha(glow)
        alpha[:] = (fade * 255).astype(np.uint8)
        del alpha
        _GLOWS[key] = glow
    return _GLOWS[key]


def draw_boost(view: pygame.Surface, role: str, now: float) -> None:
    """Berserk: the class's glow round the view's edges, pulsing."""
    low, high = BOOST_ALPHA
    pulse = 0.5 + 0.5 * math.sin(now * math.tau * BOOST_PULSE)
    glow = boost_glow(view.get_size(), role)
    glow.set_alpha(round(low + (high - low) * pulse))
    view.blit(glow, (0, 0))
