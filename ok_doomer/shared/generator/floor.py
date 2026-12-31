"""One generated floor: `generate(41327, "1")` is run 41327's floor 1, the
same every time for the same team (LEVELS.md, "How a floor's laid out").

Each try has random numbers of its own, and is checked as it would be
played (shared/validate.py, shared/run_checks.py); a floor that fails any
check is thrown away. The team changes only what's lying about for them.
"""

from dataclasses import dataclass

from ok_doomer.shared.generator.build import draw
from ok_doomer.shared.generator.furnish import furnish
from ok_doomer.shared.generator.plan import Misfit, Plan, make_plan
from ok_doomer.shared.generator.schedule import SCHEDULE, Team
from ok_doomer.shared.generator.stock import populate, supply
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.modes import COOP, SOLO
from ok_doomer.shared.run_checks import check_run_floor
from ok_doomer.shared.seeds import stream
from ok_doomer.shared.validate import check_floor

TRIES = 20


class NoFloor(Exception):
    """None of the tries came out right (play a made floor instead)."""


@dataclass(frozen=True, slots=True)
class Floor:
    game_map: GameMap
    plan: Plan
    tries: int  # how many it took


def generate(seed: int, storey: str, team: Team | None = None) -> Floor:
    """Run `seed`'s floor `storey`, for `team` (default: both classes)."""
    team = team or Team()
    why: list[str] = []
    for n in range(TRIES):
        try:
            floor = attempt(seed, storey, team, n)
        except Misfit as e:
            why.append(str(e))
            continue
        problems = check(floor.game_map, team)
        if not problems:
            return floor
        why += problems
    raise NoFloor(f"run {seed}, floor {storey}: {TRIES} tries; {why}")


def attempt(seed: int, storey: str, team: Team, n: int) -> Floor:
    """The `n`th try, not checked; `Misfit` if it can't be finished."""
    rules = SCHEDULE[storey]
    plan = make_plan(stream(seed, storey, n, "plan"))
    sheet = draw(plan, storey, rules.name)
    furnish(sheet, stream(seed, storey, n, "furniture"))
    populate(sheet, stream(seed, storey, n, "enemies"), rules)
    supply(sheet, stream(seed, storey, n, "supplies"), rules, team, seed)
    return Floor(sheet.game_map(), plan, n + 1)


def check(game_map: GameMap, team: Team) -> list[str]:
    """Everything that's wrong with a floor for `team`."""
    mode = SOLO.name if team.alone else COOP.name
    problems = list(check_floor(game_map, None, mode, team.roles).problems)
    return problems + check_run_floor(game_map, None, mode)
