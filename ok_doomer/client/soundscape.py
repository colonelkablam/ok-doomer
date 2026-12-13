"""What the game sounds like: which sound plays when, and where from.

Fed each frame what the client already has (`update`): where you are,
everyone's positions, the enemies, the tick's events, whether the power's
on. Nothing goes over the network for it: the events were sent anyway,
and the rest is worked out here, so each client hears its own (two
players needn't hear the same moan at the same moment). It plays through
a `Speaker` (client/audio.py's `Audio`; a recording one in the tests).

- **Footsteps**: everyone's, yours included, by distance walked, a step
  each `bob.STEP_CELLS` (as the view's bob dips: the step lands at the
  bottom of the dip), on the ground only; softer crouching. Coming down
  from a jump (or a fall), a heavier landing; stepping down stairs isn't
  one (LAND_SPEED).
- **Weapons**: `fire_<weapon>` from where they stand, on others' `Fired`
  events. Yours are played by the game loop when it shows your shot
  (`fired`): on the click, ahead of the server's word, as the held weapon
  is drawn (client/firing.py).
- **E**: `use`, a generic press, on every press of yours, whatever it's
  used on (or nothing). Yours only: the presses aren't sent as events.
- **Enemies**, by type (`<type>_moan` and so on; a type with no sound is
  silent): each living one moans every MOAN_GAP seconds or so, on its own
  timer; on `EnemyAlerted` it calls out, on `EnemyAttacked` grunts as its
  wind-up begins (a warning to dodge), on `EnemyDied` dies.
- **The servers' hum** (`server` things): silent while the power's off;
  when it comes on the hum rises over SPIN_UP seconds. One loop, its
  volume from every cabinet in reach (their powers added: the same sound
  from several places doesn't add up the way different ones do).
"""

import math
import random
from dataclasses import dataclass, field
from typing import Protocol

from ok_doomer.client.audio import stereo
from ok_doomer.client.bob import STEP_CELLS
from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.events import EnemyAlerted, EnemyAttacked, EnemyDied, Event, Fired
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.player import PlayerState

CROUCHED = 0.4  # a crouching step's loudness
LAND_SPEED = 1.8  # walls a second down, at least, to land (a stair down is ~1.5)
JUMPED = 0.5  # cells moved in a frame: a jump in place (a respawn), not a stride
MOAN_GAP = (5.0, 12.0)  # seconds between an enemy's moans
FIRST_MOAN = (0.5, 6.0)  # seconds before one first heard moans (not all at once)
AFTER_CALL = (3.0, 6.0)  # seconds after calling out before it moans
SPIN_UP = 3.0  # seconds for the servers' hum to rise when the power's on
HUM_HEARING = 9.0  # cells: the hum's reach
HUM_LOUDNESS = 0.5  # beside the cabinets: background, under the rest
HUM_THING = "server"


class Speaker(Protocol):
    def place(self, x: float, y: float, facing: float) -> None: ...

    def at(self, name: str, x: float, y: float, loudness: float = 1.0) -> None: ...

    def here(self, name: str, loudness: float = 1.0) -> None: ...

    def hum(self, left: float, right: float) -> None: ...


@dataclass(slots=True)
class Feet:
    """One walker's steps, frame to frame."""

    walked: float = 0.0  # cells
    last: tuple[float, float] | None = None
    falling: float = 0.0  # walls a second: the fastest down since leaving the ground
    airborne: bool = False

    def update(self, x: float, y: float, on_ground: bool, z_velocity: float) -> str | None:
        """ "step", "land" or nothing, now they're at (x, y)."""
        moved = 0.0 if self.last is None else math.dist(self.last, (x, y))
        self.last = (x, y)
        if not on_ground:
            self.airborne = True
            self.falling = max(self.falling, -z_velocity)
            return None
        if self.airborne:
            self.airborne, fell, self.falling = False, self.falling, 0.0
            if fell >= LAND_SPEED:
                return "land"
        if moved > JUMPED:
            return None
        before = math.floor(self.walked / STEP_CELLS + 0.5)
        self.walked += moved
        return "step" if math.floor(self.walked / STEP_CELLS + 0.5) > before else None


