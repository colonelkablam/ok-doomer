"""Your view bobbing as you walk, and dipping as you land: the camera only.

The eye dips once a step, as a walker's head does. Steps go by distance
walked (STEP_CELLS each), so the bob keeps time with your speed; its size
follows your speed too (smoothed), so it fades in as you set off and out
as you stop, is half as big crouch-walking (half the speed) and stops in
the air. Landing, the eye dips and comes back, more the harder you came
down. The held weapon sways in step (`sway`: client/viewmodel.py).

Cosmetic: only the picture moves. Aim, shots, the automap and everything
sent use the steady eye (session.camera), so a bob never moves a hit, and
nothing here goes over the network. A raycaster can't roll the view, so
the bob is up and down only. `RenderConfig.bob` scales it (0: none: a bob
makes some people queasy).
"""

import math
from dataclasses import dataclass

STEP_CELLS = 1.0  # walked for one dip (3.5 a second at full speed)
DIP = 0.02  # walls: the eye's dip mid-step at full speed (~5 cm)
SETTLE = 0.12  # seconds: how fast the bob's size follows your speed
FULL_SPEED = 3.5  # cells a second (MovementConfig.walk_speed): a full bob
LAND_PER_SPEED = 0.012  # walls of dip a wall a second you land at
LAND_MOST = 0.05  # walls: the deepest landing dip
LAND_SECONDS = 0.07  # to the bottom of the landing dip (back in ~4x this)
SWAY = (4.0, 3.0)  # pixels: the held weapon's sway across and dip, at full size


@dataclass(slots=True)
class Bob:
    """Fed the camera and you each frame (`update`); says how far to move
    the eye (`offset`) and the held weapon (`sway`)."""

    scale: float = 1.0  # RenderConfig.bob
    walked: float = 0.0  # cells, in all
    size: float = 0.0  # 0..1: the bob's size now (your speed, smoothed)
    landed: float = 0.0  # walls: the landing dip's depth (0: none)
    since_landing: float = math.inf  # seconds
    _last: tuple[float, float] | None = None
    _airborne: bool = False
    _falling: float = 0.0  # walls a second: the fastest down while airborne

    def update(
        self, x: float, y: float, on_ground: bool, z_velocity: float, real_dt: float
    ) -> None:
        moved = 0.0 if self._last is None else math.hypot(x - self._last[0], y - self._last[1])
        self._last = (x, y)
        if moved > 0.5:  # a jump in place (a respawn, the next floor): no stride
            moved = 0.0
        self.walked += moved
        speed = moved / real_dt if real_dt > 0 else 0.0
        target = min(1.0, speed / FULL_SPEED) if on_ground else 0.0
        k = 1.0 - math.exp(-real_dt / SETTLE) if real_dt > 0 else 1.0
        self.size += (target - self.size) * k
        if not on_ground:
            self._airborne = True
            self._falling = max(self._falling, -z_velocity)
        elif self._airborne:  # just landed
            self._airborne = False
            self.landed = min(LAND_MOST, LAND_PER_SPEED * self._falling)
            self.since_landing = 0.0
            self._falling = 0.0
        self.since_landing += real_dt

    def offset(self) -> float:
        """Walls to add to the eye's height this frame (down: negative)."""
        step = -DIP * self.size * abs(math.sin(math.pi * self.walked / STEP_CELLS))
        t = self.since_landing / LAND_SECONDS
        # Down to `landed` at t = 1, back after (none long after: inf * 0).
        land = -self.landed * t * math.exp(1.0 - t) if t < 20.0 else 0.0
        return self.scale * (step + land)

    def sway(self) -> tuple[int, int]:
        """Pixels to move the held weapon: across once each two steps,
        down as the eye dips (lowest at either side)."""
        s = math.pi * self.walked / STEP_CELLS
        a = self.scale * self.size
        return round(SWAY[0] * a * math.sin(s)), round(SWAY[1] * a * abs(math.sin(s)))
