"""What the game sounds like: which sound plays when, and where from.

Fed each frame what the client already has (`update`): where you are,
everyone's positions, the enemies, the tick's events, whether the power's
on. Nothing goes over the network for it: the events were sent anyway,
and the rest is worked out here, so each client hears its own (two
players needn't hear the same moan at the same moment). It plays through
a `Speaker` (client/audio.py's `Audio`; a recording one in the tests).

- **Footsteps**: everyone's, yours included, by distance walked, a step
  each `bob.STEP_CELLS` (as the view's bob dips: the step lands at the
  bottom of the dip), on the ground only; softer crouching; each a little
  louder or quieter than the last (STEP_WOBBLE), one of four footfalls
  chosen at random. By the floor's surface (`step_<surface>`): carpet
  tiles everywhere for now. Coming down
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
- **Dispensers**, on `Dispensed`, from the machine (the one of its type
  nearest the player): `<type>_dispense` when it gives (the water
  cooler's glugging bubbles, the vending machine's motor and the snack
  dropping), `<type>_refuse` when it won't (empty, or you're full; a
  machine with no power is dead and silent). A type with no such sound:
  nothing but E's click.
- **Idle things** (IDLE): a sound now and then, each on its own timer:
  the water coolers' bottles blub; the servers bleep (power on only,
  heard within 8 cells).
- **Ambience** (AMBIENCE): things that sound all the time they're on, as
  one loop each type: the servers' hum (rising over 3 s when the power
  comes on: fans spinning up) and the vending machines' chiller. Silent
  with the power off.
"""

import math
import random
from dataclasses import dataclass, field
from typing import Protocol

from ok_doomer.client.audio import stereo
from ok_doomer.client.bob import STEP_CELLS
from ok_doomer.shared.dispensers import DISPENSERS
from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.events import (
    Dispensed,
    EnemyAlerted,
    EnemyAttacked,
    EnemyDied,
    Event,
    Fired,
)
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.player import PlayerState

CROUCHED = 0.4  # a crouching step's loudness
STEP_WOBBLE = 0.15  # each step's loudness, up or down by up to this, at random
LAND_SPEED = 1.8  # walls a second down, at least, to land (a stair down is ~1.5)
JUMPED = 0.5  # cells moved in a frame: a jump in place (a respawn), not a stride
MOAN_GAP = (5.0, 12.0)  # seconds between an enemy's moans
FIRST_MOAN = (0.5, 6.0)  # seconds before one first heard moans (not all at once)
AFTER_CALL = (3.0, 6.0)  # seconds after calling out before it moans
REFUSED = frozenset({"empty", "full"})  # a dispenser saying no (not: no power, dead)


@dataclass(frozen=True, slots=True)
class Ambience:
    """Things of a type that sound all the time they're on: one loop,
    its volume from every one in reach (their powers added: the same sound
    from several places doesn't add up the way different ones do)."""

    thing: str  # its thing type
    sound: str  # a looping sound (client/sounds.py)
    hearing: float  # cells
    loudness: float  # beside one: background, under the rest
    spin_up: float  # seconds to rise when the power comes on
    needs_power: bool = True


@dataclass(frozen=True, slots=True)
class Idle:
    """Things of a type that make a sound now and then, each on its own timer."""

    thing: str
    sound: str
    gap: tuple[float, float]  # seconds between, at random
    loudness: float = 1.0
    needs_power: bool = False
    hearing: float | None = None  # cells; None: as far as anything's heard


AMBIENCE = (
    Ambience("server", "server_hum", 9.0, 0.5, 3.0),  # fans: slow to spin up
    Ambience("vending_machine", "vending_hum", 5.0, 0.35, 0.5),  # its chiller
)
IDLE = (
    Idle("water_cooler", "water_cooler_blub", (12.0, 40.0), 0.6),
    Idle("server", "server_bleep", (3.0, 12.0), 0.5, needs_power=True, hearing=8.0),
)
CARPET = "carpet"


