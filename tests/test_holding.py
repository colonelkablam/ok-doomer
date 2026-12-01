"""Players drawn holding what they hold (client/holding.py): a body baked
armed, a weapon baked apart, drawn together at the hand, nearest first."""

from ok_doomer.client.holding import holding
from ok_doomer.client.local import LocalSession
from ok_doomer.client.sprites import (
    HELD_SPRITES,
    PLAYER_SPRITE,
    SPRITES,
    armed_name,
)
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.player import PlayerInput

ARMED = armed_name(PLAYER_SPRITE)


def test_every_armed_pose_has_a_hand_and_every_weapon_a_picture() -> None:
    assert SPRITES[ARMED].hand is not None and SPRITES[ARMED].depth is not None
    for name in HELD_SPRITES.values():
        assert SPRITES[name].depth is not None


def test_holding_draws_the_weapon_in_once_and_keeps_it() -> None:
    name = holding(ARMED, "staple_gun")
    assert name == holding(ARMED, "staple_gun") and name in SPRITES
    body, held = SPRITES[ARMED], SPRITES[name]
    from_side, from_back = 4, 8  # (from the front it points at you: little shows)
    added = (held.opaque & ~body.opaque).sum(axis=(1, 2))
    assert added[from_side] > 10  # the gun, out in front of the body
    assert added[from_back] < added[from_side] / 2  # mostly hidden by the body, from behind


def test_nothing_to_hold_or_no_hand_leaves_the_sprite_as_it_is() -> None:
    assert holding(ARMED, "fire_extinguisher") == ARMED  # (no picture of it)
    assert holding(PLAYER_SPRITE, "staple_gun") == PLAYER_SPRITE  # (not armed: no hand)


def test_others_are_drawn_holding_their_weapon() -> None:
    session = LocalSession(arena_map_text(), "ann", "deathmatch", bots=1)
    for _ in range(5):
        session.update(1 / 60, PlayerInput())
    (bot,) = [p for p in session.server.world.players.values() if p.id != session.me()]
    bot.weapons, bot.weapon = "staple_gun", "staple_gun"
    for _ in range(5):
        session.update(1 / 60, PlayerInput())
    names = [s.name for s in session.sprites()]
    assert any(n.endswith("+staple_gun") for n in names)
