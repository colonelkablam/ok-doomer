"""Upgrade tokens (shared/tokens.py, client/upgrade.py) and quick swap
(client/quickswap.py): GAME.md, "The whole set of weapons"."""

import numpy as np
import pytest

from ok_doomer.client.hud import draw_offer, message_for
from ok_doomer.client.local import LocalSession
from ok_doomer.client.quickswap import BAR_AFTER, HOLD_SECONDS, QuickSwap
from ok_doomer.client.statusbar import StatusBar
from ok_doomer.client.tips import Tips
from ok_doomer.client.upgrade import SHOWN_SECONDS, Upgrading
from ok_doomer.server.game import GameServer, merge_inputs
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.combat import hurt_enemy
from ok_doomer.shared.events import TokensGained, Upgraded
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import (
    PROTOCOL_VERSION,
    Hello,
    Input,
    ProtocolError,
    Welcome,
    decode,
    encode,
    input_from_dict,
)
from ok_doomer.shared.roles import loadout
from ok_doomer.shared.sim import step
from ok_doomer.shared.spawn import arrive_on_floor, return_player, spawn_player, start_run
from ok_doomer.shared.weapons import LEVELS, MAX_LEVEL
from ok_doomer.shared.world import World, drain_events, new_world


def _world(players: int = 1, tokens: int = 0, weapon: str = "nail_gun") -> World:
    world = new_world(parse_map(floor_map_text("1")), "coop", seed=3)
    for i in range(players):
        p = spawn_player(world, i + 1, f"p{i + 1}")
        loadout(p, "caretaker", tokens=tokens)
        p.weapon = weapon
    drain_events(world)
    return world


def _press(world: World, times: int = 1) -> None:
    for _ in range(times):
        step(world, {1: PlayerInput(upgrade=True)})
        step(world, {1: PlayerInput()})


def _beat_the_boss(world: World) -> None:
    hurt_enemy(world, next(e for e in world.enemies if e.kind.boss), 10_000, by=1)


# -- getting them -----------------------------------------------------------------


def test_a_boss_beaten_is_a_token_each_the_dead_too() -> None:
    world = _world(players=2)
    world.players[2].respawn_at = 999
    hurt_enemy(world, next(e for e in world.enemies if not e.kind.boss), 10_000, by=1)
    assert [p.tokens for p in world.players.values()] == [0, 0]
    _beat_the_boss(world)
    assert [p.tokens for p in world.players.values()] == [1, 1]
    assert sum(isinstance(e, TokensGained) for e in world.events) == 1


def test_whoever_dropped_out_has_theirs_when_theyre_back() -> None:
    server = GameServer()
    for name in ("ann", "bob"):
        assert isinstance(server.join(Hello(PROTOCOL_VERSION, name)), Welcome)
        server.world.players[len(server.clients)].role = "caretaker"
    server._new_floor("1", {1: [], 2: []})
    server.leave(2, "timed out")
    _beat_the_boss(server.world)
    server.tick()
    again = server.join(Hello(PROTOCOL_VERSION, "bob"))
    assert isinstance(again, Welcome)
    assert server.world.players[again.player_id].tokens == server.world.players[1].tokens == 1


def test_kept_up_the_lift_and_on_rejoining_gone_with_the_run() -> None:
    world = _world(tokens=2)
    assert arrive_on_floor(world, floor_map_text("1")).players[1].tokens == 2
    assert start_run(world, floor_map_text("G")).players[1].tokens == 0
    ann = world.players.pop(1)
    assert return_player(world, 7, ann).tokens == 2


# -- spending them ------------------------------------------------------------------


def test_a_press_is_a_level_one_token_then_two() -> None:
    world = _world(tokens=4)
    ann = world.players[1]
    step(world, {1: PlayerInput(upgrade=True)})
    step(world, {1: PlayerInput(upgrade=True)})  # held: still the one press
    assert ann.levels == {"nail_gun": 2} and ann.tokens == 3
    step(world, {1: PlayerInput()})
    _press(world)
    assert ann.levels == {"nail_gun": 3} and ann.tokens == 1
    _press(world)  # as good as it gets
    assert ann.levels == {"nail_gun": 3} and ann.tokens == 1
    bought = [e for e in world.events if isinstance(e, Upgraded)]
    assert [e.level for e in bought] == [2, 3]
    assert message_for(bought[0]) == "Nail gun II: goes through one into the next"


