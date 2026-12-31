"""The TCP transport: asyncio, one JSON line per message (shared/protocol.py).

Everything runs on one asyncio thread, so the GameServer is never touched
by two things at once: connections call into it as lines arrive, and the
tick loop calls `tick()` at the tick rate and writes what it returns.

Per connection: TCP_NODELAY (send small packets at once, rather than
Nagle's algorithm holding them back to batch), the handshake (the Hello,
and with a password the Answer to a Challenge) within the config's
`handshake_seconds` or it's dropped, anything that won't decode ends it
(a Bye saying why), and a client so far behind that its unsent data
passes MAX_BUFFERED is dropped rather than buffered without end. The
flood limits (server/limits.py): connections per address and handshaking
at once, wrong passwords per address, a client's lines `max_line` long
and its messages a second. After the
Welcome, each way is a zlib stream (shared/protocol.py: Deflater,
Inflater): a tick's messages to a client are packed together, so the
tick's shared JSON is encoded once and compressed once per client.
"""

import asyncio
import contextlib
import logging
import math
import socket

from ok_doomer.server.discovery import new_server_id, server_name, start_responder
from ok_doomer.server.game import GameServer
from ok_doomer.server.limits import Bucket, Doorman, Quiet
from ok_doomer.shared.building import floor_name
from ok_doomer.shared.protocol import (
    PROTOCOL_VERSION,
    WRONG_PASSWORD,
    Answer,
    Bye,
    Challenge,
    Deflater,
    Encoder,
    GameInfo,
    Hello,
    Inflater,
    Message,
    ProtocolError,
    Reject,
    Welcome,
    decode,
    encode,
)

log = logging.getLogger(__name__)
SHUTTING_DOWN = "the server's shutting down"  # the Bye everyone gets as it stops

MAX_BUFFERED = 1 << 20  # bytes waiting to go to one client
MAX_BEHIND = 8  # ticks: further behind than this (a stall), skip ahead
READ_CHUNK = 1 << 16  # bytes read from a connection at a time


