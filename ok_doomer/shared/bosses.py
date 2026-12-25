"""Floor bosses (GAME.md, Enemies, "The Boss"): a head of department on
every floor, holding the floor's lift pass. One template, many bosses:
`register_boss` is the base, every number of a boss defaulted; a boss is
its name, title and the thing it throws, and whatever it does
differently. The generator (milestone 7) picks or varies one per floor
from these: a department's boss for each floor's theme.

What every boss does (decided with the user 20 Dec 2026; the "boss"
brain, shared/brains.py), each move answered by one of yours:
- **Charge**: crouches, turning after you (the warning), then rushes
  straight ahead: step aside. Run into a wall, it's dazed: hit it then.
- **Volley**: a fan of what it throws (its department's: the Sales
  Manager's brochures): sidestep between them.
- **Slam**: thumps the floor; a ring spreads out from it along the floor:
  jump it.
- **Enraged** below half its health: quicker, quicker to wind up, wider
  volleys.
Its health scales with the players: `health`, and `health_per_player` for
each past the first (counted when it first acts on someone). Hits don't
stun it (`pain_chance` 0); a staple barely shoves it.

Registering a boss registers its three moves (`<name>_charge`, its thrown
thing's name, `<name>_slam`), its enemy type (brain "boss") and so its
map thing: `sales_manager 15.5 13.5 270 drops=pass_gold`.
"""

from ok_doomer.shared.enemies import (
    EnemyAttack,
    EnemyType,
    register_enemy_attack,
    register_enemy_type,
)

BOSS_TYPES: dict[str, EnemyType] = {}


def register_boss(
    name: str,
    title: str,
    description: str,
    thrown: str,
    *,
    health: int = 600,  # ~60 staples alone (decided 22 Dec 2026, to tune in play)
    health_per_player: int = 300,
    speed: float = 2.2,  # a stride, under a player's walk (3.5)
    radius: float = 0.34,  # broad (drawn ~1.4 times a player's width)
    height: float = 0.8,  # a head taller than a Manager (0.7)
    sight: float = 14.0,
    keep_range: float = 4.0,
    # The charge: a rush at twice your walk, for up to 8 cells; 20 if it
    # catches you; 1.5 s dazed into a wall. Its wind-up's long (0.8 s):
    # time to see it and step aside.
    charge_speed: float = 7.0,
    charge_reach: float = 8.0,
    charge_damage: int = 20,
    charge_wind_up: float = 0.8,
    charge_daze: float = 1.5,
    # The volley: three (five enraged) across 30 degrees, a memo's speed.
    volley_count: int = 3,
    volley_enraged: int = 2,
    volley_fan: float = 30.0,
    volley_damage: int = 8,
    volley_speed: float = 10.0,
    # The slam: within 3 cells of you; its ring out to 5 cells at 4 a
    # second (a jump's ~0.5 s in the air clears it), 15 a hit.
    slam_within: float = 3.0,
    slam_reach: float = 5.0,
    slam_speed: float = 4.0,
    slam_damage: int = 15,
    slam_wind_up: float = 0.7,
    heft: float = 0.5,  # a shove (the mop) moves it 0.75 cells: near a pillar, a daze
    enrage_at: float = 0.5,
    enraged_pace: float = 1.3,
    enraged_haste: float = 1.35,
) -> EnemyType:
    """A boss from the base: its own numbers where given, the rest the
    template's."""
    register_enemy_attack(
        EnemyAttack(
            f"{name}_charge",
            "charge",
            damage=charge_damage,
            reach=charge_reach,
            arc=20.0,
            sweep=(0.0, height),
            start_within=10.0,
            start_beyond=2.5,
            wind_up=charge_wind_up,
            recovery=0.5,
            track=1.0,
            speed=charge_speed,
            daze=charge_daze,
        )
    )
    register_enemy_attack(
        EnemyAttack(
            thrown,
            "throw",
            damage=volley_damage,
            reach=0.0,
            arc=20.0,
            sweep=(0.0, 0.0),
            start_within=12.0,
            wind_up=0.6,
            recovery=0.6,
            track=0.8,
            wind_up_spread=0.1,
            speed=volley_speed,
            aim_spread=2.0,
            count=volley_count,
            fan=volley_fan,
            enraged_count=volley_enraged,
        )
    )
    register_enemy_attack(
        EnemyAttack(
            f"{name}_slam",
            "slam",
            damage=slam_damage,
            reach=slam_reach,
            arc=180.0,
            sweep=(0.0, 0.1),
            start_within=slam_within,
            wind_up=slam_wind_up,
            recovery=0.7,
            track=0.5,
            wave_speed=slam_speed,
        )
    )
    boss = register_enemy_type(
        EnemyType(
            name,
            description,
            title=title,
            health=health,
            radius=radius,
            height=height,
            speed=speed,
            sight=sight,
            dark_sight=4.0,
            fov_degrees=140.0,
            reaction_seconds=0.4,
            memory_seconds=30.0,  # it doesn't forget you
            turn_degrees=270.0,
            pain_chance=0.0,
            attacks=(f"{name}_charge", thrown, f"{name}_slam"),
            brain="boss",
            knock=0.003,
            heft=heft,
            keep_range=keep_range,
            weights={"aggression": 0.8, "caution": 0.1, "curiosity": 0.7},
            health_per_player=health_per_player,
            enrage_at=enrage_at,
            enraged_pace=enraged_pace,
            enraged_haste=enraged_haste,
            boss=True,
        )
    )
    BOSS_TYPES[name] = boss
    return boss


# Floor 1's (the sales floor; chosen 20 Dec 2026): all the template's
# numbers; throws glossy brochures.
SALES_MANAGER = register_boss(
    "sales_manager",
    "the Sales Manager",
    "the Sales Manager, floor 1's boss: charges, throws brochures, slams the floor",
    "brochure",
)
