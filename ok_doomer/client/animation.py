"""Which pose to draw another player in: standing, a step of the walk,
crouching, in the air. And an enemy (`enemy_pose`): its gait, its swing.

The walk advances by distance, not time: STRIDE_CELLS travelled is one
full cycle (WALK's poses in turn), so the feet keep pace with the ground
at any speed, a crouch-walk steps slowly, and someone walking into a wall
stops mid-stride. Walking backwards runs the cycle backwards. The game
moves at ~7x a real walk (3.5 cells/s, ~9.5 m/s), so a stride matched to
real legs would spin them: STRIDE_CELLS is set by eye (a cycle a cell:
~14 poses a second at walking pace, near Doom's rhythm).

Positions come from the client's interpolated view of the player (every
frame), so nothing new crosses the network.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from ok_doomer.client.sprites import (
    ENEMY_ART,
    PLAYER_CROUCH,
    PLAYER_JUMP,
    PLAYER_SPRITE,
    PLAYER_WALK,
)
from ok_doomer.shared.brains import crash_ticks
from ok_doomer.shared.enemies import Enemy, wind_up_ticks
from ok_doomer.shared.events import EnemyStunned, Event
from ok_doomer.shared.world import World

ENEMY_PAIN_SECONDS = 0.3  # an enemy just hit is drawn in pain this long
WAKING_SECONDS = 0.5  # the last of a freeze: its green flickers
FLICKER_SECONDS = 0.1  # on, then off
SPARK_SECONDS = 0.12  # each frame of the sparks over one that can't be frozen yet
HIT_FLASH_SECONDS = 0.1  # and flashes red this long (`flashing`)
STRIKE_SECONDS = 0.25  # its swing's strike pose shows this long, then it stands
FALL_FRAME_SECONDS = 0.12  # each frame of falling dead (sprites' `fall`), then lying
SHUFFLE_CELLS = 0.5  # an enemy's gait cycle: short steps (a Drone's shuffle)
STRIDE_CELLS = 1.0  # travel for one whole walk cycle (two steps)
STILL_FRAMES = 4  # frames without moving before standing (one quiet frame isn't a stop)
_MOVING = 1e-4  # cells in a frame: less is standing still


@dataclass(slots=True)
class Stride:
    """One player's walk, frame to frame."""

    phase: float = 0.0  # through the cycle, 0..1
    last: tuple[float, float] | None = None
    still: int = STILL_FRAMES
    walking: bool = False

    def pose(self, x: float, y: float, facing: float, crouching: bool, airborne: bool) -> str:
        """The sprite for this frame, the player now at (x, y)."""
        moved = 0.0 if self.last is None else math.dist(self.last, (x, y))
        if moved > _MOVING:
            assert self.last is not None
            dx, dy = x - self.last[0], y - self.last[1]
            ahead = dx * math.cos(facing) + dy * math.sin(facing)
            backwards = ahead < -0.3 * moved  # mostly backwards (strafing walks on)
            self.phase = (self.phase + (-moved if backwards else moved) / STRIDE_CELLS) % 1.0
            self.still = 0
        else:
            self.still += 1
        self.last = (x, y)
        if airborne:
            return PLAYER_JUMP
        if crouching:
            return PLAYER_CROUCH
        if self.still >= STILL_FRAMES:
            return PLAYER_SPRITE
        return PLAYER_WALK[int(self.phase * len(PLAYER_WALK)) % len(PLAYER_WALK)]


@dataclass(slots=True)
class Gait:
    """One enemy's steps, frame to frame: by the distance it's moved (as
    `Stride`), each frame from where the client draws it."""

    phase: float = 0.0
    last: tuple[float, float] | None = None
    still: int = STILL_FRAMES

    def step(self, x: float, y: float) -> float | None:
        """Through its cycle (0..1) now it's at (x, y); None standing still."""
        moved = 0.0 if self.last is None else math.dist(self.last, (x, y))
        self.last = (x, y)
        if moved > _MOVING:
            self.phase = (self.phase + moved / SHUFFLE_CELLS) % 1.0
            self.still = 0
        else:
            self.still += 1
        return None if self.still >= STILL_FRAMES else self.phase


