"""Classes (GAME.md, Player characters): who a player is in the campaign.
`class` is Python's word, so the code says role.

A player starts a run as the Newb (`NEWB`, no class: fists, and the
universal weapons) and becomes a class by picking up its weapon: the mop
makes you the Caretaker, the keyboard the IT Guy (the ground floor's store
cupboard holds both: decided 22 Dec 2026). A class's weapons are its own:
once you're one class, the other's stay where they lie for you. Only in
modes with classes (`GameMode.classes`: the campaign); deathmatch is
classless, its mop anyone's.

You keep your class for the run: dying, you're back with its melee
weapon (`kit`), and up the lift it comes with you. (Its heavy weapon,
when there is one: whether that's kept too is undecided.)
"""

from dataclasses import dataclass

from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.weapons import BARE_HANDS, WEAPONS, holding

NEWB = ""  # no class yet


@dataclass(frozen=True, slots=True)
class Role:
    name: str  # PlayerState.role
    title: str  # in messages: "the Caretaker"
    weapons: tuple[str, ...]  # its own: picking one up makes you this class


ROLES: dict[str, Role] = {}


def register_role(role: Role) -> Role:
    if role.name in ROLES or role.name == NEWB:
        raise ValueError(f"role already registered: {role.name!r}")
    for weapon in role.weapons:
        if weapon not in WEAPONS:
            raise ValueError(f"{role.name}: no such weapon {weapon!r}")
        if role_of(weapon) is not None:
            raise ValueError(f"{weapon} is already {role_of(weapon)}'s")
    ROLES[role.name] = role
    return role


def role_of(weapon: str) -> str | None:
    """The class whose weapon it is; None: anyone's (the staple gun)."""
    return next((r.name for r in ROLES.values() if weapon in r.weapons), None)


def may_take(role: str, weapon: str) -> bool:
    """May a player of `role` pick `weapon` up, in a mode with classes? The
    Newb may take any (and becomes its class); a class, its own and
    anyone's."""
    owner = role_of(weapon)
    return owner is None or role in (NEWB, owner)


def kit(role: str) -> tuple[str, ...]:
    """The weapons a class comes back with after dying, and up the lift."""
    return ROLES[role].weapons if role in ROLES else ()


def equip(player: PlayerState) -> None:
    """Fresh weapons for a player starting over (back from dying, a new
    round, a new floor): their fists and their class's kit, the kit's best
    in hand; no ammo."""
    weapons = BARE_HANDS
    for weapon in kit(player.role):
        weapons = holding(weapons, weapon)
    best = max(kit(player.role), key=lambda w: WEAPONS[w].rank, default=BARE_HANDS)
    player.weapons, player.weapon = weapons, best
    player.ready_at, player.ammo = 0, {}


# The tank: tough, close range (GAME.md). Its heavy weapon, the nail gun,
# later.
CARETAKER = register_role(Role("caretaker", "the Caretaker", ("mop",)))
# Fragile, strong at range. The floppies (fired from a disk drive) later.
IT_GUY = register_role(Role("it_guy", "the IT Guy", ("keyboard",)))
