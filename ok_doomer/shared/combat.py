"""Damage, death and respawning (GAME.md, Pickups and Player characters).

A hit (`hurt`) comes off coffee first, by its share (`CombatConfig.
coffee_soaks`: a third), the rest off health. At no health a player dies:
the killer scores a frag (a suicide loses one), and the dead come back
`respawn_seconds` later (`respawn_due`, each tick, by the server: at the
spawn farthest from the living in deathmatch, the floor's start in the
campaign) with full health and no coffee; in the campaign a death takes one
of the team's lives (shared/runs.py) and some ammo, not weapons. The dead don't act: the
simulation ignores their inputs (shared/sim.py).

Enemies (`hurt_enemy`) have no coffee: a hit comes off their health, and
at none they die and stay dead, lying where they fell.
"""

import math

from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.events import (
    Blocked,
    BossEnraged,
    Died,
    EnemyDied,
    EnemyHurt,
    Hurt,
    MatchStarted,
    MatchWon,
)
from ok_doomer.shared.loot import next_level, offers
from ok_doomer.shared.modes import DEATHMATCH, GAME_MODES
from ok_doomer.shared.pickups import Loot
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.roles import come_back, equip, max_health
from ok_doomer.shared.rounding import kept
from ok_doomer.shared.runs import gain_life, lose_life, run_over
from ok_doomer.shared.sim import obstacles_near
from ok_doomer.shared.spawn import place_player
from ok_doomer.shared.specials import stop
from ok_doomer.shared.weapons import GUARD_ARC, WEAPONS
from ok_doomer.shared.world import World, place_drops

NOBODY = 0  # `by` for harm that's nobody's doing (no player has id 0)


def hurt(
    world: World,
    victim: PlayerState,
    amount: int,
    by: int = NOBODY,
    what: str = "",
    source: tuple[float, float] | None = None,
    thrown: bool = False,
) -> None:
    """`victim` takes a hit of `amount` from player `by`, or from `what`
    when it's no player's doing (an enemy: "an Office Drone"; `by` stays
    NOBODY, as enemies' ids aren't players'). From `source` (x, y), it can
    be blocked (`blocked`: a slam's ring has none, so can't be); `thrown`,
    a thrown thing, all of it."""
    if victim.dead or amount <= 0 or run_over(world):
        return
    stopped = blocked(victim, amount, source, thrown)
    if stopped:
        world.events.append(Blocked(world.tick, victim.id, stopped))
        amount -= stopped
        if amount <= 0:
            return
    victim.rummaging = -1  # a hit breaks off a download (shared/specials.py)
    soaked = min(victim.coffee, round(amount * world.config.combat.coffee_soaks))
    victim.coffee -= soaked
    victim.health = max(0, victim.health - (amount - soaked))
    world.events.append(Hurt(world.tick, victim.id, amount, soaked, by, victim.health))
    if victim.health == 0:
        _die(world, victim, by, what)


def blocked(
    victim: PlayerState, amount: int, source: tuple[float, float] | None, thrown: bool
) -> int:
    """How much of a hit of `amount` from `source` their block stops
    (shared/weapons.py, GUARD_ARC): 0 unless they're guarding and it comes
    from in front."""
    weapon = WEAPONS.get(victim.weapon)
    if not victim.guarding or source is None or weapon is None:
        return 0
    dx, dy = source[0] - victim.x, source[1] - victim.y
    if math.hypot(dx, dy) > 1e-9:
        off = abs((math.atan2(dy, dx) - victim.angle + math.pi) % math.tau - math.pi)
        if off > math.radians(GUARD_ARC):
            return 0
    return amount if thrown else round(amount * weapon.block)


def hurt_enemy(
    world: World, victim: Enemy, amount: int, by: int = NOBODY, shove: float = 1.0
) -> None:
    """Enemy `victim` takes a hit of `amount` from player `by`, shoving it
    `shove` times as hard as it hurts (WeaponType.shove)."""
    if victim.dead or amount <= 0:
        return
    calm = not victim.enraged
    victim.health = max(0, victim.health - amount)
    victim.hurt_at = world.tick
    if calm and victim.enraged:  # (a boss, below its enrage_at)
        world.events.append(BossEnraged(world.tick, victim.id, victim.type))
    world.events.append(
        EnemyHurt(world.tick, victim.id, victim.type, amount, by, victim.health, amount * shove)
    )
    if victim.health == 0:
        victim.dead_at = world.tick
        world.events.append(EnemyDied(world.tick, victim.id, victim.type, by))
        _drop(world, victim)
        if victim.kind.boss:
            gain_life(world)
            _drop_loot(world, victim)


def _drop(world: World, victim: Enemy) -> None:
    """What it carried (a pass), on the floor where it fell."""
    pickup_id = world.drops.get(victim.id)
    if pickup_id is not None:
        place_drops(world)
        world.pickups[pickup_id].taken = False


LOOT_OUT = 0.7  # cells from the body each lies (two: either side)


