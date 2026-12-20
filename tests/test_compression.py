"""Compressed after the handshake (shared/protocol.py: Deflater, Inflater):
lines through zlib arrive whole however the bytes are split, a bomb or
garbage is refused, and the game client and the server both speak it."""

import socket
import threading
import time
import zlib

import pytest

from ok_doomer.client.network import Connection, HandshakeLines
from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.protocol import (
    MAX_LINE,
    PROTOCOL_VERSION,
    Deflater,
    Encoder,
    Hello,
    Inflater,
    ProtocolError,
    Update,
    Welcome,
    decode,
    encode,
)
from tests.test_snapshot import OFFICE


def test_lines_come_out_whole_however_the_bytes_are_split() -> None:
    lines = [b'{"a":1}\n', b"x" * 5000 + b"\n", b"\n", b"last\n"]
    deflater = Deflater()
    blob = deflater.pack(lines[0] + lines[1]) + deflater.pack(lines[2]) + deflater.pack(lines[3])
    for size in (1, 7, 100, len(blob)):
        inflater = Inflater()
        out: list[bytes] = []
        for i in range(0, len(blob), size):
            out += inflater.feed(blob[i : i + size])
        assert out == lines


def test_each_pack_is_whole_on_its_own() -> None:
    """Flushed each time: what's sent so far inflates to every line sent,
    nothing held back for the next."""
    deflater, inflater = Deflater(), Inflater()
    for n in range(5):
        line = encode(Hello(PROTOCOL_VERSION, f"p{n}"))
        assert inflater.feed(deflater.pack(line)) == [line]


def test_a_zlib_bomb_is_refused_not_inflated() -> None:
    """A few KB that inflate to 100 MB with no line break: refused once a
    line passes MAX_LINE, not held."""
    bomb = zlib.compress(b"a" * (100 * MAX_LINE))
    assert len(bomb) < 200_000
    with pytest.raises(ProtocolError, match="too long"):
        Inflater().feed(bomb)


def test_garbage_is_a_protocol_error() -> None:
    with pytest.raises(ProtocolError, match="zlib"):
        Inflater().feed(b'{"type": "input", "seq": 1}\n')


def test_a_stream_that_ends_is_a_protocol_error() -> None:
    with pytest.raises(ProtocolError, match="ended"):
        Inflater().feed(zlib.compress(b"done\n"))


def test_updates_compress_several_times_over() -> None:
    """The ground floor in co-op, 4 players walking: each tick's update
    through one stream, as a client gets them."""
    from ok_doomer.shared.player import PlayerInput
    from ok_doomer.shared.protocol import Input

    server = GameServer(ServerConfig(mode="coop"), map_text=OFFICE)
    ids = []
    for n in range(4):
        welcome = server.join(Hello(PROTOCOL_VERSION, f"p{n}"))
        assert isinstance(welcome, Welcome)
        ids.append(welcome.player_id)
    deflater = Deflater()
    raw = packed = 0
    for t in range(1, 240):
        for pid in ids:
            server.receive(pid, Input(t, PlayerInput(forward=1.0, angle=t * 0.02 + pid)))
        line = Encoder().encode(server.tick()[ids[0]][-1])
        if t > 60:
            raw += len(line)
            packed += len(deflater.pack(line))
    assert packed * 3 < raw


def test_the_first_update_in_the_welcomes_packet_isnt_lost() -> None:
    """The Welcome and the first compressed update in one packet: what was
    read past the Welcome is the update's start, and the connection's
    reader goes on from it (dropping it would lose the update)."""
    server = GameServer(ServerConfig(mode="coop"), map_text=OFFICE)
    welcome = server.join(Hello(PROTOCOL_VERSION, "ann"))
    assert isinstance(welcome, Welcome)
    update = server.update_for(welcome.player_id)
    theirs, ours = socket.socketpair()
    try:
        theirs.sendall(encode(welcome) + Deflater().pack(encode(update)))
        lines = HandshakeLines(ours)
        assert decode(lines.next()) == welcome  # as Connection.join reads it
        connection = Connection(ours, welcome, lines.rest)
        got = connection.inbox.get(timeout=5)
        assert isinstance(got, Update) and got.snapshot == update.snapshot
        connection.close()
    finally:
        theirs.close()
        ours.close()


def test_closing_while_the_reader_waits_is_at_once() -> None:
    """Nothing coming, the reader thread waiting in recv: close() still
    returns, and the reader stops (on Windows a buffered reader's lock
    made this wait for ever)."""
    theirs, ours = socket.socketpair()
    try:
        welcome = Welcome(1, "coop", ServerConfig().sim, OFFICE)
        connection = Connection(ours, welcome)
        time.sleep(0.1)  # (the reader's in recv)
        closing = threading.Thread(target=connection.close)
        closing.start()
        closing.join(5)
        assert not closing.is_alive()
        assert connection.inbox.get(timeout=5) is None  # the reader's stopped
    finally:
        theirs.close()
