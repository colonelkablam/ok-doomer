"""One generated floor: `generate(41327, "1")` is run 41327's floor 1, the
same every time. So far its rooms, corridors, doors and lifts: no
furniture, enemies or supplies yet (LEVELS.md, "How a floor's laid out")."""

from dataclasses import dataclass

from ok_doomer.shared.generator.build import draw
from ok_doomer.shared.generator.plan import Misfit, Plan, make_plan
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.seeds import stream

NAMES = {"1": "Sales", "2": "Accounts"}  # the floors there are (GAME.md, Themes)
TRIES = 20


class NoFloor(Exception):
    """None of the tries came out right (play a made floor instead)."""


@dataclass(frozen=True, slots=True)
class Floor:
    game_map: GameMap
    plan: Plan
    tries: int  # how many it took


def generate(seed: int, storey: str) -> Floor:
    """Run `seed`'s floor `storey`; each try has numbers of its own."""
    for n in range(TRIES):
        try:
            plan = make_plan(stream(seed, storey, n, "plan"))
        except Misfit:
            continue
        return Floor(draw(plan, storey, NAMES[storey]).game_map(), plan, n + 1)
    raise NoFloor(f"run {seed}, floor {storey}: {TRIES} tries")
