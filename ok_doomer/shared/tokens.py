"""Upgrade tokens (GAME.md, "Upgrade tokens"; the user, 30 Dec 2026): each
boss beaten gives every player one (combat.hurt_enemy), kept through dying
and the lift, gone with the run. The upgrade key (U) spends them on the
weapon in hand, a level at a time (weapons.LEVELS). Asking whether you're
sure is the client's (client/upgrade.py): here a press is a purchase.
"""

from ok_doomer.shared.events import TokensGained, Upgraded
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.weapons import LEVELS, MAX_LEVEL
from ok_doomer.shared.world import World

COST = {2: 1, 3: 2}  # tokens, to reach each level (the user, 31 Dec 2026)


def next_level(player: PlayerState) -> int | None:
    """The level the weapon in hand would go up to (None: it's as good as
    it gets, or has no levels: fists)."""
    level = player.levels.get(player.weapon, 1) + 1
    return level if player.weapon in LEVELS and level <= MAX_LEVEL else None


def give_tokens(world: World) -> None:
    """A boss is beaten: one each, the dead too. (Those who've dropped out:
    the server, on TokensGained.)"""
    for player in world.players.values():
        player.tokens += 1
    world.events.append(TokensGained(world.tick))


def upgrade(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """One tick of the upgrade key: a press buys the next level, if they
    can pay."""
    pressed = player_input.upgrade and not player.upgrade_held
    player.upgrade_held = player_input.upgrade
    level = next_level(player)
    if not pressed or level is None or player.tokens < COST[level]:
        return
    player.tokens -= COST[level]
    player.levels[player.weapon] = level
    world.events.append(Upgraded(world.tick, player.id, player.weapon, level))