def enemy_pose(enemy: Enemy, tick: int, tick_rate: int, gait: float | None = None) -> str:
    """The sprite for an enemy at world tick `tick`: lying dead, swinging
    (its wind-up, then the strike a moment: `Enemy.swing_at` and its
    attack's timings; in its recovery it stands), in pain just after a
    hit, a frame of its gait while it moves (`gait`: through its cycle,
    from `Gait.step`), or standing. The swing before pain: a hit that
    doesn't stun it doesn't stop it, and the warning mustn't hide."""
    art = ENEMY_ART[enemy.type]
    if enemy.dead:
        return falling(art.fall, tick - enemy.dead_at, tick_rate) or art.dead
    attack = enemy.swing
    if enemy.swing_at >= 0 and attack is not None:
        t = tick - enemy.swing_at
        strike = wind_up_ticks(enemy, attack, tick_rate)
        wind_up, blow = art.poses(attack.kind)
        held = STRIKE_SECONDS  # a charge's blow is its rush: held as long as that
        if attack.kind == "charge" and attack.speed > 0:
            held = max(held, attack.reach / attack.speed)
        if 0 <= t < strike:
            return wind_up
        if strike <= t < strike + round(held * tick_rate):
            return blow
    if enemy.goal in ("dazed", "crashed") and art.dazed:
        return art.dazed
    if crashed(enemy):  # frozen as it was hit
        return art.pain
    if enemy.hurt_at >= 0 and tick - enemy.hurt_at < ENEMY_PAIN_SECONDS * tick_rate:
        return art.pain
    if gait is not None:
        return art.move[int(gait * len(art.move)) % len(art.move)]
    return art.stand


def falling(frames: tuple[str, ...], ticks_dead: int, tick_rate: int) -> str | None:
    """The frame of falling `ticks_dead` ticks after dying (FALL_FRAME_SECONDS
    each); None once it's down (lying)."""
    i = int(ticks_dead / (FALL_FRAME_SECONDS * tick_rate))
    return frames[i] if 0 <= i < len(frames) else None


def crashed(enemy: Enemy) -> bool:
    """Frozen by a data burst (shared/brains.py, `crash`): drawn screen green."""
    return not enemy.dead and enemy.goal == "crashed"


@dataclass(slots=True)
class _Crash:
    began: int  # world ticks: frozen from, coming round, able to be frozen again
    over: int
    ready: int


class Crashes:
    """Each enemy's last freeze, and when it can be frozen again: worked out
    here, from its goal and the burst that did it (`EnemyStunned`), by the
    server's own numbers (shared/brains.py, `crash_ticks`), so nothing's
    sent for it. Joined mid-freeze, you see it green but not how long."""

    def __init__(self) -> None:
        self._last: dict[int, _Crash] = {}
        self._frozen: set[int] = set()

    def take(self, world: World, events: Iterable[Event]) -> None:
        """Each update from the server: the world as it is now, its events."""
        bursts = {e.enemy_id: e.seconds for e in events if isinstance(e, EnemyStunned)}
        frozen = {e.id for e in world.enemies if crashed(e)}
        for enemy in world.enemies:
            if enemy.id in frozen - self._frozen and enemy.id in bursts:
                ticks = crash_ticks(enemy.kind, bursts[enemy.id], world.config.tick_rate)
                over = world.tick + ticks[0]
                self._last[enemy.id] = _Crash(world.tick, over, over + ticks[1])
            elif enemy.dead:
                self._last.pop(enemy.id, None)
        self._frozen = frozen

    def green(self, enemy: Enemy, tick: int, tick_rate: int) -> bool:
        """Drawn green: frozen, flickering in the last of it (WAKING_SECONDS)."""
        if not crashed(enemy):
            return False
        last = self._last.get(enemy.id)
        left = last.over - tick if last is not None else tick_rate
        if left > WAKING_SECONDS * tick_rate:
            return True
        return int(max(0, left) / (FLICKER_SECONDS * tick_rate)) % 2 == 1

    def immune(self, enemy: Enemy, tick: int) -> bool:
        """Come round, but not to be frozen again yet: green eyes, and
        sparks over its head."""
        last = self._last.get(enemy.id)
        return last is not None and not (enemy.dead or crashed(enemy)) and tick < last.ready

    def recharge(self, enemy: Enemy, tick: int) -> float | None:
        """How far, 0 to 1, from its freeze to when it can be frozen again;
        None: it can be now (a boss's strip: hud.draw_boss_bar)."""
        last = self._last.get(enemy.id)
        if last is None or tick >= last.ready:
            return None
        return max(0.0, (tick - last.began) / (last.ready - last.began))


def flashing(enemy: Enemy, tick: int, tick_rate: int) -> bool:
    """Just hit: drawn flushed red a moment (render.py, HIT_FLASH), so you
    see the hit land even when it doesn't stun it into its pain pose."""
    return not enemy.dead and 0 <= tick - enemy.hurt_at < HIT_FLASH_SECONDS * tick_rate
