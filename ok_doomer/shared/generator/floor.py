"""One generated floor: `generate(41327, "1")` is run 41327's floor 1, the
same every time for the same team (LEVELS.md, "How a floor's laid out").

Each try has random numbers of its own, and is checked as it would be
played (shared/validate.py, shared/run_checks.py); a floor that fails any
check is thrown away. The team changes only what's lying about for them.

A server makes its next floor a slice at a time (`Coming`; shared/slices.py)
while the one below is played.
"""

import logging
from collections.abc import Collection
from dataclasses import dataclass, replace

from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.generator.build import draw
from ok_doomer.shared.generator.furnish import furnish
from ok_doomer.shared.generator.plan import Misfit, Plan, make_plan
from ok_doomer.shared.generator.schedule import SCHEDULE, Team
from ok_doomer.shared.generator.stock import for_team, populate, supply
from ok_doomer.shared.mapfile import GameMap, format_map
from ok_doomer.shared.modes import COOP, SOLO
from ok_doomer.shared.run_checks import checking_run_floor
from ok_doomer.shared.seeds import stream
from ok_doomer.shared.slices import Work, finish
from ok_doomer.shared.validate import checking_floor

log = logging.getLogger(__name__)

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
    return _only_for(finish(making(seed, storey, team.alone)), team)


def making(seed: int, storey: str, alone: bool) -> Work[Floor]:
    """It, in slices, stocked for one playing alone or for every class;
    `NoFloor` if it can't be."""
    team = Team(()) if alone else Team()
    why: list[str] = []
    for n in range(TRIES):
        try:
            floor = yield from attempting(seed, storey, team, n)
        except Misfit as e:
            why.append(str(e))
            continue
        problems = yield from checking(floor.game_map, team)
        if not problems:
            return floor
        why += problems
    raise NoFloor(f"run {seed}, floor {storey}: {TRIES} tries; {why}")


def attempt(seed: int, storey: str, team: Team, n: int) -> Floor:
    """The `n`th try, not checked; `Misfit` if it can't be finished."""
    everyone = team if team.alone else Team()
    return _only_for(finish(attempting(seed, storey, everyone, n)), team)


def attempting(seed: int, storey: str, team: Team, n: int) -> Work[Floor]:
    rules = SCHEDULE[storey]
    plan = make_plan(stream(seed, storey, n, "plan"))
    yield
    sheet = draw(plan, storey, rules.name)
    furnish(sheet, stream(seed, storey, n, "furniture"), rules)
    yield
    populate(sheet, stream(seed, storey, n, "enemies"), rules)
    yield
    supply(sheet, stream(seed, storey, n, "supplies"), rules, team, seed)
    yield
    floor = Floor(sheet.game_map(), plan, n + 1)
    yield
    return floor


def check(game_map: GameMap, team: Team) -> list[str]:
    """Everything that's wrong with a floor for `team`."""
    return finish(checking(game_map, team))


def checking(game_map: GameMap, team: Team) -> Work[list[str]]:
    mode = SOLO.name if team.alone else COOP.name
    report = yield from checking_floor(game_map, None, mode, team.roles)
    in_a_run = yield from checking_run_floor(game_map, None, mode)
    return [*report.problems, *in_a_run]


def _only_for(floor: Floor, team: Team) -> Floor:
    return replace(floor, game_map=for_team(floor.game_map, team.roles))


class Coming:
    """The next floor of a run, being made."""

    def __init__(self, seed: int, storey: str, alone: bool) -> None:
        self.seed, self.storey = seed, storey
        self._work = self._making(alone)
        self._map: GameMap | None = None  # once it's done
        self.ready = False

    def _making(self, alone: bool) -> Work[None]:
        try:
            floor = yield from making(self.seed, self.storey, alone)
            self._map = floor.game_map
        except NoFloor:
            log.exception("playing the made floor instead")
        self.ready = True

    def work(self) -> None:
        """A slice more of it, if there's any to do."""
        if not self.ready:
            next(self._work, None)

    def map_text(self, roles: Collection[str]) -> str:
        """Its map file's text, for a team of `roles` (finished first, if it
        isn't: the lift was quick)."""
        if not self.ready:
            log.info("floor %s wasn't ready: finishing it", self.storey)
            finish(self._work)
        if self._map is None:
            return floor_map_text(self.storey)
        return format_map(for_team(self._map, roles))
