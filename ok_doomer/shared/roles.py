"""Classes (GAME.md, Player characters): who a player is in the campaign.
`class` is Python's word, so the code says role.

A player starts a run as the Newb (`NEWB`, no class: fists, and the
universal weapons) and becomes a class by picking up its weapon: the mop
makes you the Caretaker, the keyboard the IT Guy (the ground floor's store
cupboard holds both: decided 22 Dec 2026). A class's weapons are its own:
once you're one class, the other's stay where they lie for you. Only in
modes with classes (`GameMode.classes`: the campaign, together); deathmatch
is classless, its mop anyone's, and so is the campaign alone (`modes.SOLO`:
the Newb throughout, every weapon yours).

You keep your class for the run. Its weapons (the heavy one too: the nail
gun, the disk drive) come up the lift with you, with their ammo
(`carry_up`). Dying, you keep every weapon you held, and lose a share of
your ammo (`come_back`; the user, 28 Dec 2026). A class's ammo is
its own too (`may_use`): nobody walks off with a box they can't fire.
"""

from dataclasses import dataclass

from ok_doomer.shared.pickups import MAX_CHARGE, MAX_COFFEE
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.weapons import AMMO_MAX, BARE_HANDS, WEAPONS, held, holding

NEWB = ""  # no class yet
NEWB_HEALTH = 100  # the Newb's most health, and the measure of the rest


@dataclass(frozen=True, slots=True)
class Role:
    name: str  # PlayerState.role
    title: str  # in messages: "the Caretaker"
    weapons: tuple[str, ...]  # its own: picking one up makes you this class
    kit: tuple[str, ...]  # of those, what it always comes back with (its melee)
    # Its stats (decided 22 Dec 2026, to tune in play): its most health,
    # and how fast it walks, times MovementConfig.walk_speed.
    health: int = NEWB_HEALTH
    speed: float = 1.0
    special: str = ""  # its berserk's name (shared/specials.py): "TURBO"


ROLES: dict[str, Role] = {}


def register_role(role: Role) -> Role:
    if role.name in ROLES or role.name == NEWB:
        raise ValueError(f"role already registered: {role.name!r}")
    for weapon in role.weapons:
        if weapon not in WEAPONS:
            raise ValueError(f"{role.name}: no such weapon {weapon!r}")
        if role_of(weapon) is not None:
            raise ValueError(f"{weapon} is already {role_of(weapon)}'s")
    if not set(role.kit) <= set(role.weapons):
        raise ValueError(f"{role.name}: its kit isn't all its own")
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


def may_use(role: str, ammo: str) -> bool:
    """Does `role` take this ammo, in a mode with classes? Only what one of
    its weapons, or anyone's, fires (the Newb: staples, not nails)."""
    return any(w.ammo == ammo and role_of(w.name) in (None, role) for w in WEAPONS.values())


def kit(role: str) -> tuple[str, ...]:
    """The weapons a class starts a floor with, whatever it held."""
    return ROLES[role].kit if role in ROLES else ()


def max_health(role: str) -> int:
    """A class's most health (the Newb's, NEWB_HEALTH)."""
    return ROLES[role].health if role in ROLES else NEWB_HEALTH


def speed(role: str) -> float:
    """How fast a class walks, times MovementConfig.walk_speed."""
    return ROLES[role].speed if role in ROLES else 1.0


def become(player: PlayerState, role: str) -> None:
    """Make a player that class: their health scales to its most (full
    stays full: 100 of 100 becomes 150 of 150 for the Caretaker, 80 of 80
    for the IT Guy; half stays half), rounded, at least 1."""
    before = max_health(player.role)
    player.role = role
    player.health = max(1, round(player.health * max_health(role) / before))


def come_back(player: PlayerState, death_ammo: float) -> None:
    """Back from dying in the campaign: full health, no coffee, the weapons
    they held, less `death_ammo` of each ammo (rounded down: the last
    few aren't taken)."""
    player.respawn_at = -1
    player.health, player.coffee, player.ready_at = max_health(player.role), 0, 0
    player.ammo = {ammo: n - int(n * death_ammo) for ammo, n in player.ammo.items()}


def equip(player: PlayerState) -> None:
    """Fresh weapons for a player starting over (a deathmatch death, a new
    round, a new floor): their fists and their class's kit, the kit's best
    in hand; no ammo."""
    weapons = BARE_HANDS
    for weapon in kit(player.role):
        weapons = holding(weapons, weapon)
    best = max(kit(player.role), key=lambda w: WEAPONS[w].rank, default=BARE_HANDS)
    player.weapons, player.weapon = weapons, best
    player.ready_at, player.ammo = 0, {}


def carry_up(before: PlayerState, player: PlayerState, classes: bool = True) -> None:
    """Up the lift: `player`, on the new floor, freshly `equip`ped, keeps
    what's their class's own of what they held `before`, and its ammo, and
    has it in hand if they did. Without `classes` (the campaign alone),
    everything."""
    if not classes:
        player.weapons, player.weapon = before.weapons, before.weapon
        player.ammo = dict(before.ammo)
        return
    if before.role not in ROLES:
        return
    own = [w for w in held(before.weapons) if w in ROLES[before.role].weapons]
    for weapon in own:
        player.weapons = holding(player.weapons, weapon)
        ammo = WEAPONS[weapon].ammo
        if ammo:
            player.ammo[ammo] = before.ammo.get(ammo, 0)
    if before.weapon in own:
        player.weapon = before.weapon


# The tank: tough, close range (GAME.md): half as much health again,
# slower. Heavy: the nail gun.
CARETAKER = register_role(
    Role(
        "caretaker",
        "the Caretaker",
        ("mop", "nail_gun"),
        ("mop",),
        health=150,
        speed=0.9,
        special="OVERTIME",
    )
)
# Fragile, strong at range (heavy: floppies, fired from a disk drive): less
# health, and quicker on his feet (speed is what he has over the Caretaker
# until he finds the drive, the staple gun being anyone's).
IT_GUY = register_role(
    Role(
        "it_guy",
        "the IT Guy",
        ("keyboard", "disk_drive"),
        ("keyboard",),
        health=80,
        speed=1.1,
        special="TURBO",
    )
)


def loadout(player: PlayerState, role: str, classes: bool = True) -> None:
    """For testing (the user, 23 Dec 2026: "go to level 1 fully loaded"):
    make a player `role` ("" the Newb) with every weapon they may hold (the
    class's and anyone's; without `classes`, the lot), full ammo, health, coffee and charge. Single
    player only (`python -m ok_doomer.client MAP --loadout ROLE`): a server
    has no way to ask for it."""
    if role and role not in ROLES:
        raise ValueError(f"no such class {role!r} (one of: {', '.join(ROLES)})")
    player.role = role
    weapons = BARE_HANDS
    for name in WEAPONS:
        if not classes or role_of(name) in (None, role or None):
            weapons = holding(weapons, name)
    player.weapons = weapons
    player.weapon = max(held(weapons), key=lambda n: WEAPONS[n].rank)
    player.ammo = {
        ammo: most for ammo, most in AMMO_MAX.items() if not classes or may_use(role, ammo)
    }
    player.health = max_health(role)
    player.coffee = MAX_COFFEE
    player.charge = MAX_CHARGE if role else 0
