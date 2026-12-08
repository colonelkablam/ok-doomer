"""What enemies decide to do (GAME.md, NPC design: layer 4): scored goals.

A brain is a list of goal names (BRAINS, by `EnemyType.brain`); a goal
(GOALS, registered) is a score and an act. Each tick every goal in an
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
  it stands a moment (PAIN_SECONDS).
- **chase**: someone it saw or that hit it: after them, to where they
  are while it can see them, to where it last saw them when it can't.
  Close enough to swing at (its attack is step 4) it stops and faces them.
- **investigate**: a noise it heard: go and see.
- **search**: it's been to where they were and they've gone: it wanders
  round there (SEARCH_RADIUS) for SEARCH_SECONDS, then gives up on them
  (forgets them), and goes back.

New behaviour is a goal and its score, registered here; a new enemy that
behaves differently, a brain listing other goals.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from ok_doomer.shared.enemies import Enemy, Mind, Sighting
from ok_doomer.shared.steering import ARRIVE, face, routes, walk_to
from ok_doomer.shared.world import World

STICK = 0.1  # the goal it has scores this much more
PAIN_SECONDS = 0.3  # stopped by a hit (when its pain chance comes up)
SEARCH_SECONDS = 5.0
SEARCH_RADIUS = 2.5  # cells round where it lost them
CLOSE = 0.15  # cells between bodies: near enough to swing (step 4)


@dataclass(frozen=True, slots=True)
class Goal:
    name: str
    score: Callable[[World, Enemy, Mind], float]  # 0: not now
    act: Callable[[World, Enemy, Mind], None]


GOALS: dict[str, Goal] = {}
BRAINS: dict[str, tuple[str, ...]] = {
    "grunt": ("idle", "return", "recoil", "chase", "investigate", "search"),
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
        enemy.goal, mind.goal_since = best, world.tick
    GOALS[enemy.goal].act(world, enemy, mind)


def stun(world: World, enemy: Enemy, mind: Mind) -> None:
    """A hit landed: stopped in its tracks, if its pain chance comes up."""
    if world.rng.random() < enemy.kind.pain_chance:
        mind.pain_until = world.tick + round(PAIN_SECONDS * world.config.tick_rate)


def _weight(enemy: Enemy, name: str) -> float:
    return enemy.kind.weights.get(name, 0.5)


def _target(world: World, mind: Mind) -> tuple[int, Sighting] | None:
    after = mind.target(world.tick)
    return None if after is None or after[1].checked else after


def _search_from(world: World, mind: Mind, s: Sighting) -> None:
    """It's where they were; they're not: search round there."""
    s.checked = True
    mind.search_until = world.tick + round(SEARCH_SECONDS * world.config.tick_rate)
    mind.search_at, mind.search_spot = (s.x, s.y), None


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


# -- recoil -------------------------------------------------------------------


def _recoil_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return 1.0 if world.tick < mind.pain_until else 0.0


def _recoil(world: World, enemy: Enemy, mind: Mind) -> None:
    pass  # stands, hit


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
        if walk_to(world, enemy, mind, player.x, player.y, stop=close):
            face(world, enemy, math.atan2(player.y - enemy.y, player.x - enemy.x))
        return
    if walk_to(world, enemy, mind, s.x, s.y):  # where it last saw them
        _search_from(world, mind, s)


def _investigate_score(world: World, enemy: Enemy, mind: Mind) -> float:
    after = _target(world, mind)
    if after is None or after[1].sense != "sound":
        return 0.0
    return 0.3 + 0.4 * _weight(enemy, "curiosity")


def _investigate(world: World, enemy: Enemy, mind: Mind) -> None:
    after = _target(world, mind)
    if after is not None and walk_to(world, enemy, mind, after[1].x, after[1].y):
        _search_from(world, mind, after[1])


# -- search -------------------------------------------------------------------


def _search_score(world: World, enemy: Enemy, mind: Mind) -> float:
    return 0.35 if world.tick < mind.search_until else 0.0


def _search(world: World, enemy: Enemy, mind: Mind) -> None:
    if mind.search_spot is None:
        mind.search_spot = _spot_near(world, *mind.search_at)
    if walk_to(world, enemy, mind, *mind.search_spot):
        mind.search_spot = None  # another, next tick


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


for _goal in (
    Goal("idle", _idle_score, _idle),
    Goal("return", _return_score, _return),
    Goal("recoil", _recoil_score, _recoil),
    Goal("chase", _chase_score, _chase),
    Goal("investigate", _investigate_score, _investigate),
    Goal("search", _search_score, _search),
):
    register_goal(_goal)