def test_not_without_the_price_nor_on_fists() -> None:
    world = _world(tokens=0)
    _press(world)
    assert not world.players[1].levels
    world.players[1].tokens, world.players[1].levels = 1, {"nail_gun": 2}  # level 3 is two
    _press(world)
    assert world.players[1].levels == {"nail_gun": 2} and world.players[1].tokens == 1
    world.players[1].weapon = "fists"
    _press(world)
    assert world.players[1].tokens == 1


def test_the_first_press_shows_the_second_buys() -> None:
    up = Upgrading("U")
    you = PlayerState(1, "ann", 0, 0, 0, weapons="fists,mop", weapon="mop", tokens=1)
    assert not up.update(0.0, True, you) and not up.update(0.1, True, you)  # held isn't a yes
    assert up.lines(0.1, you) == ["MOP II", "SHOVES ALL ROUND YOU", "U AGAIN: 1 TOKEN OF YOUR 1"]
    assert not up.update(0.2, False, you)
    assert up.update(0.3, True, you) and up.update(0.4, True, you)  # till it's let go
    you.levels, you.tokens = {"mop": 2}, 0
    assert up.update(0.5, True, you) and not up.lines(0.5, you)
    assert not up.update(0.6, False, you)
    assert not up.update(0.7, True, you)
    assert up.lines(0.7, you)[-1] == "COSTS 2 TOKENS: YOU HAVE NONE"
    up.update(0.8, False, you)
    assert not up.update(0.9, True, you)  # can't pay: never asked


def test_the_yes_must_be_soon_and_for_the_same_weapon() -> None:
    you = PlayerState(1, "ann", 0, 0, 0, weapons="fists,mop,staple_gun", weapon="mop", tokens=5)
    late, other = Upgrading(), Upgrading()
    for up in (late, other):
        up.update(0.0, True, you)
        up.update(0.1, False, you)
    assert not late.update(SHOWN_SECONDS + 0.1, True, you)
    you.weapon = "staple_gun"
    assert not other.update(0.2, True, you)
    assert other.lines(0.2, you)[0] == "STAPLE GUN II"
    you.weapon = "fists"
    other.update(0.3, False, you)
    other.update(0.4, True, you)
    assert other.lines(0.4, you) == ["FISTS", "CAN'T BE UPGRADED"]


# -- quick swap -----------------------------------------------------------------------


class Hands:
    """A player whose server does as it's asked, a frame (0.05 s) later."""

    def __init__(self, *weapons: str) -> None:
        self.you = PlayerState(1, "ann", 0, 0, 0, weapons=",".join(weapons), weapon=weapons[0])
        self.swap, self.now = QuickSwap(), 0.0

    def frame(self, key: bool, other: bool = False) -> str:
        self.now += 0.05
        take = self.swap.update(self.now, key, self.you, other)
        if take:
            self.you.weapon = take
        return take

    def take(self, weapon: str) -> None:
        self.you.weapon = weapon
        self.frame(False)

    def tap(self) -> str:
        self.frame(True)
        assert self.you.weapon == self.swap.in_hand  # nothing till it's let go
        self.frame(False)
        self.frame(False)
        return self.you.weapon

    def hold(self) -> str:
        before = self.you.weapon
        for _ in range(int(HOLD_SECONDS / 0.05) + 3):
            self.frame(True)
        self.frame(False)
        self.frame(False)
        assert self.you.weapon == before  # a hold isn't a tap too
        return self.swap.news()


def test_hold_puts_two_on_it_and_a_tap_goes_between_them() -> None:
    hands = Hands("mop", "staple_gun", "nail_gun")
    assert hands.hold() == "QUICK SWAP: MOP"
    hands.take("nail_gun")
    assert hands.hold() == "QUICK SWAP: MOP + NAIL GUN"
    assert [hands.tap() for _ in range(3)] == ["mop", "nail_gun", "mop"]
    hands.take("staple_gun")  # from a third: the one of the two last held
    assert hands.tap() == "mop"
    hands.take("staple_gun")
    assert hands.hold() == "QUICK SWAP: NAIL GUN + STAPLE GUN"  # the older one's out


