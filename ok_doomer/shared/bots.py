"""Bots that fight: a player driven by a brain instead of a keyboard.

The server runs them (server/game.py): each tick a bot's brain reads the
world and gives the input a player would, so the simulation treats them as
anyone else. Deathmatch only (milestone 4's enemies are another thing).

The brain (`Fighter`), as a beatable office worker might play:

- empty-handed (or out of staples and no mop): to the nearest weapon it
  hasn't got, or a box of staples; low on staples with a box near
  (RELOAD_AT, FETCH_RANGE), it breaks off a fight to fetch it;
- armed and someone in sight (not behind a wall: the DDA, as the renderer
  sees walls): turn towards them, close in (into the mop's reach; with
  the staple gun, to a few cells, sidestepping now and then), and use it
  once it's lined up;
- otherwise: wander, to somewhere a way off it can get to.

Not in a straight line (another room, round a counter), it goes the way
shared/routes.py finds, cell by cell, through doorways.

To be harder to hit it hops now and then (JUMP_RATE: in a gunfight, running
in with the mop, a little when wandering) and, in a gunfight, ducks for a
moment (DUCK_RATE, DUCK_SECONDS).

It opens a shut door in front of it (use), as you would.

It walks at SPEED (slower than you), turns at TURN_RATE (no snapping onto
you), aims a little off (AIM_ERROR, changed now and then, and each shot by
up to SHOT_SCATTER more), and fires only after it's had you in sight for
REACTION. Stuck (a desk, a pillar, furniture: not in the routes), it tries a
jump, then a new heading for a while. Deterministic for a given seed.
"""

import math
import random
from dataclasses import dataclass

from ok_doomer.shared.collision import crosses
from ok_doomer.shared.doors import DOUBLE, HINGED, USE_REACH
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.raycast import cast_ray
from ok_doomer.shared.routes import Routes
from ok_doomer.shared.sim import door_panels, eye_height
from ok_doomer.shared.weapons import AMMO_PICKUPS, WEAPONS, held
from ok_doomer.shared.world import World

# Office workers of the 1980s and early '90s: who bots are called.
OFFICE_NAMES = (
    "Gary", "Sharon", "Trevor", "Tracey", "Nigel", "Debbie", "Clive", "Lorraine",
    "Kevin", "Julie", "Darren", "Mandy", "Derek", "Brenda", "Barry", "Beverley",
    "Keith", "Karen", "Colin", "Wendy", "Graham", "Jackie", "Malcolm", "Dawn",
    "Terry", "Gail", "Roy", "Shirley", "Neville", "Hazel", "Dennis", "Carol",
)  # fmt: skip

TURN_RATE = 4.0  # radians a second a bot can turn
REACTION = 0.35  # seconds it must have you in sight before it fires
AIM_ERROR = 0.08  # radians: how far off it aims at most (changed now and then)
SHOT_SCATTER = 0.035  # radians: each shot off by up to this more (so a burst spreads)
SPEED = 0.8  # of a player's walking speed (its input's strength)
SIGHT = 14.0  # cells it can see
STUCK_TICKS = 12  # ticks of barely moving: stuck
STUCK_DISTANCE = 0.01  # cells a tick that counts as barely moving
DETOUR_TICKS = 40  # stuck: this long on a new heading
GUN_RANGE = (2.5, 6.0)  # cells: with the staple gun, closer than this, back off; further, close in
# Now and then, to be harder to hit (chances a second): a hop in a gunfight
# or running in with the mop, ducking for a moment in a gunfight, and a hop
# now and then wandering, for something to do.
# Low on staples (fewer than RELOAD_AT) with a box within FETCH_RANGE: it
# breaks off a fight to fetch it rather than shooting itself dry.
RELOAD_AT = 6
FETCH_RANGE = 8.0  # cells
ROAM_AWAY = 6  # cells: wandering, somewhere at least this far
ROAM_SECONDS = 12.0  # then somewhere else, there or not
JUMP_RATE = {"gun": 0.35, "mop": 0.3, "wander": 0.08}
DUCK_RATE = 0.25
DUCK_SECONDS = (0.4, 1.2)


def bot_names(count: int, taken: set[str], rng: random.Random) -> list[str]:
    """`count` names from OFFICE_NAMES, none already `taken` (casefolded)."""
    free = [n for n in OFFICE_NAMES if n.casefold() not in taken]
    rng.shuffle(free)
    return free[:count]


