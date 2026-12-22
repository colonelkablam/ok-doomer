"""A class's special (GAME.md, "Specials"; decided with the user 22 Dec
2026): charge, got from the class's own sources (the IT Guy downloads it
from the boss's PC and the servers, the Caretaker rummages it out of
clinical waste bins: dispensers of `charge`, shared/dispensers.py), and
spent going berserk: press the boost key (Q) with at least BOOST_MIN and
it drains at DRAIN_PER_SECOND till it's gone, the class's own weapons
doing BOOST_DAMAGE times the damage meanwhile. The IT Guy's is TURBO,
the Caretaker's OVERTIME (the client's names: client/hud.py).

What it does is the server's (deterministic, here); the client shows the
bar, the tags over sources and the tint from PlayerState.
"""

import math

from ok_doomer.shared.events import BoostEnded, BoostRefused, BoostStarted
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import NEWB, role_of
from ok_doomer.shared.weapons import WeaponType
from ok_doomer.shared.world import World

BOOST_MIN = 50  # charge needed to start
DRAIN_PER_SECOND = 10  # so 200, the most, lasts 20 s; 50, 5 s
BOOST_DAMAGE = 2  # times a class weapon's damage, berserk


def boost(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """One tick of the boost key, and of the drain while berserk."""
    pressed = player_input.boost and not player.boost_held
    player.boost_held = player_input.boost
    if player.boosting:
        every = max(1, round(world.config.tick_rate / DRAIN_PER_SECOND))
        if world.tick % every == 0:
            player.charge = max(0, player.charge - 1)
        if player.charge == 0:
            player.boosting = False
            world.events.append(BoostEnded(world.tick, player.id, player.role))
        return
    if not pressed or player.role == NEWB:
        return
    if player.charge < BOOST_MIN:
        world.events.append(BoostRefused(world.tick, player.id, player.charge))
        return
    player.boosting, player.rummaging = True, -1
    world.events.append(BoostStarted(world.tick, player.id, player.role))


def damage(attacker: PlayerState | None, weapon: WeaponType) -> int:
    """What a hit with `weapon` does: doubled for its class, berserk."""
    if attacker is not None and attacker.boosting and role_of(weapon.name) == attacker.role:
        return weapon.damage * BOOST_DAMAGE
    return weapon.damage


def hold_ticks(world: World, seconds: float) -> int:
    return max(1, math.ceil(seconds * world.config.tick_rate - 1e-9))


def stop(player: PlayerState) -> None:
    """Dying: the bar's empty, berserk's over, no rummaging."""
    player.charge, player.boosting, player.rummaging = 0, False, -1
