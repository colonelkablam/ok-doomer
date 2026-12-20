"""A bot's connection: join, keep a WorldMirror in step, and send one input
a tick from its brain, until told to stop or the server says goodbye."""

import asyncio
import contextlib
import logging
import random
import socket
from collections.abc import Callable

from ok_doomer.bot.brain import Wanderer
from ok_doomer.shared.bots import Fighter
from ok_doomer.shared.mirror import WorldMirror
from ok_doomer.shared.modes import DEATHMATCH
from ok_doomer.shared.password import derive, proof
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import (
    MAX_LINE,
    PROTOCOL_VERSION,
    Answer,
    Bye,
    Challenge,
    Deflater,
    Hello,
    Inflater,
    Message,
    Reject,
    Welcome,
    decode,
    encode,
)
from ok_doomer.shared.world import World

log = logging.getLogger(__name__)


class BotRejected(Exception):
    pass


READ_CHUNK = 1 << 16  # bytes read at a time


class Link:
    """An asyncio connection to a server: the handshake as plain lines,
    then compressed both ways (shared/protocol.py). The bot's, and the
    tests' that talk to a server."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader, self.writer = reader, writer
        self._deflater: Deflater | None = None  # None: still handshaking (plain)
        self._inflater = Inflater()
        self._ready: list[bytes] = []  # lines inflated, not yet taken

    @classmethod
    async def open(cls, host: str, port: int) -> "Link":
        reader, writer = await asyncio.open_connection(host, port, limit=MAX_LINE + 1)
        sock = writer.get_extra_info("socket")
        if sock is not None:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return cls(reader, writer)

    async def hello(self, hello: Hello, password: str | None = None) -> Message | None:
        """Send the Hello (and answer a challenge with `password`, if the
        server has one); the answer (a Welcome, after which it's all
        compressed, or a Reject; a Challenge, given no password), or None
        if the server hung up."""
        self.writer.write(encode(hello))
        line = await self.reader.readline()
        if not line:
            return None
        answer = decode(line)
        if isinstance(answer, Challenge) and password is not None:
            key = await asyncio.to_thread(derive, password, answer.salt)  # (~50 ms)
            self.writer.write(encode(Answer(proof(key, answer.nonce))))
            line = await self.reader.readline()
            if not line:
                return None
            answer = decode(line)
        if isinstance(answer, Welcome):
            self._deflater = Deflater()
        return answer

    def send(self, message: Message) -> None:
        self.send_line(encode(message))

    def send_line(self, line: bytes) -> None:
        """A line as it is (a test's malformed one), compressed once joined."""
        self.writer.write(self._deflater.pack(line) if self._deflater else line)

    async def receive(self) -> Message | None:
        """The next message; None once the server's hung up."""
        while not self._ready:
            if self._deflater is None:  # not joined: plain lines (a Reject's after)
                line = await self.reader.readline()
                return decode(line) if line else None
            data = await self.reader.read(READ_CHUNK)
            if not data:
                return None
            self._ready += self._inflater.feed(data)
        return decode(self._ready.pop(0))

    async def close(self) -> None:
        self.writer.close()
        with contextlib.suppress(ConnectionError):
            await self.writer.wait_closed()


async def run_bot(
    host: str,
    port: int,
    name: str = "bot",
    seed: int = 0,
    seconds: float | None = None,
    password: str | None = None,
) -> WorldMirror:
    """Play until `seconds` have passed (None: until the server hangs up);
    the bot's mirror of the world, as it ended."""
    link = await Link.open(host, port)
    try:
        welcome = await link.hello(Hello(PROTOCOL_VERSION, name), password)
        if isinstance(welcome, Challenge):
            raise BotRejected("the server needs a password (--password, or OK_DOOMER_PASSWORD)")
        if isinstance(welcome, Reject):
            raise BotRejected(welcome.reason)
        if not isinstance(welcome, Welcome):
            raise BotRejected(f"expected welcome, got {welcome and welcome.TYPE}")
        mirror = WorldMirror.from_welcome(welcome)
        log.info("%s joined as player %d", name, mirror.player_id)
        listening = asyncio.create_task(_listen(link, mirror))
        try:
            # Deathmatch: it fights (shared/bots.py); the campaign: it wanders.
            rng = random.Random(seed)
            wanderer = Wanderer(rng)

            def wander(_world: World, me: PlayerState) -> PlayerInput:
                return wanderer.think(me)

            brain: Brain = Fighter(rng).think if mirror.mode == DEATHMATCH.name else wander
            await _play(link, mirror, brain, seconds, listening)
        finally:
            listening.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listening
        if mirror.bye is None:
            with contextlib.suppress(ConnectionError):
                link.send(Bye("bot done"))
                await link.writer.drain()
        return mirror
    finally:
        await link.close()


# What a bot does each tick: the world (its mirror) and itself -> its input.
Brain = Callable[[World, PlayerState], PlayerInput]


async def _listen(link: Link, mirror: WorldMirror) -> None:
    while mirror.bye is None and (message := await link.receive()) is not None:
        mirror.handle(message)


async def _play(
    link: Link,
    mirror: WorldMirror,
    brain: "Brain",
    seconds: float | None,
    listening: "asyncio.Task[None]",
) -> None:
    loop = asyncio.get_running_loop()
    dt = mirror.config.dt
    start = due = loop.time()
    while not listening.done() and (seconds is None or loop.time() - start < seconds):
        me = mirror.player
        if me is not None:  # in the world (after the first update)
            link.send(mirror.next_input(brain(mirror.world, me)))
            await link.writer.drain()
        due += dt
        await asyncio.sleep(max(0.0, due - loop.time()))