@dataclass(slots=True)
class Fighter:
    rng: random.Random
    aim: float = 0.0  # where it's looking (its own turning, at TURN_RATE)
    started: bool = False
    seen_for: int = 0  # ticks it's had its target in sight
    target: int = 0  # who
    error: float = 0.0  # its aim's current miss
    stuck: int = 0
    detour: int = 0  # ticks left on a detour heading
    detour_heading: float = 0.0
    last: tuple[float, float] | None = None
    strafe: float = 0.0
    walking: bool = False  # last tick's input asked to move (standing still to fight isn't stuck)
    ducking: int = 0  # ticks left crouched
    routes: Routes | None = None  # the ways round the map (shared/routes.py)
    roam: tuple[float, float] | None = None  # wandering: where to
    roam_ticks: int = 0  # how long left on the way there

    def think(self, world: World, me: PlayerState) -> PlayerInput:
        if not self.started:
            self.aim, self.started = me.angle, True
        if me.dead:
            self.seen_for, self.last, self.ducking = 0, None, 0
            return PlayerInput(angle=self.aim)
        dt = world.config.dt
        moved = self.last is not None and math.dist(self.last, (me.x, me.y)) >= STUCK_DISTANCE
        blocked = self.walking and self.last is not None and not moved
        self.stuck = self.stuck + 1 if blocked else 0
        self.last = (me.x, me.y)
        if self.rng.random() < 0.02:
            self.error = self.rng.uniform(-AIM_ERROR, AIM_ERROR)
            self.strafe = self.rng.choice((-1.0, 0.0, 1.0))

        weapon = _best_weapon(me)
        switch = WEAPONS[weapon].slot if weapon and weapon != me.weapon else 0
        enemy = None if weapon is None else _nearest_in_sight(world, me)
        if enemy is not None and _needs_staples(world, me):
            enemy = None  # off to the box (`_nearest_wanted_pickup` wants it)
        jump = False
        if self.stuck >= STUCK_TICKS:  # a desk in the way? try a jump; then a new way
            jump = self.stuck == STUCK_TICKS
            if self.stuck > STUCK_TICKS + 6:
                self.detour, self.stuck = DETOUR_TICKS, 0
                self.detour_heading = self.rng.uniform(0.0, math.tau)
        forward, strafe, fire, pitch = 1.0, 0.0, False, 0.0
        hop = ""  # which JUMP_RATE applies (none: no hopping)
        if self.detour > 0:
            self.detour -= 1
            want = self.detour_heading
            self.seen_for = 0
        elif enemy is not None:
            if enemy.id != self.target:
                self.target, self.seen_for = enemy.id, 0
            self.seen_for += 1
            distance = math.hypot(enemy.x - me.x, enemy.y - me.y)
            want = math.atan2(enemy.y - me.y, enemy.x - me.x) + self.error
            body = enemy.z + 0.35
            pitch = math.atan2(body - (me.z + eye_height(me, world.config.movement)), distance)
            melee = WEAPONS[weapon].kind == "melee" if weapon else False
            if melee:
                hop = "mop" if distance > 1.5 else ""
                forward = 1.0 if distance > 0.6 else 0.0
                in_range = distance - 0.25 <= WEAPONS[weapon].reach if weapon else False
                lined_up = abs(_off(self.aim, want)) < 0.6
            else:
                near, far = GUN_RANGE
                hop = "gun"
                if not self.ducking and self.rng.random() < DUCK_RATE * dt:
                    self.ducking = round(self.rng.uniform(*DUCK_SECONDS) / dt)
                forward = 1.0 if distance > far else -1.0 if distance < near else 0.0
                strafe = self.strafe
                in_range = distance <= SIGHT
                lined_up = abs(_off(self.aim, want)) < math.atan2(0.25, distance) + 0.04
            fire = in_range and lined_up and self.seen_for * dt >= REACTION
        else:
            self.seen_for = 0
            goal = _nearest_wanted_pickup(world, me)
            if goal is None:  # wander: somewhere a way off, then somewhere else
                goal = self._roam(world, me)
                hop = "wander"
            tx, ty = self._routes(world).toward(me.x, me.y, *goal)  # round, through doors
            want = math.atan2(ty - me.y, tx - me.x)
        if not hop:
            self.ducking = 0  # (out of a gunfight: up)
        crouch = self.ducking > 0
        if crouch:
            self.ducking -= 1
        elif hop and self.rng.random() < JUMP_RATE[hop] * dt:
            jump = True
        turn = max(-TURN_RATE * dt, min(TURN_RATE * dt, _off(self.aim, want)))
        self.aim = (self.aim + turn) % math.tau
        self.walking = forward != 0.0 or strafe != 0.0
        length = math.hypot(forward, strafe)
        if length > 0.0:  # slower than a player (diagonals no faster)
            forward, strafe = (v * SPEED / max(1.0, length) for v in (forward, strafe))
        angle = self.aim
        if fire:
            angle += self.rng.uniform(-SHOT_SCATTER, SHOT_SCATTER)
        return PlayerInput(
            forward=forward,
            strafe=strafe,
            angle=angle,
            pitch=max(-0.4, min(0.4, pitch)),
            jump=jump,
            crouch=crouch,
            use=_shut_door_ahead(world, me, self.aim),
            fire=fire,
            weapon=switch,
        )

    def _routes(self, world: World) -> Routes:
        if self.routes is None or self.routes.map is not world.map:
            self.routes = Routes(world.map)
        return self.routes

    def _roam(self, world: World, me: PlayerState) -> tuple[float, float]:
        """Where it's wandering to: a cell it can get to, ROAM_AWAY cells or
        more off; a new one once there, or after ROAM_SECONDS."""
        here = (math.floor(me.x), math.floor(me.y))
        if self.roam is not None and self.roam_ticks > 0:
            self.roam_ticks -= 1
            if math.dist(self.roam, (me.x, me.y)) > 1.0:
                return self.roam
        cells = self._routes(world).distances(here)
        far = sorted(c for c, d in cells.items() if d >= ROAM_AWAY) or sorted(cells)
        cell = self.rng.choice(far)
        self.roam = (cell[0] + 0.5, cell[1] + 0.5)
        self.roam_ticks = round(ROAM_SECONDS / world.config.dt)
        return self.roam


