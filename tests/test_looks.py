"""Player looks (shared/looks.py, client/people.py, sprites.py, looks.py):
a few bytes on the wire, sprites baked for each look met; pain and death
poses."""

import random
import time

from ok_doomer.client.local import LocalSession
from ok_doomer.client.looks import LookSprites
from ok_doomer.client.sprites import (
    PLAYER_DEAD,
    PLAYER_FALL,
    PLAYER_PAIN,
    PLAYER_SPRITE,
    SPRITES,
    look_name,
)
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.looks import DEFAULT, OPTIONS, Look, parse, random_look
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.protocol import PROTOCOL_VERSION, Hello, Welcome, decode, encode

PINK = "2.long.fair.pale.pink.grey"


def test_a_look_is_a_short_code_both_ways() -> None:
    look = parse(PINK)
    assert (look.body, look.hair, look.top) == ("2", "long", "pink")
    assert look.code == PINK and parse(look.code) == look
    assert DEFAULT.code == "1.quiff.dark.light.white.navy"


def test_anything_unknown_reads_as_the_first_choice() -> None:
    look = parse("9.mohican.dark")
    assert look.body == "1" and look.hair == "quiff" and look.top == "white"
    assert parse("") == DEFAULT


def test_changing_a_choice_goes_round_its_list() -> None:
    hair = OPTIONS["hair"]
    assert DEFAULT.changed("hair", 1).hair == hair[1]
    assert DEFAULT.changed("hair", -1).hair == hair[-1]
    assert DEFAULT.changed("hair", len(hair)) == DEFAULT


def test_random_looks_are_real_looks() -> None:
    rng = random.Random(1)
    looks = {random_look(rng).code for _ in range(20)}
    assert len(looks) > 10 and all(parse(c).code == c for c in looks)


def test_the_hello_carries_your_look_and_the_server_gives_it_your_player() -> None:
    hello = Hello(PROTOCOL_VERSION, "ann", PINK)
    assert decode(encode(hello)) == hello
    server = GameServer(ServerConfig(mode="deathmatch"))
    welcome = server.join(hello)
    assert isinstance(welcome, Welcome)
    assert server.world.players[welcome.player_id].look == PINK


def test_an_old_hello_without_a_look_is_still_read() -> None:
    old = b'{"type": "hello", "version": 7, "name": "ann"}\n'
    assert decode(old) == Hello(7, "ann", "")


def test_bots_look_like_all_sorts() -> None:
    server = GameServer(ServerConfig(mode="deathmatch", bots=5), seed=3)
    looks = {p.look for p in server.world.players.values()}
    assert len(looks) >= 4 and all(parse(c).code == c for c in looks)


def test_a_look_is_baked_once_met_the_default_meanwhile() -> None:
    sprites = LookSprites()
    first = sprites.name(PLAYER_SPRITE, PINK)
    assert first == PLAYER_SPRITE  # not baked yet: the default
    deadline = time.monotonic() + 30
    while PINK not in sprites.ready and time.monotonic() < deadline:
        time.sleep(0.05)
    assert sprites.name(PLAYER_SPRITE, PINK) == look_name(PLAYER_SPRITE, PINK)
    assert look_name(PLAYER_PAIN, PINK) in SPRITES and look_name(PLAYER_DEAD, PINK) in SPRITES
    assert sprites.name(PLAYER_SPRITE, DEFAULT.code) == PLAYER_SPRITE


def test_the_dead_lie_where_they_fell_the_hurt_are_drawn_in_pain() -> None:
    session = LocalSession(arena_map_text(), "ann", "deathmatch", bots=1)
    for _ in range(10):
        session.update(1 / 60, PlayerInput())
    (bot,) = [p for p in session.mirror.world.players.values() if p.id != session.me()]
    bot.respawn_at = 10_000  # dead (as the client sees it), long since
    names = [s.name for s in session.sprites()]
    assert any(n.startswith(PLAYER_DEAD) for n in names)
    config = session.mirror.config
    delay = round(config.combat.respawn_seconds * config.tick_rate)
    bot.respawn_at = session.mirror.world.tick + delay  # died this tick: falling
    names = [s.name for s in session.sprites()]
    assert any(n.startswith(PLAYER_FALL[0]) for n in names)
    bot.respawn_at = -1
    session._hurt_at[bot.id] = session._clock  # as if a Hurt just came for them
    for _ in range(3):  # (they're drawn from their history: a few updates in)
        session.update(1 / 60, PlayerInput())
        session._hurt_at[bot.id] = session._clock
    names = [s.name for s in session.sprites()]
    assert any(n.startswith(PLAYER_PAIN) for n in names)


def test_every_look_bakes() -> None:
    from ok_doomer.client import people

    for name, choices in OPTIONS.items():
        for choice in choices:
            look = Look(**{name: choice})
            assert (people.office_worker(people.PAIN, look).ramp >= 0).sum() > 300
            assert (people.lying(look).ramp >= 0).sum() > 300


def test_a_hurt_event_marks_who_to_draw_in_pain() -> None:
    from ok_doomer.shared.events import Hurt

    session = LocalSession(arena_map_text(), "ann", "deathmatch", bots=1)
    (bot,) = [p for p in session.server.world.players.values() if p.id != session.me()]
    session.server.world.events.append(Hurt(session.server.world.tick, bot.id, 10, 0, 0, 90))
    session.update(1 / 60, PlayerInput())
    assert bot.id in session._hurt_at


def test_limbs_swung_out_reach_further_to_the_sides() -> None:
    from ok_doomer.client import people

    def width(stance: people.Stance) -> int:
        ys = (people.office_worker(stance).ramp >= 0).any(axis=(0, 2)).nonzero()[0]
        return int(ys[-1] - ys[0])

    out = people.Stance(people.Leg(out=20), people.Leg(out=20), arms_out=60)
    assert width(out) > width(people.STAND) + 10