class TcpServer:
    def __init__(self, game: GameServer) -> None:
        self.game = game
        self.server_id = new_server_id()
        self._discovery: asyncio.DatagramTransport | None = None
        self.writers: dict[int, asyncio.StreamWriter] = {}
        self.deflaters: dict[int, Deflater] = {}  # each joined client's stream to it
        self._server: asyncio.Server | None = None
        self._ticker: asyncio.Task[None] | None = None
        self.doorman = Doorman(game.config)
        self.quiet = Quiet()

    @property
    def port(self) -> int:
        """The port it's listening on (useful when started on port 0)."""
        assert self._server is not None
        port: int = self._server.sockets[0].getsockname()[1]
        return port

    async def start(self, host: str, port: int, discovery_port: int | None = None) -> None:
        """Listen for players on TCP `port`; and, given `discovery_port`,
        answer those looking for games on the LAN (server/discovery.py)."""
        limit = self.game.config.max_line + 1  # (the handshake's lines; then the Inflater's)
        self._server = await asyncio.start_server(self._connection, host, port, limit=limit)
        self._ticker = asyncio.create_task(self._tick_loop())
        log.info("listening on %s:%d", host, self.port)
        if discovery_port is not None:
            try:
                self._discovery, _ = await start_responder(self.describe, host, discovery_port)
            except OSError as e:  # taken (another server on this machine): play on, unfound
                log.warning("can't answer those looking for games (UDP %d): %s", discovery_port, e)

    @property
    def discovery_port(self) -> int | None:
        if self._discovery is None:
            return None
        port: int = self._discovery.get_extra_info("sockname")[1]
        return port

    def describe(self) -> GameInfo:
        """The game as it is now, for those looking for one."""
        world = self.game.world
        return GameInfo(
            PROTOCOL_VERSION,
            self.server_id,
            server_name(self.game.config.name),
            floor_name(world.map.storey),
            world.map.name,
            world.mode,
            len(self.game.clients),
            self.game.config.max_players,
            self.port,
            self.game.has_password,
            bool(self.game.team),
        )

    async def close(self, reason: str = SHUTTING_DOWN) -> None:
        if self._discovery is not None:
            self._discovery.close()
        if self._ticker is not None:
            self._ticker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._ticker
        for pid in list(self.writers):
            self._send(pid, [Bye(reason)])
            self._drop(pid, reason)
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def serve_forever(self) -> None:
        assert self._ticker is not None
        await self._ticker

    # -- connections --------------------------------------------------------

    async def _connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        sock = writer.get_extra_info("socket")
        if sock is not None:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        peer = writer.get_extra_info("peername")
        address = str(peer[0]) if peer else "?"
        refused = self.doorman.admit(address)
        if refused is not None:
            self._refuse(address, refused)
            with contextlib.suppress(ConnectionError):
                writer.write(encode(Reject(refused)))
            writer.close()
            return
        pid: int | None = None
        handshaking = True
        try:
            async with asyncio.timeout(self.game.config.handshake_seconds):
                answer = await self._handshake(address, reader, writer)
            self.doorman.joined()
            handshaking = False
            writer.write(encode(answer))
            if isinstance(answer, Reject):
                self._refuse(address, answer.reason)
                await writer.drain()
                return
            pid = answer.player_id
            self.writers[pid] = writer
            self.deflaters[pid] = Deflater()  # from here on, compressed both ways
            await self._listen(pid, reader)
        except ProtocolError as e:
            self._refuse(address, "protocol error", str(e))
            bye = encode(Bye(f"protocol error: {e}"))
            deflater = self.deflaters.get(pid) if pid is not None else None
            with contextlib.suppress(ConnectionError):
                writer.write(deflater.pack(bye) if deflater else bye)
        except (TimeoutError, asyncio.LimitOverrunError, ValueError) as e:
            self._refuse(address, "slow handshake, or a line too long", repr(e))
        except ConnectionError:
            pass
        finally:
            self.doorman.closed(address, handshaking)
            if pid is not None:
                self._drop(pid, "disconnected")
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()

    async def _handshake(
        self, address: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> Welcome | Reject:
        """The Hello, and with a password the Challenge and its Answer: the
        game's Welcome or Reject (not yet sent)."""
        hello = decode(await _line(reader))
        if not isinstance(hello, Hello):
            raise ProtocolError(f"expected hello, got {hello.TYPE}")
        greeting = self.game.greet(hello)
        if isinstance(greeting, Reject):
            return greeting
        if not isinstance(greeting, Challenge):
            return self.game.join(hello)
        loop = asyncio.get_running_loop()
        wait = self.doorman.locked_for(address, loop.time())
        if wait > 0:
            return Reject(f"too many wrong passwords: try again in {math.ceil(wait)} s")
        writer.write(encode(greeting))
        answer = decode(await _line(reader))
        if not isinstance(answer, Answer):
            raise ProtocolError(f"expected answer, got {answer.TYPE}")
        joined = self.game.join(hello, greeting, answer)
        if isinstance(joined, Reject) and joined.reason == WRONG_PASSWORD:
            self.doorman.wrong_password(address, loop.time())
        return joined

    async def _listen(self, pid: int, reader: asyncio.StreamReader) -> None:
        """A joined client's messages, until they go: at most so many a
        second (server/limits.py: Bucket), each at most `max_line` long."""
        config = self.game.config
        loop = asyncio.get_running_loop()
        bucket = Bucket(config.messages_per_second, config.message_burst, loop.time())
        inflater = Inflater(config.max_line)
        while data := await reader.read(READ_CHUNK):
            for line in inflater.feed(data):
                verdict = bucket.take(loop.time())
                if verdict == "flood":
                    raise ProtocolError(
                        f"flooding (over {config.messages_per_second:.0f} messages a second)"
                    )
                if verdict == "drop":
                    continue  # past the rate: a stall's backlog, or worse
                self.game.receive(pid, decode(line))
                if pid not in self.game.clients:  # they said bye
                    return

    def _refuse(self, address: str, reason: str, detail: str = "") -> None:
        """A connection refused or dropped: logged, once a minute for each
        address and reason."""
        if self.quiet.first(address, reason, asyncio.get_running_loop().time()):
            said = f"{reason}: {detail}" if detail else reason
            log.warning("%s refused: %s (logged once a minute, however often)", address, said)

    def _drop(self, pid: int, reason: str) -> None:
        self.game.leave(pid, reason)
        self.deflaters.pop(pid, None)
        writer = self.writers.pop(pid, None)
        if writer is not None:
            writer.close()

    def _send(self, pid: int, messages: list[Message], encoder: Encoder | None = None) -> None:
        writer = self.writers.get(pid)
        deflater = self.deflaters.get(pid)
        if writer is None or deflater is None or writer.is_closing():
            return
        encoder = encoder or Encoder()
        writer.write(deflater.pack(b"".join(encoder.encode(m) for m in messages)))
        if writer.transport.get_write_buffer_size() > MAX_BUFFERED:
            log.warning("player %d can't keep up; dropped", pid)
            self._drop(pid, "too far behind")

    # -- ticks --------------------------------------------------------------

    async def _tick_loop(self) -> None:
        """Tick at the tick rate, by the loop's monotonic clock: each tick is
        due a fixed `dt` after the last, so timing doesn't drift."""
        loop = asyncio.get_running_loop()
        dt = self.game.config.sim.dt
        due = loop.time()
        while True:
            out = self.game.tick()
            encoder = Encoder()  # the tick's snapshot encoded once, for everyone
            for pid, messages in out.items():
                self._send(pid, messages, encoder)
                if any(isinstance(m, Bye) for m in messages):  # timed out
                    self._drop(pid, "timed out")
            for pid in [p for p in self.writers if p not in self.game.clients]:
                self._drop(pid, "reconnected")  # back on a new connection: close the old
            due += dt
            behind = loop.time() - due
            if behind > MAX_BEHIND * dt:
                log.warning("%.0f ms behind; skipping ahead", behind * 1000)
                due = loop.time()
            await asyncio.sleep(max(0.0, due - loop.time()))


async def _line(reader: asyncio.StreamReader) -> bytes:
    """A handshake's line; ConnectionError if they hung up first (a game
    seeing if the server's up, a client with no password to give: not a
    protocol error to log)."""
    line = await reader.readline()
    if not line:
        raise ConnectionResetError("hung up before a whole line")
    return line
