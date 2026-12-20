"""A server's password and its flood limits: shared/password.py,
server/limits.py, and both through the server's TCP transport."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest

from ok_doomer.bot.client import BotRejected, Link, run_bot
from ok_doomer.client.network import Connection, JoinFailed, PasswordNeeded, WrongPassword
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.server.limits import Bucket, Doorman, Quiet
from ok_doomer.server.net import TcpServer
from ok_doomer.shared.password import check, derive, new_nonce, new_salt, proof
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.protocol import (
    PROTOCOL_VERSION,
    WRONG_PASSWORD,
    Answer,
    Bye,
    Challenge,
    Hello,
    Input,
    Message,
    Reject,
    Welcome,
    encode,
)
from tests.test_server_net import ROOM

HELLO = Hello(PROTOCOL_VERSION, "ann")


# -- the password itself ---------------------------------------------------


def test_a_proof_checks_only_with_the_same_password_salt_and_nonce() -> None:
    salt, nonce = new_salt(), new_nonce()
    key = derive("hunter2", salt)
    answer = proof(key, nonce)
    assert check(key, nonce, answer)
    assert not check(derive("hunter3", salt), nonce, answer)  # another password
    assert not check(derive("hunter2", new_salt()), nonce, answer)  # another run's salt
    assert not check(key, new_nonce(), answer)  # another connection's: no replaying
    assert not check(key, nonce, "")
    assert not check(key, nonce, "é" * 64)  # not ASCII: no, rather than an error
    assert "hunter2" not in answer and len(answer) == 64


def test_the_game_server_challenges_only_with_a_password() -> None:
    assert GameServer(ServerConfig(), map_text=ROOM).greet(HELLO) is None
    game = GameServer(ServerConfig(password="pw"), map_text=ROOM)
    other = game.greet(Hello(PROTOCOL_VERSION - 1, "old"))
    assert isinstance(other, Reject) and "version" in other.reason  # said before any challenge
    challenge = game.greet(HELLO)
    assert isinstance(challenge, Challenge) and challenge.salt == game.salt
    assert challenge != game.greet(HELLO)  # a nonce for each


def test_the_game_server_lets_in_only_the_right_answer() -> None:
    game = GameServer(ServerConfig(password="pw"), map_text=ROOM)
    challenge = game.greet(HELLO)
    assert isinstance(challenge, Challenge)
    right = Answer(proof(derive("pw", challenge.salt), challenge.nonce))
    wrong = Answer(proof(derive("pq", challenge.salt), challenge.nonce))
    assert game.join(HELLO) == Reject(WRONG_PASSWORD)  # no answer at all
    assert game.join(HELLO, challenge, wrong) == Reject(WRONG_PASSWORD)
    assert not game.clients
    assert isinstance(game.join(HELLO, challenge, right), Welcome)


# -- the limits, by the clock ---------------------------------------------


def test_a_bucket_takes_its_rate_drops_a_burst_over_and_calls_more_a_flood() -> None:
    bucket = Bucket(rate=10, burst=5, now=0.0)
    assert [bucket.take(0.0) for _ in range(5)] == ["take"] * 5  # the burst
    assert [bucket.take(0.0) for _ in range(5)] == ["drop"] * 5  # past it: dropped
    assert bucket.take(0.0) == "flood"  # a second burst over: a flood
    honest = Bucket(rate=10, burst=5, now=0.0)
    assert all(honest.take(t / 10) == "take" for t in range(1000))  # its rate, for ever
    hasty = Bucket(rate=10, burst=5, now=0.0)
    verdicts = [hasty.take(t / 15) for t in range(22)]  # 1.5x the rate, 1.5 s
    assert "drop" in verdicts and "flood" not in verdicts  # dropped, not yet thrown out


def test_the_doorman_counts_connections_by_address_and_handshakes() -> None:
    door = Doorman(ServerConfig(per_address=2, max_pending=3))
    assert door.admit("a") is None and door.admit("a") is None
    assert "too many connections from your address" in (door.admit("a") or "")
    assert door.admit("b") is None
    assert "too many joining" in (door.admit("c") or "")  # 3 handshaking already
    door.joined()  # one's in
    assert door.admit("c") is None
    door.closed("a", handshaking=True)  # one gave up
    assert door.admit("a") is None  # room again
    for address, handshaking in (("a", False), ("a", True), ("b", True), ("c", True)):
        door.closed(address, handshaking)
    assert not door.open and door.pending == 0


def test_wrong_passwords_lock_an_address_out_until_the_oldest_ages() -> None:
    door = Doorman(ServerConfig(wrong_passwords=3, wrong_password_window_seconds=60))
    for t in (0.0, 10.0):
        door.wrong_password("a", t)
    assert door.locked_for("a", 11.0) == 0.0  # two: may try again
    door.wrong_password("a", 20.0)
    assert door.locked_for("a", 21.0) == pytest.approx(39.0)  # until the first's 60 s old
    assert door.locked_for("b", 21.0) == 0.0  # only that address
    assert door.locked_for("a", 60.0) == 0.0 and door.wrong == {"a": door.wrong["a"]}
    assert door.locked_for("a", 200.0) == 0.0 and not door.wrong  # forgotten


def test_quiet_logs_each_refusal_once_a_minute() -> None:
    quiet = Quiet(60.0)
    assert quiet.first("a", "flood", 0.0)
    assert not quiet.first("a", "flood", 30.0)
    assert quiet.first("b", "flood", 30.0) and quiet.first("a", "slow", 30.0)
    assert quiet.first("a", "flood", 61.0)


# -- through the network --------------------------------------------------


@asynccontextmanager
async def _serving(**config: object) -> AsyncIterator[TcpServer]:
    server = TcpServer(GameServer(ServerConfig(**config), map_text=ROOM))  # type: ignore[arg-type]
    await server.start("127.0.0.1", 0)
    try:
        yield server
    finally:
        await server.close()


def _run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 20.0))


async def _hello(server: TcpServer, password: str | None) -> tuple[Link, Message | None]:
    link = await Link.open("127.0.0.1", server.port)
    return link, await asyncio.wait_for(link.hello(HELLO, password), 5.0)


async def _drain(link: Link) -> Message | None:
    """Messages until the server hangs up: the last."""
    last = None
    while (message := await asyncio.wait_for(link.receive(), 5.0)) is not None:
        last = message
    return last


def test_joining_a_server_with_a_password() -> None:
    async def test() -> None:
        async with _serving(password="open sesame") as server:
            assert server.describe().password
            link, answer = await _hello(server, None)
            assert isinstance(answer, Challenge)  # no password given: asked for one
            await link.close()
            link, answer = await _hello(server, "open says me")
            assert answer == Reject(WRONG_PASSWORD)
            await link.close()
            link, answer = await _hello(server, "open sesame")
            assert isinstance(answer, Welcome) and list(server.game.clients) == [answer.player_id]
            await link.close()
        async with _serving() as server:
            assert not server.describe().password
            link, answer = await _hello(server, "not needed")  # one given anyway: fine
            assert isinstance(answer, Welcome)
            await link.close()

    _run(test)


def test_the_game_and_bots_join_with_a_password_or_say_why_not() -> None:
    async def test() -> None:
        async with _serving(password="pw") as server:

            def join(password: str | None) -> Connection:
                return Connection.join("127.0.0.1", server.port, "ann", password)

            with pytest.raises(PasswordNeeded):
                await asyncio.to_thread(join, None)
            with pytest.raises(WrongPassword):
                await asyncio.to_thread(join, "pq")
            connection = await asyncio.to_thread(join, "pw")
            connection.close()
            mirror = await run_bot("127.0.0.1", server.port, "bot", seconds=0.2, password="pw")
            assert mirror.player_id > 0
            with pytest.raises(BotRejected, match="needs a password"):
                await run_bot("127.0.0.1", server.port, "bot", seconds=0.2)

    _run(test)


def test_too_many_wrong_passwords_and_an_address_waits() -> None:
    async def test() -> None:
        async with _serving(password="pw", wrong_passwords=3) as server:
            for _ in range(3):
                link, answer = await _hello(server, "guess")
                assert answer == Reject(WRONG_PASSWORD)
                await link.close()
            link, answer = await _hello(server, "pw")  # right, but too late
            assert isinstance(answer, Reject) and "too many wrong passwords" in answer.reason
            await link.close()

    _run(test)


def test_the_handshake_time_covers_the_answer() -> None:
    async def test() -> None:
        async with _serving(password="pw", handshake_seconds=0.3) as server:
            link = await Link.open("127.0.0.1", server.port)
            link.writer.write(encode(HELLO))
            challenge = await asyncio.wait_for(link.receive(), 5.0)
            assert isinstance(challenge, Challenge)
            assert await asyncio.wait_for(link.receive(), 5.0) is None  # no answer: hung up
            await link.close()
            assert server.doorman.pending == 0 and not server.doorman.open

    _run(test)


def test_connections_from_one_address_are_capped() -> None:
    async def test() -> None:
        async with _serving(per_address=2) as server:
            links = [await Link.open("127.0.0.1", server.port) for _ in range(2)]
            await asyncio.sleep(0.1)  # (both seen by the server)
            extra = await Link.open("127.0.0.1", server.port)
            refused = await asyncio.wait_for(extra.receive(), 5.0)
            assert isinstance(refused, Reject) and "too many connections" in refused.reason
            await extra.close()
            for link in links:
                await link.close()
            await asyncio.sleep(0.1)
            link, answer = await _hello(server, None)  # closed: room again
            assert isinstance(answer, Welcome)
            await link.close()

    _run(test)


def test_handshakes_at_once_are_capped() -> None:
    async def test() -> None:
        async with _serving(max_pending=2, per_address=10) as server:
            waiting = [await Link.open("127.0.0.1", server.port) for _ in range(2)]
            await asyncio.sleep(0.1)  # (silent: still handshaking)
            extra = await Link.open("127.0.0.1", server.port)
            refused = await asyncio.wait_for(extra.receive(), 5.0)
            assert isinstance(refused, Reject) and "too many joining" in refused.reason
            for link in [*waiting, extra]:
                await link.close()

    _run(test)


def test_a_client_flooding_messages_is_disconnected() -> None:
    async def test() -> None:
        async with _serving(messages_per_second=60, message_burst=30) as server:
            link, welcome = await _hello(server, None)
            assert isinstance(welcome, Welcome)
            # 200 at once: far past a burst
            link.send_line(b"".join(encode(Input(seq, PlayerInput())) for seq in range(1, 201)))
            bye = await _drain(link)
            assert isinstance(bye, Bye) and "flooding" in bye.reason
            assert not server.game.clients
            await link.close()

    _run(test)


def test_a_burst_over_the_rate_is_dropped_not_disconnected() -> None:
    async def test() -> None:
        async with _serving(messages_per_second=60, message_burst=30) as server:
            link, welcome = await _hello(server, None)
            assert isinstance(welcome, Welcome)
            pid = welcome.player_id
            link.send_line(b"".join(encode(Input(seq, PlayerInput())) for seq in range(1, 51)))
            await asyncio.sleep(0.2)
            client = server.game.clients[pid]  # still in
            assert client.newest == 30  # the burst's 30 taken, the rest dropped
            await link.close()

    _run(test)


def test_a_client_line_past_the_limit_ends_it() -> None:
    async def test() -> None:
        async with _serving(max_line=1000) as server:
            link, welcome = await _hello(server, None)
            assert isinstance(welcome, Welcome)
            link.send_line(b'{"type":"say","text":"' + b"a" * 2000 + b'"}\n')
            bye = await _drain(link)
            assert isinstance(bye, Bye) and "line too long" in bye.reason
            await link.close()
        async with _serving(max_line=1000) as server:  # and before joining, a long hello
            link = await Link.open("127.0.0.1", server.port)
            link.writer.write(b'{"type":"hello","name":"' + b"a" * 2000 + b'"}\n')
            assert await asyncio.wait_for(link.receive(), 5.0) is None
            await link.close()

    _run(test)


def test_refusals_are_logged_once_a_minute(caplog: pytest.LogCaptureFixture) -> None:
    async def test() -> None:
        async with _serving(password="pw", wrong_passwords=100) as server:
            for _ in range(5):
                link, _ = await _hello(server, "guess")
                await link.close()

    with caplog.at_level(logging.WARNING, "ok_doomer.server.net"):
        _run(test)
    refusals = [r for r in caplog.records if WRONG_PASSWORD in r.getMessage()]
    assert len(refusals) == 1


def test_a_join_failing_on_a_password_is_a_join_failure() -> None:
    assert issubclass(PasswordNeeded, JoinFailed) and issubclass(WrongPassword, JoinFailed)


def test_hanging_up_mid_handshake_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    """A game checking the server's up, a client with no password to give:
    they hang up. Nothing wrong."""

    async def test() -> None:
        async with _serving(password="pw") as server:
            link = await Link.open("127.0.0.1", server.port)
            await link.close()  # before a Hello
            link, answer = await _hello(server, None)  # before an Answer
            assert isinstance(answer, Challenge)
            await link.close()
            await asyncio.sleep(0.1)
            assert server.doorman.pending == 0 and not server.doorman.open

    with caplog.at_level(logging.WARNING, "ok_doomer.server.net"):
        _run(test)
    assert not [r for r in caplog.records if "refused" in r.getMessage()]
