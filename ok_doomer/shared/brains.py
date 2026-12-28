"""What enemies decide to do (GAME.md, NPC design: layer 4): scored goals.

A brain is a list of goal names (BRAINS, by `EnemyType.brain`); a goal
(GOALS, registered) is a score and an act, and what to undo when another
goal takes over (`leave`: a swing cancelled). Each tick every goal in an
enemy's brain scores itself from what it knows (its `Mind`, shared/ai.py)
and its type's personality (`EnemyType.weights`); the best wins, the one it
has getting STICK more so it doesn't dither between two close ones. Its
goal's name is its `Enemy.goal` (sent: the client draws by it later, and
the debug overlay will show it). Then the goal acts: where to walk
(shared/steering.py), what to face.

The grunt's goals:
- **idle**: stand where it started, facing the way it did.
- **return**: walk back there (it's been drawn away and knows of no one).
- **recoil**: a hit stopped it in its tracks (its type's `pain_chance`):
  it stands a moment (PAIN_SECONDS), then can't be stopped again for a
  while (PAIN_IMMUNE_SECONDS from the hit).
- **chase**: someone it saw or that hit it: after them, to where they
  are while it can see them (swerving: shared/steering.py, `veer`), to
  where it last saw them when it can't. Close enough to swing at, it
  stops and faces them.
- **attack**: someone it can see in front of it, within its attack's
  `start_within`: a swing (`EnemyAttack`: wind-up, each its own length,
  strike, recovery),
  seen through unless a hit stuns it (recoil beats it: the swing's
  cancelled). Then, if they're still there, another.
- **investigate**: a noise it heard: go and see.
- **search**: it's been to where they were and they've gone: it goes on
  a few cells (FOLLOW) the way they were going, if it knows, then wanders
  round there (SEARCH_RADIUS); at each spot it stops and looks round
  (LOOK_SECONDS, LOOK_DEGREES one way, then the other). After
  SEARCH_SECONDS it gives up on them (forgets them), and goes back.

The soldier's (the Middle Manager: one that throws) are the grunt's, and:
- **chase** stops at its type's `keep_range` from someone it can see, not
  in reach of a swing;
- **attack** is a throw (`EnemyAttack`, kind "throw"): from anywhere within
  the attack's `start_within` it can see them, the wind-up, the throw
  (shared/projectiles.py, `throw`), then the recovery, stepping aside
  (DODGE_SECONDS, one way or the other) still facing them; not at someone
  nearer than `too_close`, unless it's cornered;
- **back_off**: someone it can see nearer than its type's `too_close`: it
  steps back from them, facing them (BACK_OFF of its pace), until it's
  far enough or a wall's behind it (then it's cornered for CORNERED_SECONDS,
  and throws from where it is).

The boss's (shared/bosses.py): the grunt's idle, return, chase (to its
`keep_range`), investigate and search, no recoil (hits don't stun it), and:
- **move**: one of its three attacks (its `Enemy.attack`), seen through:
  the slam if someone's within its `start_within`; else the charge (at
  someone in sight between its `start_beyond` and `start_within`) or the
  volley, not the same twice running when both will do. After each it
  rests (BOSS_REST, half enraged) before the next.
- **crashed** (all brains): a floppy's data froze it (`crash`): it stands.
- **dazed**: it charged into a wall: it stands, open, the charge's `daze`.

New behaviour is a goal and its score, registered here; a new enemy that
behaves differently, a brain listing other goals.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from ok_doomer.shared.attacks import in_reach
from ok_doomer.shared.combat import blocked, hurt
from ok_doomer.shared.enemies import (
    ENEMY_ATTACKS,
    Enemy,
    EnemyAttack,
    EnemyType,
    Mind,
    Sighting,
    wind_up_ticks,
)
from ok_doomer.shared.events import BossDazed, BossSlammed, EnemyAttacked
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.projectiles import throw
from ok_doomer.shared.sim import body_height
from ok_doomer.shared.steering import ARRIVE, face, move_by, routes, strafe, veer, walk_to
from ok_doomer.shared.weapons import in_hand
from ok_doomer.shared.world import World

STICK = 0.1  # the goal it has scores this much more
PAIN_SECONDS = 0.3  # stopped by a hit (when its pain chance comes up)
# After a stun, hits don't stun it again for this long: under steady fire
# (four players' staples) it still comes on, in fits, not held at bay.
PAIN_IMMUNE_SECONDS = 0.8
SEARCH_SECONDS = 8.0  # 5 until 21 Dec 2026, when it began stopping to look round
LOOK_SECONDS = 1.6  # at each spot it searches: standing, looking one way then the other
LOOK_DEGREES = 75.0  # each way from the way it faced
FOLLOW = 3.0  # cells: its first spot, the way they were going (if it knows)
SEARCH_RADIUS = 2.5  # cells round where it lost them
CLOSE = 0.15  # cells between bodies: chasing, it stops this near (in reach of a swing)
ATTACK = 1.2  # an attack's score: over any chase (1.1 at most, stuck to), under recoil
RECOIL = 2.0  # a stun's: over everything, a swing too (+ STICK), so it's cancelled
BACK_OFF_SCORE = 1.15  # over a chase, under a throw under way (ATTACK)
BACK_OFF = 0.7  # of its pace: backing away, facing you
DODGE_SECONDS = 0.5  # after a throw, stepping aside this long (or until it's recovered)
DODGE_PACE = 0.9  # of its pace
CORNERED_SECONDS = 1.0  # backing off, a wall behind: it gives up backing this long
BOSS_REST = 0.8  # seconds between a boss's moves (half that, enraged)
DAZED = 2.1  # a daze's score: over a move under way
CRASHED = 2.2  # crashed by a data burst: over everything, as recoil is
CRASH_IMMUNE = 1.5  # seconds after coming round, it can't be crashed again
BOSS_CRASH = 0.5  # of a burst's stun, on a boss
BOSS_CRASH_IMMUNE = 6.0
GLANCE = 0.9  # a charge getting less of a tick's way on than this: into a wall


@dataclass(frozen=True, slots=True)
class Goal:
    name: str
    score: Callable[[World, Enemy, Mind], float]  # 0: not now
    act: Callable[[World, Enemy, Mind], None]
    leave: Callable[[World, Enemy, Mind], None] | None = None  # another goal takes over
    # Where it's heading, if anywhere (the debug overlay draws its route there).
    where: Callable[[World, Enemy, Mind], tuple[float, float] | None] | None = None


GOALS: dict[str, Goal] = {}
BRAINS: dict[str, tuple[str, ...]] = {
    "grunt": ("idle", "return", "recoil", "crashed", "chase", "attack", "investigate", "search"),
    "boss": ("idle", "return", "chase", "move", "dazed", "crashed", "investigate", "search"),
    "soldier": (
        "idle",
        "return",
        "recoil",
        "crashed",
        "chase",
        "attack",
        "back_off",
        "investigate",
        "search",
    ),
}


def register_goal(goal: Goal) -> Goal:
    if goal.name in GOALS:
        raise ValueError(f"goal already registered: {goal.name}")
    GOALS[goal.name] = goal
    return goal


def decide(world: World, enemy: Enemy, mind: Mind) -> None:
    """Pick its goal for this tick, then act on it."""
    if 0 <= mind.search_until <= world.tick:  # the search is over: it gives up on them
        mind.search_until, mind.search_spot = -1, None
        for pid in [pid for pid, s in mind.knows.items() if s.checked]:
            del mind.knows[pid]
    best, best_score = enemy.goal, -math.inf
    for name in BRAINS[enemy.kind.brain]:
        score = GOALS[name].score(world, enemy, mind)
        if score <= 0.0:
            continue
        score += STICK if name == enemy.goal else 0.0
        if score > best_score:
            best, best_score = name, score
    if best != enemy.goal:
        leave = GOALS[enemy.goal].leave
        if leave is not None:
            leave(world, enemy, mind)
        enemy.goal, mind.goal_since = best, world.tick
    GOALS[enemy.goal].act(world, enemy, mind)


def stun(world: World, enemy: Enemy, mind: Mind) -> None:
    """A hit landed: stopped in its tracks, if its pain chance comes up
    (and it wasn't stunned within PAIN_IMMUNE_SECONDS)."""
    rate = world.config.tick_rate
    immune = mind.pain_until - round(PAIN_SECONDS * rate) + round(PAIN_IMMUNE_SECONDS * rate)
    if mind.pain_until >= 0 and world.tick < immune:
        return
    if world.rng.random() < enemy.kind.pain_chance:
        mind.pain_until = world.tick + round(PAIN_SECONDS * rate)


def crash_ticks(kind: EnemyType, seconds: float, tick_rate: int) -> tuple[int, int]:
    """A data burst's `seconds` on this type: how many ticks it's frozen (a
    boss, BOSS_CRASH of them), and how many more, come round, it can't be
    frozen again. (The client reads these too, to show them:
    client/animation.py, `Crashes`.)"""
    frozen = seconds * BOSS_CRASH if kind.boss else seconds
    immune = BOSS_CRASH_IMMUNE if kind.boss else CRASH_IMMUNE
    return round(frozen * tick_rate), round(immune * tick_rate)


def crash(world: World, enemy: Enemy, mind: Mind, seconds: float, chain_by: int = 0) -> None:
    """A data burst (WeaponType.stun) froze it (`crash_ticks`), any move but
    a boss's charge broken off (it's braced, as for a shove); not again
    until a while after it comes round, so nobody's held for good."""
    frozen, immune = crash_ticks(enemy.kind, seconds, world.config.tick_rate)
    if mind.crashed_until >= 0 and world.tick < mind.crashed_until + immune:
        return
    swing = enemy.swing
    if enemy.kind.boss and enemy.swing_at >= 0 and swing is not None and swing.kind == "charge":
        return
    mind.crashed_until = world.tick + frozen
    mind.chain_by = chain_by


def _weight(enemy: Enemy, name: str) -> float:
    return enemy.kind.weights.get(name, 0.5)


def _target(world: World, mind: Mind) -> tuple[int, Sighting] | None:
    after = mind.target(world.tick)
    return None if after is None or after[1].checked else after


def _search_from(world: World, enemy: Enemy, mind: Mind, s: Sighting) -> None:
    """It's where they were; they're not: on the way they were going, if
    it knows it, then round there, looking round at each spot."""
    s.checked = True
    mind.search_until = world.tick + round(SEARCH_SECONDS * world.config.tick_rate)
    mind.search_at = (s.x, s.y)
    mind.search_spot = None if s.heading is None else _spot_ahead(world, s.x, s.y, s.heading)
    if mind.search_spot is None:  # no idea which way they went: a look round here first
        _start_look(world, enemy, mind)


def _start_look(world: World, enemy: Enemy, mind: Mind) -> None:
    mind.look_until = world.tick + round(LOOK_SECONDS * world.config.tick_rate)
    mind.look_from = enemy.angle
    mind.look_side = 1.0 if world.rng.random() < 0.5 else -1.0


# -- idle, return --------------------------------------------------------------


def _idle_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return 0.1


def _idle(world: World, enemy: Enemy, mind: Mind) -> None:
    face(world, enemy, mind.home[2])


def _return_score(world: World, enemy: Enemy, mind: Mind) -> float:
    away = math.hypot(enemy.x - mind.home[0], enemy.y - mind.home[1])
    return 0.15 if away > ARRIVE else 0.0


def _return(world: World, enemy: Enemy, mind: Mind) -> None:
    walk_to(world, enemy, mind, mind.home[0], mind.home[1])


def _home(world: World, enemy: Enemy, mind: Mind) -> tuple[float, float] | None:
    return mind.home[0], mind.home[1]


# -- recoil -------------------------------------------------------------------


def _recoil_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return RECOIL if world.tick < mind.pain_until else 0.0


def _recoil(world: World, enemy: Enemy, mind: Mind) -> None:
    pass  # stands, hit


# -- crashed ------------------------------------------------------------------


def _crashed_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return CRASHED if world.tick < mind.crashed_until else 0.0


def _crashed(world: World, enemy: Enemy, mind: Mind) -> None:
    pass  # frozen where it stands


# -- chase, investigate --------------------------------------------------------


def _chase_score(world: World, enemy: Enemy, mind: Mind) -> float:
    after = _target(world, mind)
    if after is None or after[1].sense == "sound":
        return 0.0
    return 0.5 + 0.4 * _weight(enemy, "aggression") + (0.1 if after[1].in_sight else 0.0)


def _chase(world: World, enemy: Enemy, mind: Mind) -> None:
    after = _target(world, mind)
    if after is None:
        return
    pid, s = after
    player = world.players.get(pid)
    if s.in_sight and player is not None:  # it can see them: where they are now
        close = enemy.kind.radius + world.config.movement.radius + CLOSE
        close = max(close, enemy.kind.keep_range)  # (one that throws: at its range)
        gap = math.hypot(player.x - enemy.x, player.y - enemy.y) - close + CLOSE
        swerve = veer(world, enemy, gap)
        if walk_to(world, enemy, mind, player.x, player.y, stop=close, swerve=swerve):
            face(world, enemy, math.atan2(player.y - enemy.y, player.x - enemy.x))
        return
    if walk_to(world, enemy, mind, s.x, s.y):  # where it last saw them
        _search_from(world, enemy, mind, s)


def _chasing(world: World, enemy: Enemy, mind: Mind) -> tuple[float, float] | None:
    """Where the chase heads: them, in sight; where it last saw them, not."""
    after = _target(world, mind)
    if after is None:
        return None
    pid, s = after
    player = world.players.get(pid)
    return (player.x, player.y) if s.in_sight and player is not None else (s.x, s.y)


# -- attack -------------------------------------------------------------------


def _attack_of(enemy: Enemy) -> EnemyAttack | None:
    """Its attack: the one it's swinging, else its first."""
    return enemy.swing


def _in_front(world: World, enemy: Enemy, mind: Mind, attack: EnemyAttack) -> PlayerState | None:
    """Who it's after, if it can see them, near enough to start a swing
    (or a throw), and in front of it (inside the attack's arc)."""
    after = _target(world, mind)
    if after is None or not after[1].in_sight:
        return None
    player = world.players.get(after[0])
    if player is None or player.dead:
        return None
    dx, dy = player.x - enemy.x, player.y - enemy.y
    if math.hypot(dx, dy) - world.config.movement.radius > attack.start_within:
        return None
    off = abs((math.atan2(dy, dx) - enemy.angle + math.pi) % math.tau - math.pi)
    return player if off <= math.radians(attack.arc) else None


def _attack_score(world: World, enemy: Enemy, mind: Mind) -> float:
    if enemy.swing_at >= 0:  # mid-swing: it sees it through
        return ATTACK
    attack = _attack_of(enemy)
    if attack is None:
        return 0.0
    player = _in_front(world, enemy, mind, attack)
    if player is None or (_too_close(enemy, player) and world.tick >= mind.cornered_until):
        return 0.0  # (one that throws backs off first, unless it can't)
    return ATTACK


def _attack(world: World, enemy: Enemy, mind: Mind) -> None:
    attack = _attack_of(enemy)
    if attack is None:
        return
    rate = world.config.tick_rate
    after = _target(world, mind)
    player = world.players.get(after[0]) if after is not None else None
    if enemy.swing_at < 0:  # a swing starts: the wind-up
        if player is None:
            return
        enemy.swing_at = world.tick
        world.events.append(EnemyAttacked(world.tick, enemy.id, enemy.type, attack.name, player.id))
    t = world.tick - enemy.swing_at
    strike = wind_up_ticks(enemy, attack, rate)
    if t < strike:  # winding up: turning after them, slowly
        if player is not None and not player.dead:
            angle = math.atan2(player.y - enemy.y, player.x - enemy.x)
            face(world, enemy, angle, attack.track)
    elif t == strike:
        if attack.kind == "throw":
            _throw(world, enemy, mind, attack, player)
        else:
            _strike(world, enemy, attack)
    elif t >= strike + max(1, round(attack.recovery * rate)):
        enemy.swing_at = -1  # recovered: another, if they're still there
    elif world.tick < mind.dodge_until:  # thrown: stepping aside, facing them
        if player is not None and not player.dead:
            face(world, enemy, math.atan2(player.y - enemy.y, player.x - enemy.x))
        if not strafe(world, enemy, mind, enemy.angle + mind.dodge, DODGE_PACE):
            mind.dodge = -mind.dodge  # (in the way: the other way, next tick)


def _strike(world: World, enemy: Enemy, attack: EnemyAttack) -> None:
    """The swing lands: on every player then in its reach and arc."""
    heights = (enemy.z + attack.sweep[0], enemy.z + attack.sweep[1])
    for victim in in_reach(world, enemy, attack.reach, attack.arc, heights, enemies=False):
        if isinstance(victim, PlayerState):
            weapon, source = in_hand(victim.weapon, victim.levels), (enemy.x, enemy.y)
            freezes = weapon is not None and weapon.counter and not enemy.kind.boss
            if weapon and freezes and blocked(victim, attack.damage, source, thrown=False):
                world.aftermath.append((enemy.id, victim.id, 0, weapon.counter))
            hurt(world, victim, attack.damage, what=enemy.kind.title, source=source)


def _throw(
    world: World, enemy: Enemy, mind: Mind, attack: EnemyAttack, player: PlayerState | None
) -> None:
    """The throw: at their middle (if they're still about), then a step
    aside, one way or the other."""
    if player is None or player.dead:
        return
    middle = player.z + body_height(player, world.config.movement) * 0.5
    count = attack.count + (attack.enraged_count if enemy.enraged else 0)
    dx, dy = player.x - enemy.x, player.y - enemy.y
    at, far = math.atan2(dy, dx), math.hypot(dx, dy)
    for i in range(count):  # a volley fanned across `fan` (one: straight at them)
        off = math.radians(attack.fan) * (i / (count - 1) - 0.5) if count > 1 else 0.0
        tx, ty = enemy.x + math.cos(at + off) * far, enemy.y + math.sin(at + off) * far
        throw(world, enemy, attack, tx, ty, middle)
    if enemy.kind.boss:
        enemy.angle = at  # (each throw turned it to its own)
        return  # a boss stands its ground
    mind.dodge = math.pi / 2 if world.rng.random() < 0.5 else -math.pi / 2
    mind.dodge_until = world.tick + round(DODGE_SECONDS * world.config.tick_rate)


def _stop_swinging(world: World, enemy: Enemy, mind: Mind) -> None:
    enemy.swing_at = -1
    mind.dodge_until = -1


# -- back off -----------------------------------------------------------------


def _too_close(enemy: Enemy, player: PlayerState) -> bool:
    return math.hypot(player.x - enemy.x, player.y - enemy.y) < enemy.kind.too_close


def _near_one(world: World, enemy: Enemy, mind: Mind) -> PlayerState | None:
    """Who it's after, if it can see them and they're too close."""
    after = _target(world, mind)
    if after is None or not after[1].in_sight or enemy.kind.too_close <= 0.0:
        return None
    player = world.players.get(after[0])
    if player is None or player.dead or not _too_close(enemy, player):
        return None
    return player


def _back_off_score(world: World, enemy: Enemy, mind: Mind) -> float:
    if world.tick < mind.cornered_until or _near_one(world, enemy, mind) is None:
        return 0.0
    return BACK_OFF_SCORE


def _back_off(world: World, enemy: Enemy, mind: Mind) -> None:
    player = _near_one(world, enemy, mind)
    if player is None:
        return
    towards = math.atan2(player.y - enemy.y, player.x - enemy.x)
    face(world, enemy, towards)
    if not strafe(world, enemy, mind, towards + math.pi, BACK_OFF):
        mind.cornered_until = world.tick + round(CORNERED_SECONDS * world.config.tick_rate)


def _investigate_score(world: World, enemy: Enemy, mind: Mind) -> float:
    after = _target(world, mind)
    if after is None or after[1].sense != "sound":
        return 0.0
    return 0.3 + 0.4 * _weight(enemy, "curiosity")


def _investigate(world: World, enemy: Enemy, mind: Mind) -> None:
    after = _target(world, mind)
    if after is not None and walk_to(world, enemy, mind, after[1].x, after[1].y):
        _search_from(world, enemy, mind, after[1])


def _noise(world: World, enemy: Enemy, mind: Mind) -> tuple[float, float] | None:
    after = _target(world, mind)
    return None if after is None else (after[1].x, after[1].y)


# -- search -------------------------------------------------------------------


def _search_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return 0.35 if world.tick < mind.search_until else 0.0


def _search(world: World, enemy: Enemy, mind: Mind) -> None:
    if world.tick < mind.look_until:
        _look_round(world, enemy, mind)
        return
    if mind.search_spot is None:
        mind.search_spot = _spot_near(world, *mind.search_at)
    if walk_to(world, enemy, mind, *mind.search_spot):
        mind.search_spot = None  # another, after a look round
        _start_look(world, enemy, mind)


def _look_round(world: World, enemy: Enemy, mind: Mind) -> None:
    """Standing, looking LOOK_DEGREES one way for the first half of its
    look, then as far the other."""
    left = mind.look_until - world.tick
    half = round(LOOK_SECONDS * world.config.tick_rate) / 2
    side = mind.look_side if left > half else -mind.look_side
    face(world, enemy, mind.look_from + side * math.radians(LOOK_DEGREES))


def _searching(world: World, enemy: Enemy, mind: Mind) -> tuple[float, float] | None:
    return mind.search_spot or mind.search_at


def _spot_ahead(world: World, x: float, y: float, heading: float) -> tuple[float, float] | None:
    """The farthest cell's middle up to FOLLOW along `heading` from (x, y)
    it can walk to by about that far (None if not a cell on)."""
    reachable = routes(world).distances((math.floor(x), math.floor(y)))
    for step in range(math.floor(FOLLOW), 0, -1):
        cell = (math.floor(x + math.cos(heading) * step), math.floor(y + math.sin(heading) * step))
        if cell in reachable and reachable[cell] <= step + 2:
            return cell[0] + 0.5, cell[1] + 0.5
    return None


def _spot_near(world: World, x: float, y: float) -> tuple[float, float]:
    """A cell's middle within SEARCH_RADIUS of (x, y) it can walk to (a few
    tries at random; (x, y) itself if none)."""
    reachable = routes(world).distances((math.floor(x), math.floor(y)))
    for _ in range(8):
        a = world.rng.uniform(0.0, math.tau)
        r = world.rng.uniform(1.0, SEARCH_RADIUS)
        cell = (math.floor(x + math.cos(a) * r), math.floor(y + math.sin(a) * r))
        if cell in reachable and reachable[cell] <= SEARCH_RADIUS + 2:
            return cell[0] + 0.5, cell[1] + 0.5
    return x, y


# -- a boss's moves ---------------------------------------------------------


def _moves(world: World, enemy: Enemy, mind: Mind) -> list[EnemyAttack]:
    """The moves it could start now at whoever it's after (in sight)."""
    after = _target(world, mind)
    if after is None or not after[1].in_sight or world.tick < mind.rest_until:
        return []
    player = world.players.get(after[0])
    if player is None or player.dead:
        return []
    gap = math.hypot(player.x - enemy.x, player.y - enemy.y) - world.config.movement.radius
    out = []
    for name in enemy.kind.attacks:
        a = ENEMY_ATTACKS[name]
        if a.start_beyond <= gap <= a.start_within:
            out.append(a)
    slams = [a for a in out if a.kind == "slam"]
    return slams or out  # close in: the slam, first


def _move_score(world: World, enemy: Enemy, mind: Mind) -> float:
    if enemy.swing_at >= 0:
        return ATTACK
    return ATTACK if _moves(world, enemy, mind) else 0.0


def _boss_move(world: World, enemy: Enemy, mind: Mind) -> None:
    rate = world.config.tick_rate
    after = _target(world, mind)
    player = world.players.get(after[0]) if after is not None else None
    if enemy.swing_at < 0:  # a move starts: which
        moves = _moves(world, enemy, mind)
        if not moves or player is None:
            return
        fresh = [a for a in moves if a.name != mind.last_move] or moves
        chosen = fresh[world.rng.randrange(len(fresh))]
        enemy.attack, enemy.swing_at, mind.last_move = chosen.name, world.tick, chosen.name
        mind.rushed_into = False
        world.events.append(EnemyAttacked(world.tick, enemy.id, enemy.type, chosen.name, player.id))
    attack = enemy.swing
    if attack is None:
        return
    t = world.tick - enemy.swing_at
    strike = wind_up_ticks(enemy, attack, rate)
    rush = round(attack.reach / attack.speed * rate) if attack.kind == "charge" else 0
    if t < strike:  # winding up: turning after them
        if player is not None and not player.dead:
            face(world, enemy, math.atan2(player.y - enemy.y, player.x - enemy.x), attack.track)
        return
    if t == strike:
        if attack.kind == "throw":
            _throw(world, enemy, mind, attack, player)
        elif attack.kind == "slam":
            mind.wave, mind.wave_hit = (enemy.x, enemy.y, world.tick), set()
            world.events.append(
                BossSlammed(world.tick, enemy.id, enemy.type, attack.name, enemy.x, enemy.y)
            )
        else:
            mind.rush = enemy.angle
    charging = attack.kind == "charge" and strike <= t < strike + rush and not mind.rushed_into
    if charging and _rush(world, enemy, mind, attack):
        return  # (into a wall: dazed, the move's over)
    if t >= strike + rush + max(1, round(attack.recovery * rate)):
        _end_move(world, enemy, mind)


def _rush(world: World, enemy: Enemy, mind: Mind, attack: EnemyAttack) -> bool:
    """A tick of a charge, straight on: the first player it runs into is
    hit (and it stops); True if it ran into a wall (dazed)."""
    step = attack.speed * world.config.dt
    reach = enemy.kind.radius + world.config.movement.radius + 0.05
    cx, cy = math.cos(mind.rush), math.sin(mind.rush)
    for p in world.players.values():
        if p.dead:
            continue
        dx, dy = p.x - enemy.x, p.y - enemy.y
        ahead = dx * cx + dy * cy
        if -0.1 <= ahead <= reach + step and abs(dx * cy - dy * cx) <= reach:
            hurt(world, p, attack.damage, what=enemy.kind.title, source=(enemy.x, enemy.y))
            mind.rushed_into = True
            return False
    x0, y0 = enemy.x, enemy.y
    move_by(world, enemy, cx * step, cy * step)
    if (enemy.x - x0) * cx + (enemy.y - y0) * cy < GLANCE * step:  # a wall, head on or glancing
        mind.daze_until = world.tick + round(attack.daze * world.config.tick_rate)
        world.events.append(BossDazed(world.tick, enemy.id, enemy.type))
        _end_move(world, enemy, mind)
        return True
    return False


def _end_move(world: World, enemy: Enemy, mind: Mind) -> None:
    rest = BOSS_REST * (0.5 if enemy.enraged else 1.0)
    enemy.swing_at, enemy.attack = -1, ""
    mind.rest_until = world.tick + round(rest * world.config.tick_rate)


def _leave_move(world: World, enemy: Enemy, mind: Mind) -> None:
    if enemy.swing_at >= 0:
        _end_move(world, enemy, mind)


def _dazed_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return DAZED if world.tick < mind.daze_until else 0.0


def _dazed(world: World, enemy: Enemy, mind: Mind) -> None:
    pass  # stands, seeing stars


for _goal in (
    Goal("move", _move_score, _boss_move, _leave_move),
    Goal("dazed", _dazed_score, _dazed),
    Goal("idle", _idle_score, _idle),
    Goal("return", _return_score, _return, where=_home),
    Goal("recoil", _recoil_score, _recoil),
    Goal("crashed", _crashed_score, _crashed),
    Goal("chase", _chase_score, _chase, where=_chasing),
    Goal("attack", _attack_score, _attack, _stop_swinging),
    Goal("back_off", _back_off_score, _back_off),
    Goal("investigate", _investigate_score, _investigate, where=_noise),
    Goal("search", _search_score, _search, where=_searching),
):
    register_goal(_goal)
