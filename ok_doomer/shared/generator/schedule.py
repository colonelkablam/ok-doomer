"""The run's schedule, as data: what each generated floor has (DESIGN.md,
Runs, "The run's schedule"). For one player: the enemies multiply by team
size as the lift arrives (shared/reinforce.py)."""

from dataclasses import dataclass

from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.seeds import stream
from ok_doomer.shared.weapons import AMMO_PICKUPS, WEAPONS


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
    dark: bool = False  # a power cut, till someone throws the breaker
    filing: bool = False  # the theme: banks of filing cabinets (Accounts)


# 560 health of ordinary enemies, then 590, and ammo for 1.3 times the need.
# (The made floor 1 has 290, on a floor much smaller. The user played 450
# with 1.5 times on 31 Dec 2026: too few enemies, too much to pick up.)
SCHEDULE: dict[str, FloorRules] = {
    "1": FloorRules("Sales", "sales_manager", 7, 7, 4, 1.3, heavy=True),
    "2": FloorRules("Accounts", "sales_manager", 7, 8, 4, 1.3, contracts=1, dark=True, filing=True),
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


def ammo_box(role: str) -> str:
    """What its ammo comes in."""
    ammo = WEAPONS[heavy_weapon(role)].ammo
    return next(box for box, (kind, _) in AMMO_PICKUPS.items() if kind == ammo)