def _drop_loot(world: World, boss: Enemy) -> None:
    """A weapon for each player (alone, a choice of two: shared/loot.py),
    on the floor by its body, where there's room."""
    classes = GAME_MODES[world.mode].classes
    players = sorted(world.players.values(), key=lambda p: p.id)
    left = [(player, name) for player in players for name in offers(player, classes, world.rng)]
    for (player, name), (x, y) in zip(left, _beside(world, boss, len(left)), strict=True):
        level = next_level(player.weapons, player.levels, name)
        z = world.map.floor_at(x, y)
        world.loot.append(Loot(world.next_id, player.id, name, level, x, y, z))
        world.next_id += 1


def _beside(world: World, body: Enemy, count: int) -> list[tuple[float, float]]:
    """`count` spots evenly round a body, LOOT_OUT from it, turned till
    they're all clear; nowhere clear: nearer, and then on it."""
    floor = world.map.floor_at(body.x, body.y)

    def clear(x: float, y: float) -> bool:
        half = (x + body.x) / 2, (y + body.y) / 2
        flat = all(world.map.floor_at(*at) == floor for at in ((x, y), half))
        return flat and not obstacles_near(world, x, y, 0.15)

    for out in (LOOT_OUT, LOOT_OUT / 2):
        for turn in range(8):
            ways = [math.tau * (turn / 8 + i / count) for i in range(count)]
            spots = [
                (kept(body.x + math.cos(a) * out), kept(body.y + math.sin(a) * out)) for a in ways
            ]
            if all(clear(x, y) for x, y in spots):
                return spots
    return [(kept(body.x), kept(body.y))] * count


def strike(
    world: World,
    victim: PlayerState | Enemy,
    amount: int,
    by: int = NOBODY,
    shove: float = 1.0,
    source: tuple[float, float] | None = None,
    thrown: bool = False,
) -> None:
    """A hit on whoever it is: a player (from `source`, blockable: `hurt`)
    or an enemy (shoved: `hurt_enemy`)."""
    if isinstance(victim, Enemy):
        hurt_enemy(world, victim, amount, by, shove)
    else:
        hurt(world, victim, amount, by, source=source, thrown=thrown)


def _die(world: World, victim: PlayerState, by: int, what: str = "") -> None:
    killer = world.players.get(by)
    if killer is victim:
        victim.frags -= 1  # a suicide
    elif killer is not None:
        killer.frags += 1
    delay = round(world.config.combat.respawn_seconds * world.config.tick_rate)
    victim.respawn_at = world.tick + max(1, delay)
    victim.z_velocity, victim.crouching, victim.use_held = 0.0, False, False
    victim.weapon_held, victim.guarding, victim.alt_held = 0, False, False
    stop(victim)
    by_name = killer.name if killer is not None else what
    world.events.append(Died(world.tick, victim.id, victim.name, by, by_name))
    lose_life(world)


def check_match(world: World) -> None:
    """Deathmatch rounds (the server, each tick, after the hits): someone at
    the frag limit wins (`MatchWon`) and the intermission starts; when it's
    over, a new round (`MatchStarted`): frags back to nothing, everyone
    back in, empty-handed, at full health, the pickups all there again,
    nothing in flight."""
    if world.mode != DEATHMATCH.name:
        return
    combat = world.config.combat
    if world.over_until < 0:
        best = max(world.players.values(), key=lambda p: (p.frags, -p.id), default=None)
        if best is not None and best.frags >= combat.frag_limit:
            pause = round(combat.intermission_seconds * world.config.tick_rate)
            world.over_until = world.tick + max(1, pause)
            world.events.append(MatchWon(world.tick, best.id, best.name, best.frags))
        return
    if world.tick < world.over_until:
        return
    world.over_until = -1
    world.projectiles.clear()
    world.returns.clear()
    for pickup in world.pickups:
        pickup.taken = False
    for dispenser in world.dispensers:
        dispenser.used.clear()
    for player in sorted(world.players.values(), key=lambda p: p.id):
        player.frags, player.respawn_at = 0, -1
        player.health, player.coffee = max_health(player.role), 0
        equip(player)
        place_player(world, player)
    world.events.append(MatchStarted(world.tick))


def respawn_due(world: World) -> None:
    """Bring back the dead whose time's up (the server, each tick): full
    health, no coffee. In the campaign they keep their weapons and lose some
    ammo (roles.come_back), and nobody's back once the run's over; in
    deathmatch it's bare hands, and the dispensers' allowance for them
    starts again (GAME.md, Pickups)."""
    if run_over(world):
        return
    for player in sorted(world.players.values(), key=lambda p: p.id):
        if player.dead and world.tick >= player.respawn_at:
            if world.mode != DEATHMATCH.name:
                come_back(player, world.config.combat.death_ammo)
            else:
                player.respawn_at = -1
                player.health, player.coffee = max_health(player.role), 0
                equip(player)
                for dispenser in world.dispensers:
                    dispenser.used.pop(player.id, None)
            place_player(world, player)