class Speaker(Protocol):
    def place(self, x: float, y: float, facing: float) -> None: ...

    def at(
        self, name: str, x: float, y: float, loudness: float = 1.0, hearing: float | None = None
    ) -> None: ...

    def here(self, name: str, loudness: float = 1.0) -> None: ...

    def loop(self, name: str, left: float, right: float) -> None: ...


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
    levels: dict[str, float] = field(default_factory=dict)  # each loop's spin-up, 0..1
    idle: dict[tuple[str, int], float] = field(default_factory=dict)  # (type, n): next sound
    _rng: random.Random = field(init=False)
    _things: dict[str, list[tuple[float, float]]] = field(init=False)  # where, by type

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self.arrive(self.game_map)

    def arrive(self, game_map: GameMap) -> None:
        """A new floor: where its noisy things are; nobody's mid-step."""
        self.game_map = game_map
        noisy = {a.thing for a in AMBIENCE} | {i.thing for i in IDLE} | DISPENSERS.keys()
        self._things = {k: [(t.x, t.y) for t in game_map.things_of_type(k)] for k in noisy}
        self.feet.clear()
        self.moans.clear()
        self.levels.clear()
        self.idle.clear()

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
        self._idle(now, power)
        self._ambience(ear, power, real_dt)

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
            loudness *= self._rng.uniform(1.0 - STEP_WOBBLE, 1.0 + STEP_WOBBLE)
            name = f"{heard}_{self.surface(x, y)}"
            if p.id == me:
                self.speaker.here(name, loudness)
            else:
                self.speaker.at(name, x, y, loudness)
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
            elif isinstance(ev, Dispensed) and ev.player_id in who:
                p = who[ev.player_id]
                x, y = self._nearest(ev.dispenser, p.x, p.y)
                if ev.amount > 0:
                    self.speaker.at(f"{ev.dispenser}_dispense", x, y)
                elif ev.reason in REFUSED:
                    self.speaker.at(f"{ev.dispenser}_refuse", x, y)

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

    def surface(self, x: float, y: float) -> str:
        """What the floor at (x, y) is, for footsteps (`step_<surface>`):
        carpet tiles everywhere, for now. Hard floors and metal will come
        from the floor's area (client/areas.py) and their own sounds."""
        return CARPET

    def _nearest(self, thing: str, x: float, y: float) -> tuple[float, float]:
        """The thing of this type nearest (x, y) (a player using it: it's
        in front of them); (x, y) if there's none."""
        return min(self._things.get(thing, ()), key=lambda t: math.dist(t, (x, y)), default=(x, y))

    def _idle(self, now: float, power: bool) -> None:
        for kind in IDLE:
            if kind.needs_power and not power:
                continue
            for n, (x, y) in enumerate(self._things[kind.thing]):
                due = self.idle.get((kind.thing, n))
                if due is None:  # not all at once: somewhere in their first gap
                    self.idle[kind.thing, n] = now + self._rng.uniform(0.0, kind.gap[1])
                elif now >= due:
                    self.speaker.at(kind.sound, x, y, kind.loudness, kind.hearing)
                    self.idle[kind.thing, n] = now + self._rng.uniform(*kind.gap)

    def _ambience(self, ear: tuple[float, float, float], power: bool, real_dt: float) -> None:
        for kind in AMBIENCE:
            places = self._things[kind.thing]
            if not places:
                continue
            on = power or not kind.needs_power
            level = self.levels.get(kind.sound, 0.0)
            level = min(1.0, level + real_dt / kind.spin_up) if on else 0.0
            self.levels[kind.sound] = level
            left = right = 0.0
            if level > 0.0:
                for x, y in places:
                    lv, rv = stereo(ear, x, y, kind.hearing)
                    left, right = left + lv * lv, right + rv * rv
            gain = kind.loudness * level**2  # slow to start, as a motor is
            self.speaker.loop(
                kind.sound, min(1.0, math.sqrt(left)) * gain, min(1.0, math.sqrt(right)) * gain
            )