def test_a_hold_has_a_bar_a_tap_doesnt() -> None:
    you = PlayerState(1, "ann", 0, 0, 0, weapons="fists,mop", weapon="mop")
    swap = QuickSwap()
    swap.update(1.0, True, you)
    assert swap.holding(1.0 + BAR_AFTER / 2) is None
    half = swap.holding(1.0 + HOLD_SECONDS / 2)
    assert half is not None and half[0] == "QUICK SWAP" and half[1] == pytest.approx(0.5)
    swap.update(1.0 + HOLD_SECONDS + 0.01, True, you)  # done: the words say so
    assert swap.holding(1.0 + HOLD_SECONDS + 0.02) is None and swap.chosen == ["mop"]


def test_with_none_chosen_a_tap_is_the_last_weapon() -> None:
    hands = Hands("mop", "staple_gun", "nail_gun")
    hands.frame(False)
    assert hands.tap() == "mop"  # nothing before it
    hands.take("nail_gun")
    assert [hands.tap(), hands.tap()] == ["mop", "nail_gun"]


def test_a_new_run_a_chat_or_a_number_key_calls_it_off() -> None:
    hands = Hands("mop", "nail_gun")
    hands.hold()
    hands.you.weapons = hands.you.weapon = "fists"
    hands.frame(False)
    assert not hands.swap.chosen and hands.tap() == "fists"
    hands = Hands("mop", "nail_gun")
    hands.take("nail_gun")
    hands.frame(True)
    hands.swap.cancel()
    assert hands.frame(False) == ""
    hands.frame(True)
    assert hands.frame(False, other=True) == "" and hands.frame(False) == ""


def test_the_server_takes_it_in_hand_by_name_once_and_only_if_held() -> None:
    world = _world()
    ann = world.players[1]
    step(world, {1: PlayerInput(take="mop")})
    ready = ann.ready_at
    assert ann.weapon == "mop" and ready > world.tick
    step(world, {1: PlayerInput(take="mop")})
    assert ann.ready_at == ready
    for name in ("disk_drive", "nonsense", ""):
        step(world, {1: PlayerInput(take=name)})
        assert ann.weapon == "mop"


def test_both_cross_the_wire_and_arent_lost_in_a_backlog() -> None:
    sent = Input(3, PlayerInput(upgrade=True, take="mop"))
    assert decode(encode(sent)) == sent
    merged = merge_inputs(sent, Input(4, PlayerInput())).input
    assert merged.upgrade and merged.take == "mop"
    with pytest.raises(ProtocolError):
        input_from_dict({"take": 3})


# -- what you see ------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(LEVELS))
def test_whats_offered_fits_the_view(name: str) -> None:
    for level in range(1, MAX_LEVEL + 1):
        you = PlayerState(1, "a", 0, 0, 0, weapons=name, weapon=name, tokens=10)
        you.levels = {name: level}
        up = Upgrading("U")
        up.update(0.0, True, you)
        px = np.zeros((320, 168), np.uint8)
        draw_offer(px, up.lines(0.0, you))
        assert px.any() and not px[:2].any() and not px[-2:].any()


def test_the_bar_shows_how_many_and_youre_told_once() -> None:
    def drawn(tokens: int) -> bytes:
        px = np.zeros((320, 32), np.uint8)
        StatusBar().draw(px, PlayerState(1, "ann", 0, 0, 0, tokens=tokens), ())
        return px.tobytes()

    assert len({drawn(n) for n in (0, 1, 2, 10)}) == 4
    tips, floor = Tips("Q"), parse_map(floor_map_text("1"))
    you = PlayerState(1, "ann", 0, 0, 0, tokens=1)
    assert "U: UPGRADE THE WEAPON IN YOUR HAND" in tips.update(floor, you, True)
    assert not tips.update(floor, you, True)


def test_youre_told_of_a_contract_on_the_floor_till_its_found() -> None:
    from tests.test_runs import CONTRACT_ROOM

    session = LocalSession(CONTRACT_ROOM, "ann")
    assert session.contract()
    said = Tips("Q").update(session.game_map, session.you(), True, session.contract())
    assert said == ["FIND THE TEMP'S CONTRACT ON THIS FLOOR FOR MORE LIVES"]
    session.player.x = 4.5
    for _ in range(3):
        session.update(1 / 60, PlayerInput())
    assert not session.contract() and session.lives() == 4