def _off(have: float, want: float) -> float:
    """The turn from `have` to `want`, the short way (-pi..pi)."""
    return (want - have + math.pi) % math.tau - math.pi


def _best_weapon(me: PlayerState) -> str | None:
    """The staple gun while it has staples, else the mop, else nothing."""
    names = held(me.weapons)
    for name in sorted(names, key=lambda n: -WEAPONS[n].slot):
        w = WEAPONS[name]
        if not w.ammo or me.ammo.get(w.ammo, 0) >= w.per_use:
            return name
    return None


def _nearest_in_sight(world: World, me: PlayerState) -> PlayerState | None:
    best, best_d = None, SIGHT
    for p in sorted(world.players.values(), key=lambda p: p.id):
        if p.id == me.id or p.dead:
            continue
        d = math.hypot(p.x - me.x, p.y - me.y)
        if d < best_d and _clear(world, me.x, me.y, p.x, p.y, d):
            best, best_d = p, d
    return best


def _clear(world: World, x: float, y: float, tx: float, ty: float, distance: float) -> bool:
    """No full wall between (as the renderer sees walls), no shut door."""
    if (world.doors or world.cubicle_doors) and crosses(door_panels(world), x, y, tx, ty):
        return False
    for hit in cast_ray(world.map, x, y, math.atan2(ty - y, tx - x), max_distance=distance):
        if hit.distance >= distance:
            break
        if hit.full:
            return False
    return True


def _shut_door_ahead(world: World, me: PlayerState, aim: float) -> bool:
    """A shut door (one you open: hinged, double) just ahead, the way it's
    looking? Then use it (sim opens the one in reach in front)."""
    for door in world.doors:
        if door.kind not in (HINGED, DOUBLE) or door.open > 0.0 or door.opening:
            continue
        dx, dy = door.x - me.x, door.y - me.y
        distance = math.hypot(dx, dy)
        if distance < USE_REACH and abs(_off(aim, math.atan2(dy, dx))) < math.radians(50):
            return True
    return False


def _needs_staples(world: World, me: PlayerState) -> bool:
    """Holding the staple gun, low, and a box near enough to fetch?"""
    if "staple_gun" not in held(me.weapons) or me.ammo.get("staples", 0) >= RELOAD_AT:
        return False
    return any(
        not p.taken and p.type in AMMO_PICKUPS and math.hypot(p.x - me.x, p.y - me.y) <= FETCH_RANGE
        for p in world.pickups
    )


def _nearest_wanted_pickup(world: World, me: PlayerState) -> tuple[float, float] | None:
    """A weapon it hasn't got, or (holding the staple gun, low) staples."""
    have = held(me.weapons)
    low = "staple_gun" in have and me.ammo.get("staples", 0) < 10
    best, best_d = None, math.inf
    for p in world.pickups:
        if p.taken:
            continue
        wanted = (p.weapon is not None and p.weapon not in have) or (low and p.type in AMMO_PICKUPS)
        d = math.hypot(p.x - me.x, p.y - me.y)
        if wanted and d < best_d:
            best, best_d = (p.x, p.y), d
    return best
