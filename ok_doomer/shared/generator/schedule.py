"""The run's schedule, as data: what each generated floor has (DESIGN.md,
Runs, "The run's schedule"). For one player: the enemies multiply by team
size as the lift arrives (shared/reinforce.py)."""

from dataclasses import dataclass

from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.seeds import stream
from ok_doomer.shared.weapons import WEAPONS


@dataclass(frozen=True, slots=True)
class FloorRules:
    name: str
    boss: str
    managers: int  # ordinary enemies: 50 health each
    drones: int  # 30 each
    guards: int  # drones of those in the boss's room
    ammo: float  # and charge: this many times what's needed (LEVELS.md, "Supplies")
    heavy: bool = False  # the class's heavy weapon is here to find
    contracts: int = 0  # lives (GAME.md, Pickups)


# 450 health of ordinary enemies, then 480 (the user, 31 Dec 2026: more
# than the made floor 1's 290, on floors three quarters bigger).
SCHEDULE: dict[str, FloorRules] = {
    "1": FloorRules("Sales", "sales_manager", 6, 5, 3, 1.5, heavy=True),
    "2": FloorRules("Accounts", "sales_manager", 6, 6, 3, 1.5, contracts=1),
}


@dataclass(frozen=True, slots=True)
class Team:
    """Who a floor's stocked for: the classes there are, or none, playing
    alone (then the run picks whose heavy weapon there is)."""

    roles: tuple[str, ...] = tuple(ROLES)

    @property
    def alone(self) -> bool:
        return not self.roles

    def stocked(self, seed: int) -> tuple[str, ...]:
        """The classes whose heavy weapon and its ammo are on run `seed`'s
        floors."""
        return self.roles or (stream(seed, "heavy").choice(sorted(ROLES)),)


def heavy_weapon(role: str) -> str:
    """A class's heavy weapon."""
    return next(w for w in ROLES[role].weapons if WEAPONS[w].ammo)