@dataclass(slots=True)
class Soundscape:
    speaker: Speaker
    game_map: GameMap
    seed: int = 0
    feet: dict[int, Feet] = field(default_factory=dict)  # by player id
    moans: dict[int, float] = field(default_factory=dict)  # each enemy's next, by id
    hum_level: float = 0.0  # 0..1: how far the servers have spun up
    _rng: random.Random = field(init=False)
    _cabinets: list[tuple[float, float]] = field(init=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self.arrive(self.game_map)

    def arrive(self, game_map: GameMap) -> None:
        """A new floor: its server cabinets; nobody's mid-step."""
        self.game_map = game_map
        self._cabinets = [(t.x, t.y) for t in game_map.things_of_type(HUM_THING)]
        self.feet.clear()
        self.moans.clear()
        self.hum_level = 0.0

    def update(
        self,
        now: float,
        real_dt: float,
        ear: tuple[float, float, float],
        me: int,
        players: list[PlayerState],
        enemies: list[Enemy],
        events: list[Event],
        power: bool,
    ) -> None:
        """One frame's sounds. `ear`: where you hear from (your eye: x, y,
        facing), and where your own steps are counted from."""
        self.speaker.place(*ear)
        self._steps(ear, me, players)
        self._events(now, events, me, players, enemies)
        self._moan(now, enemies)
        self._hum(ear, power, real_dt)

    def fired(self, weapon: str) -> None:
        """Your weapon went off (as the game loop shows it)."""
        self.speaker.here(f"fire_{weapon}")

    def used(self) -> None:
        """You pressed E."""
        self.speaker.here("use")

    def _steps(self, ear: tuple[float, float, float], me: int, players: list[PlayerState]) -> None:
        here = set()
        for p in players:
            if p.dead:
                self.feet.pop(p.id, None)
                continue
            here.add(p.id)
            x, y = (ear[0], ear[1]) if p.id == me else (p.x, p.y)
            heard = self.feet.setdefault(p.id, Feet()).update(x, y, p.on_ground, p.z_velocity)
            if heard is None:
                continue
            loudness = CROUCHED if p.crouching and heard == "step" else 1.0
            if p.id == me:
                self.speaker.here(heard, loudness)
            else:
                self.speaker.at(heard, x, y, loudness)
        for gone in set(self.feet) - here:
            del self.feet[gone]

    def _events(
        self,
        now: float,
        events: list[Event],
        me: int,
        players: list[PlayerState],
        enemies: list[Enemy],
    ) -> None:
        if not events:
            return
        who = {p.id: p for p in players}
        what = {e.id: e for e in enemies}
        for ev in events:
            if isinstance(ev, Fired) and ev.player_id != me and ev.player_id in who:
                p = who[ev.player_id]
                self.speaker.at(f"fire_{ev.weapon}", p.x, p.y)
            elif isinstance(ev, EnemyAlerted | EnemyAttacked | EnemyDied) and ev.enemy_id in what:
                e = what[ev.enemy_id]
                call = (
                    "alert"
                    if isinstance(ev, EnemyAlerted)
                    else "attack"
                    if isinstance(ev, EnemyAttacked)
                    else "death"
                )
                self.speaker.at(f"{e.type}_{call}", e.x, e.y)
                if call == "alert":  # not a moan on top of it
                    self.moans[e.id] = now + self._rng.uniform(*AFTER_CALL)

    def _moan(self, now: float, enemies: list[Enemy]) -> None:
        alive = set()
        for e in enemies:
            if e.dead:
                continue
            alive.add(e.id)
            due = self.moans.get(e.id)
            if due is None:
                self.moans[e.id] = now + self._rng.uniform(*FIRST_MOAN)
            elif now >= due:
                self.speaker.at(f"{e.type}_moan", e.x, e.y)
                self.moans[e.id] = now + self._rng.uniform(*MOAN_GAP)
        for gone in set(self.moans) - alive:
            del self.moans[gone]

    def _hum(self, ear: tuple[float, float, float], power: bool, real_dt: float) -> None:
        if not self._cabinets:
            return
        self.hum_level = min(1.0, self.hum_level + real_dt / SPIN_UP) if power else 0.0
        left = right = 0.0
        if self.hum_level > 0.0:
            for x, y in self._cabinets:
                lv, rv = stereo(ear, x, y, HUM_HEARING)
                left, right = left + lv * lv, right + rv * rv
        level = HUM_LOUDNESS * self.hum_level**2  # slow to start, as a fan is
        self.speaker.hum(min(1.0, math.sqrt(left)) * level, min(1.0, math.sqrt(right)) * level)
