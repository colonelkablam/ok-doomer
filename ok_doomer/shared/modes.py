"""Registry of game modes and what a map needs to support each one.

Modes are derived from a map's things, never declared in the file. The editor
uses `missing_requirements` to show readiness ("needs 2 more DM spawns").
"""

from collections.abc import Callable
from dataclasses import dataclass

from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.things import COOP_START, DM_SPAWN, EXIT

MIN_DM_SPAWNS = 4


@dataclass(frozen=True, slots=True)
class GameMode:
    name: str
    spawn_thing: str
    # Returns human-readable unmet requirements; empty means the map supports the mode.
    requirements: Callable[[GameMap], list[str]]
    # Everyone holds every ID pass from the start, so no door stays locked
    # (deathmatch: spawn points are all over the map, not behind a key hunt).
    all_passes: bool = False
    # Taken pickups come back after a while (deathmatch: ammo; GAME.md).
    pickups_return: bool = False
    # The map's enemies come (shared/enemies.py): co-op's; deathmatch's
    # floors are for players (and bots, who play as players).
    enemies: bool = False
    # Players have classes (shared/roles.py): picking up a class's weapon
    # makes you that class, and the other classes' are then not yours to
    # take (the campaign's; deathmatch is classless).
    classes: bool = False
    # Played in runs, on shared lives (shared/runs.py): the campaign.
    runs: bool = False
    # Single player's own: never hosted, nor in a map's list of modes
    # (`supported_modes`: a map for the campaign is one for this).
    single: bool = False


GAME_MODES: dict[str, GameMode] = {}


def register_game_mode(mode: GameMode) -> GameMode:
    if mode.name in GAME_MODES:
        raise ValueError(f"game mode already registered: {mode.name}")
    GAME_MODES[mode.name] = mode
    return mode


def missing_requirements(game_map: GameMap, mode_name: str) -> list[str]:
    return GAME_MODES[mode_name].requirements(game_map)


def supported_modes(game_map: GameMap) -> list[str]:
    return [
        name
        for name, mode in GAME_MODES.items()
        if not mode.single and not mode.requirements(game_map)
    ]


def _coop_requirements(game_map: GameMap) -> list[str]:
    missing = []
    if not game_map.things_of_type(COOP_START.name):
        missing.append("needs a coop_start")
    if not game_map.things_of_type(EXIT.name) and not game_map.things_of_type("door_lift"):
        missing.append("needs an exit (or a lift)")
    return missing


def _dm_requirements(game_map: GameMap) -> list[str]:
    short = MIN_DM_SPAWNS - len(game_map.things_of_type(DM_SPAWN.name))
    if short <= 0:
        return []
    return [f"needs {short} more DM spawn{'s' if short > 1 else ''}"]


COOP = register_game_mode(
    GameMode("coop", COOP_START.name, _coop_requirements, enemies=True, classes=True, runs=True)
)
# The campaign alone (docs/DESIGN.md, "Runs"): no classes, you're the Newb
# throughout, and every weapon and ammo box you find is yours.
SOLO = register_game_mode(
    GameMode("solo", COOP_START.name, _coop_requirements, enemies=True, runs=True, single=True)
)
DEATHMATCH = register_game_mode(
    GameMode("deathmatch", DM_SPAWN.name, _dm_requirements, all_passes=True, pickups_return=True)
)
