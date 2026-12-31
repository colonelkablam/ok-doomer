"""Runs: one go at the campaign (docs/DESIGN.md, "Runs").

A run starts as the lift leaves the start floor, and ends with the team out
of lives, or at the top of what's built. The team shares its lives
(`World.lives`: three, and one for each player past the first, counted as
the lift leaves): each death takes one, and with none left the run's lost,
whoever's still standing; a temp's contract found on a floor (a pickup)
gives one for each player. On the start floor, before the
run, neither counts. Over, everyone stops where they are (`World.over_until`,
as between deathmatch rounds) and the server then starts the next run
(server/game.py): the start floor again, everyone new to it
(`spawn.start_run`).
"""

from ok_doomer.shared.building import START_FLOOR, next_floor
from ok_doomer.shared.events import LifeGained
from ok_doomer.shared.modes import GAME_MODES
from ok_doomer.shared.world import World


def in_run(world: World) -> bool:
    """Do lives count here: the campaign, past the start floor?"""
    return GAME_MODES[world.mode].runs and world.map.storey != START_FLOOR


def lives_for(world: World) -> int:
    """What the team in `world` sets off with."""
    combat = world.config.combat
    return combat.lives + combat.lives_per_player * max(0, len(world.players) - 1)


def run_over(world: World) -> bool:
    """Has the run ended (and the next not started)? Nobody's hurt now."""
    return GAME_MODES[world.mode].runs and world.over_until >= 0


def lose_life(world: World) -> None:
    """Someone's died: a life goes, and with the last, the run."""
    if in_run(world) and world.over_until < 0:
        world.lives = max(0, world.lives - 1)
        if world.lives == 0:
            _end(world)


def gain_lives(world: World, player_id: int) -> None:
    """`player_id` found a temp's contract: a life for each player there is."""
    gained = len(world.players)
    world.lives += gained
    world.events.append(LifeGained(world.tick, player_id, world.lives, gained))


def check_run(world: World) -> None:
    """The top floor done, with nothing above it: the run's over, won (the
    server, each tick)."""
    if (
        GAME_MODES[world.mode].runs
        and world.complete
        and world.over_until < 0
        and next_floor(world.map.storey) is None
    ):
        _end(world)


def _end(world: World) -> None:
    pause = round(world.config.combat.intermission_seconds * world.config.tick_rate)
    world.over_until = world.tick + max(1, pause)
