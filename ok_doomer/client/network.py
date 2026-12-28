"""Playing on a server: the connection, and a GameSession that draws the
server's world.

The game loop is pygame's, not asyncio's, so the connection is a plain
socket with a reader thread: the thread blocks on the socket and queues
each message; the game thread drains the queue once a frame and sends
inputs itself. Nothing else is shared between the two.

Drawing: each Update's snapshot goes onto a WorldMirror (shared/mirror.py),
and the players' positions are also kept in a short history, on the
server's timeline (its tick x dt; receipt times would bunch up when two
updates arrive in one frame). The view is drawn a little behind the newest
snapshot, interpolating between the two either side: OTHERS_DELAY_TICKS
for everyone else, leaving room for jitter. You're predicted
(shared/prediction.py): moved at once by your own input, corrected by the
server's. Without prediction (--no-predict), you're drawn OWN_DELAY_TICKS
behind, as the server last said.
"""

import contextlib
import logging
import math
import queue
import socket
import statistics
import threading
from collections import deque
from dataclasses import dataclass
from typing import Protocol

from ok_doomer.client.animation import (
    SPARK_SECONDS,
    Crashes,
    Gait,
    Stride,
    enemy_pose,
    falling,
    flashing,
)
from ok_doomer.client.boxes import PlacedBox
from ok_doomer.client.holding import holding
from ok_doomer.client.looks import look_sprites
from ok_doomer.client.pixelart import ART_SIZE
from ok_doomer.client.render import Camera, SpriteInstance
from ok_doomer.client.session import (
    Blast,
    Wave,
    blast_sprites,
    charge_tags,
    ease_eye,
    fighting_boss,
    lying_pickups,
    rummage,
    slam_rings,
    static_sprites,
    world_boxes,
)
from ok_doomer.client.settings import load_look
from ok_doomer.client.sprites import (
    HELD_SPRITES,
    MEMO_SPRITE,
    PLAYER_DEAD,
    PLAYER_FALL,
    PLAYER_PAIN,
    TAG_POSES,
    THROWN,
    armed_name,
    spark_name,
    tag_name,
)
from ok_doomer.client.standin import StandIns, in_flight
from ok_doomer.shared.ai import EnemyView, enemy_views
from ok_doomer.shared.cubicles import CubicleDoor
from ok_doomer.shared.dispensers import Dispenser
from ok_doomer.shared.doors import Door
from ok_doomer.shared.enemies import ENEMY_ATTACKS, Enemy
from ok_doomer.shared.events import BossSlammed, Event, Exploded, Hurt, PlayerJoined, PlayersHere
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.mirror import WorldMirror
from ok_doomer.shared.modes import GAME_MODES
from ok_doomer.shared.password import derive, proof
from ok_doomer.shared.pickups import Loot
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.prediction import Predictor
from ok_doomer.shared.protocol import (
    MAX_LINE,
    PROTOCOL_VERSION,
    WRONG_PASSWORD,
    Answer,
    Bye,
    Challenge,
    Deflater,
    Hello,
    Inflater,
    Message,
    NewFloor,
    ProtocolError,
    Reject,
    Say,
    Update,
    Welcome,
    decode,
    encode,
)
from ok_doomer.shared.runs import in_run
from ok_doomer.shared.sim import eye_height
from ok_doomer.shared.switches import POWER
from ok_doomer.shared.timestep import FixedTimestep
from ok_doomer.shared.weapons import WEAPONS, at_level

log = logging.getLogger(__name__)

CONNECT_SECONDS = 5.0
OWN_DELAY_TICKS = 1.0
OTHERS_DELAY_TICKS = 3.0
PAIN_SECONDS = 0.3  # a player just hit is drawn in pain this long
EXTRAPOLATE_SECONDS = 0.2  # staples are carried on at most this far ahead of a snapshot
HISTORY = 32  # snapshots of positions kept (~0.5 s)
MAX_SENDS = 2  # inputs sent in one frame, at most
LOST = "the connection to the server was lost"
READ_CHUNK = 1 << 16  # bytes read from the server at a time
OUT_OF_STEP = "out of step with the server"


class JoinFailed(Exception):
    """Couldn't join: refused by the server, or no server there."""


class PasswordNeeded(JoinFailed):
    """The server wants a password, and none was given: ask for one."""


class WrongPassword(JoinFailed):
    """The password given was wrong."""


class HandshakeLines:
    """The handshake's lines, read from a socket: whole lines out, and
    `rest`, what came after the last line taken."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.rest = b""

    def next(self) -> bytes:
        """The next line; ProtocolError past MAX_LINE, ConnectionError if
        the server hangs up first."""
        while (end := self.rest.find(b"\n")) < 0:
            if len(self.rest) > MAX_LINE:
                raise ProtocolError(f"line too long (over {MAX_LINE} bytes)")
            data = self.sock.recv(READ_CHUNK)
            if not data:
                raise ConnectionResetError("the server hung up")
            self.rest += data
        line, self.rest = self.rest[: end + 1], self.rest[end + 1 :]
        return line


class Connection:
    """A joined connection to a server: send from the game thread, receive
    from a queue the reader thread fills (None: the connection's gone).
    Compressed both ways after the Welcome (shared/protocol.py). `rest`:
    what was read past the Welcome (the first update, if it came in the
    same packet), the start of the compressed stream, so the reader
    thread starts with it.

    The socket's read directly, not through `makefile`: a buffered reader
    holds a lock while it waits in recv, and on Windows neither shutdown
    nor close wakes that recv (close doesn't even close a socket a
    makefile still refers to), so closing it from the game thread could
    wait for ever (seen on CI)."""

    def __init__(self, sock: socket.socket, welcome: Welcome, rest: bytes = b"") -> None:
        self.sock, self.welcome, self._rest = sock, welcome, rest
        self._deflater = Deflater()
        self._send_lock = threading.Lock()  # the game thread sends; so does close()
        self.inbox: queue.Queue[Message | None] = queue.Queue()
        self._closed = False
        self._reader = threading.Thread(target=self._read, name="server-reader", daemon=True)
        self._reader.start()

    @classmethod
    def join(cls, host: str, port: int, name: str, password: str | None = None) -> "Connection":
        """Connect and join, answering the server's challenge with
        `password` if it has one (shared/password.py)."""
        try:
            sock = socket.create_connection((host, port), timeout=CONNECT_SECONDS)
        except OSError as e:
            raise JoinFailed(f"can't reach {host}:{port}: {e}") from e
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.sendall(encode(Hello(PROTOCOL_VERSION, name, load_look())))
            lines = HandshakeLines(sock)
            answer = decode(lines.next())
            if isinstance(answer, Challenge):
                if password is None:
                    sock.close()
                    raise PasswordNeeded(f"{host}:{port} needs a password")
                key = derive(password, answer.salt)
                sock.sendall(encode(Answer(proof(key, answer.nonce))))
                answer = decode(lines.next())
        except (OSError, ProtocolError, ValueError) as e:  # (ValueError: a salt not hex)
            sock.close()
            raise JoinFailed(f"{host}:{port} didn't answer as a server: {e}") from e
        if isinstance(answer, Reject):
            sock.close()
            if answer.reason == WRONG_PASSWORD:
                raise WrongPassword("wrong password")
            raise JoinFailed(f"the server said no: {answer.reason}")
        if not isinstance(answer, Welcome):
            sock.close()
            raise JoinFailed(f"expected a welcome, got {answer.TYPE}")
        sock.settimeout(None)  # the reader blocks until there's something
        return cls(sock, answer, lines.rest)

    def _read(self) -> None:
        inflater = Inflater()
        try:
            data, self._rest = self._rest, b""
            while True:
                for line in inflater.feed(data):
                    self.inbox.put(decode(line))
                data = self.sock.recv(READ_CHUNK)
                if not data:
                    break
        except (OSError, ProtocolError, ValueError) as e:
            if not self._closed:
                log.warning("connection: %s", e)
        self.inbox.put(None)

    def send(self, message: Message) -> None:
        if self._closed:
            return
        try:
            with self._send_lock:
                self.sock.sendall(self._deflater.pack(encode(message)))
        except OSError as e:
            log.warning("sending: %s", e)
            self._closed = True

    def received(self) -> list[Message | None]:
        """Everything that's arrived, without waiting."""
        out: list[Message | None] = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self, reason: str = "quit") -> None:
        if not self._closed:
            self.send(Bye(reason))
            self._closed = True
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()  # (wakes the reader thread's recv: an error, it stops)


@dataclass(frozen=True, slots=True)
class Pose:
    x: float
    y: float
    z: float
    angle: float
    crouching: bool = False
    airborne: bool = False


def lerp_pose(a: Pose, b: Pose, t: float) -> Pose:
    """Between two poses; the angle the short way round."""
    turn = (b.angle - a.angle + math.pi) % math.tau - math.pi
    near = a if t < 0.5 else b  # yes-or-no things: the nearer snapshot's
    return Pose(
        a.x + (b.x - a.x) * t,
        a.y + (b.y - a.y) * t,
        a.z + (b.z - a.z) * t,
        (a.angle + turn * t) % math.tau,
        near.crouching,
        near.airborne,
    )


def pose_at(history: deque[tuple[float, dict[int, Pose]]], pid: int, when: float) -> Pose | None:
    """A player's pose at server time `when`, between the snapshots either
    side (the nearest one, outside them: no guessing ahead)."""
    times = [(t, poses[pid]) for t, poses in history if pid in poses]
    if not times:
        return None
    if when <= times[0][0]:
        return times[0][1]
    for (t0, a), (t1, b) in zip(times, times[1:], strict=False):
        if t0 <= when <= t1:
            return lerp_pose(a, b, (when - t0) / (t1 - t0) if t1 > t0 else 1.0)
    return times[-1][1]


@dataclass(frozen=True, slots=True)
class NetStats:
    """How the connection's doing, for the F3 overlay (all measured by the
    client: nothing extra on the wire)."""

    round_trip_ms: float | None  # input sent -> the update confirming it (median of 60)
    jitter_ms: float | None  # spread of the gaps between updates
    updates_per_second: int  # in the last second
    unconfirmed: int  # inputs sent and not yet confirmed
    corrections: int  # times the server disagreed with the prediction

    def lines(self) -> list[str]:
        rtt = "-" if self.round_trip_ms is None else f"{self.round_trip_ms:.0f} ms"
        jitter = "-" if self.jitter_ms is None else f"{self.jitter_ms:.0f} ms"
        return [
            f"round trip {rtt}, jitter {jitter}",
            f"{self.updates_per_second} updates/s, {self.unconfirmed} inputs unconfirmed",
            f"{self.corrections} corrections",
        ]


class Link(Protocol):
    """What a NetworkSession needs of its connection (a Connection; in
    tests, a link straight to a GameServer with made-up latency)."""

    welcome: Welcome
    inbox: "queue.Queue[Message | None]"

    def send(self, message: Message) -> None: ...

    def received(self) -> list[Message | None]: ...

    def close(self, reason: str = "quit") -> None: ...


class NetworkSession:
    """A GameSession on a server (client/session.py). `predict`: move
    yourself at once and let the server correct you (shared/prediction.py);
    without, you're drawn where the server last said, a little behind."""

    def __init__(self, connection: Link, predict: bool = True, max_sends: int = MAX_SENDS) -> None:
        self.connection = connection
        self.predict = predict
        self.predictor = Predictor()
        self.standins = StandIns()  # your own staples, drawn from the gun
        self.looks = look_sprites()  # each player drawn in their own look (one baker)
        self._hurt_at: dict[int, float] = {}  # player id -> when last hurt (this clock)
        self.mirror = WorldMirror.from_welcome(connection.welcome)
        # At most MAX_SENDS inputs a frame: a long frame (loading, a stall)
        # mustn't become a burst the server would have to merge.
        self.timestep = FixedTimestep(self.mirror.config.dt, max_steps=max_sends)
        self.history: deque[tuple[float, dict[int, Pose]]] = deque(maxlen=HISTORY)
        self._clock = 0.0  # local seconds, from the frame times given
        self._newest = (0.0, 0.0)  # (server time, local clock) of the newest update
        self._ended: str | None = None
        self._people: list[tuple[str, float, float]] = []
        self._greeted = False  # told you who's here (on the first update)
        self._names: dict[int, str] = {}  # everyone seen, by id
        self.asked_name = ""  # the name joined with (the server may number it)
        self._news: list[Event] = []  # events of our own, for the next update()
        # For the stats (F3): when each input went, round trips, arrivals.
        self._sent_at: dict[int, float] = {}
        self._round_trips: deque[float] = deque(maxlen=60)
        self._arrivals: deque[float] = deque(maxlen=120)
        self._new_floor()

    @classmethod
    def join(
        cls, host: str, port: int, name: str, predict: bool = True, password: str | None = None
    ) -> "NetworkSession":
        """Connect, join, and wait for the first update (so you're in the
        world before the first frame)."""
        session = cls(Connection.join(host, port, name, password), predict)
        session.asked_name = name
        with contextlib.suppress(queue.Empty):
            session._take(session.connection.inbox.get(timeout=CONNECT_SECONDS))
        if session.mirror.player is None:
            session.close()
            raise JoinFailed("joined, but the server sent no world")
        session._eye = eye_height(session.mirror.player, session.mirror.config.movement)
        return session

    def _new_floor(self) -> None:
        self.history.clear()
        self._strides: dict[int, Stride] = {}  # other players' walks (client/animation.py)
        self._gaits: dict[int, Gait] = {}  # enemies' steps, by id
        self._crashes = Crashes()  # enemies frozen by floppies
        self._waves: list[Wave] = []  # bosses' slam rings going out (session.slam_rings)
        self._blasts: list[Blast] = []  # floppies going off (session.blast_sprites)
        self.predictor.reset(None)  # from the new floor's first update
        self._static = static_sprites(self.mirror.world)
        self._eye = self.mirror.config.movement.eye_height

    @property
    def game_map(self) -> GameMap:
        return self.mirror.world.map

    def update(self, real_dt: float, player_input: PlayerInput) -> list[Event]:
        self._clock += real_dt
        for _ in range(self.timestep.advance(real_dt)):  # one input a tick
            sent = self.mirror.next_input(player_input)
            self.connection.send(sent)
            self._sent_at[sent.seq] = self._clock
            if self.predict:
                self.predictor.input(self.mirror.world, sent.seq, player_input)
        events, self._news = self._news, []
        for message in self.connection.received():
            events += self._take(message)
        for e in events:
            if isinstance(e, Hurt):  # drawn in pain a moment (sprites)
                self._hurt_at[e.player_id] = self._clock
            elif isinstance(e, BossSlammed) and e.attack in ENEMY_ATTACKS:
                self._waves.append(Wave(e.x, e.y, self._clock, ENEMY_ATTACKS[e.attack]))
            elif isinstance(e, Exploded):
                self._blasts.append(Blast(e.x, e.y, e.z, self._clock))
        self.predictor.fade(real_dt)
        self.standins.fly(self.mirror.world, real_dt)
        me = self.predictor.player if self.predict else None
        me = me or self.mirror.player
        if me is not None:
            self._eye = ease_eye(self._eye, me, self.mirror.world, real_dt)
        return events

    def _take(self, message: Message | None) -> list[Event]:
        if message is None:
            self._ended = self._ended or LOST
            return []
        try:
            events = self.mirror.handle(message)
        except ProtocolError as e:
            log.warning("server: %s", e)
            if isinstance(message, Update):  # a delta that didn't fit: every next one won't
                self._ended = self._ended or OUT_OF_STEP
            return []
        # Your own joining isn't news to you.
        own = self.mirror.player_id
        events = [e for e in events if not (isinstance(e, PlayerJoined) and e.player_id == own)]
        if isinstance(message, NewFloor):
            self._new_floor()
            self._crashes = Crashes()
        elif isinstance(message, Update):
            self._crashes.take(self.mirror.world, events)
            when = self.mirror.world.tick * self.mirror.config.dt
            poses = {
                p.id: Pose(p.x, p.y, p.z, p.angle, p.crouching, not p.on_ground)
                for p in self.mirror.world.players.values()
            }
            self.history.append((when, poses))
            self._newest = (when, self._clock)
            self._note_update(message.ack)
            for p in self.mirror.world.players.values():  # kept after they leave
                self._names[p.id] = p.name
            if not self._greeted:  # the first: who's already here
                self._greeted = True
                # Anyone joining in the same tick is in it: not news twice.
                events = [e for e in events if not isinstance(e, PlayerJoined)]
                own = self.mirror.player_id
                names = tuple(p.name for p in self.mirror.world.players.values() if p.id != own)
                if names:
                    self._news.append(PlayersHere(self.mirror.world.tick, names))
            me = self.mirror.player
            if self.predict and me is not None:
                self.predictor.reconcile(self.mirror.world, me, message.ack)
        elif isinstance(message, Bye):
            self._ended = message.reason or "the server said goodbye"
        return events

    def _note_update(self, ack: int) -> None:
        """For the stats: when it came, and how long the input it confirms
        took (sent, applied, confirmed)."""
        self._arrivals.append(self._clock)
        sent = self._sent_at.get(ack)
        if sent is not None:
            self._round_trips.append(self._clock - sent)
        for seq in [s for s in self._sent_at if s <= ack]:
            del self._sent_at[seq]

    def net_stats(self) -> NetStats:
        trips = sorted(self._round_trips)
        arrivals = list(self._arrivals)
        recent = [t for t in arrivals if t > self._clock - 1.0]
        gaps = [b - a for a, b in zip(arrivals, arrivals[1:], strict=False)]
        return NetStats(
            round_trip_ms=1000 * trips[len(trips) // 2] if trips else None,
            jitter_ms=1000 * statistics.pstdev(gaps) if len(gaps) > 1 else None,
            updates_per_second=len(recent),
            unconfirmed=self.mirror.seq - self.mirror.ack,
            corrections=self.predictor.corrections,
        )

    def _server_now(self) -> float:
        """The server's time now, by the newest update and the time since
        (capped: a stalled server doesn't run on)."""
        when, at = self._newest
        return when + min(self._clock - at, 2 * self.mirror.config.dt)

    def camera(self, view_angle: float, pitch: float = 0.0) -> Camera:
        predicted = self.predictor.position(self.timestep.alpha) if self.predict else None
        if predicted is not None:
            x, y, z = predicted
            return Camera(x, y, view_angle, z=z + self._eye, pitch=pitch)
        dt = self.mirror.config.dt
        pose = pose_at(
            self.history, self.mirror.player_id, self._server_now() - OWN_DELAY_TICKS * dt
        )
        if pose is None:  # not in the world yet: the start
            start = self._start_thing()
            pose = Pose(start[0], start[1], 0.0, view_angle)
        return Camera(pose.x, pose.y, view_angle, z=pose.z + self._eye, pitch=pitch)

    def _dead_for(self, player: PlayerState) -> int:
        """Ticks since they died: their respawn's set that long after it
        (combat._die), so nothing more need be sent."""
        config = self.mirror.config
        delay = max(1, round(config.combat.respawn_seconds * config.tick_rate))
        return self.mirror.world.tick - (player.respawn_at - delay)

    def sprites(self) -> list[SpriteInstance]:
        rate = self.mirror.config.tick_rate
        when = self._server_now() - OTHERS_DELAY_TICKS * self.mirror.config.dt
        others = []
        self._people = []
        for pid, player in self.mirror.world.players.items():
            if pid == self.mirror.player_id:
                continue
            if player.dead:  # falling, then lying where they fell, in their look
                pose_name = falling(PLAYER_FALL, self._dead_for(player), rate) or PLAYER_DEAD
                dead = self.looks.name(pose_name, player.look)
                others.append(SpriteInstance(dead, player.x, player.y, player.z, player.angle))
                continue
            pose = pose_at(self.history, pid, when)
            if pose is not None:
                stride = self._strides.setdefault(pid, Stride())
                name = stride.pose(pose.x, pose.y, pose.angle, pose.crouching, pose.airborne)
                if self._clock - self._hurt_at.get(pid, -1e9) < PAIN_SECONDS:
                    name = PLAYER_PAIN  # just hit: thrown back
                drawn = player.weapon  # what they hold, in their hands: held up, blocking
                if player.guarding and f"{drawn}_guard" in HELD_SPRITES:
                    drawn = f"{drawn}_guard"
                armed = drawn in HELD_SPRITES
                name = self.looks.name(armed_name(name) if armed else name, player.look)
                if armed:
                    name = holding(name, drawn)
                others.append(SpriteInstance(name, pose.x, pose.y, pose.z, pose.angle))
                self._people.append((self.mirror.world.players[pid].name, pose.x, pose.y))
        for gone in set(self._strides) - set(self.mirror.world.players):
            del self._strides[gone]
        world = self.mirror.world
        enemies = []
        for e in world.enemies:  # each in its pose (its steps by how far it's come)
            gait = self._gaits.setdefault(e.id, Gait()).step(e.x, e.y)
            name = enemy_pose(e, world.tick, world.config.tick_rate, gait)
            flash = flashing(e, world.tick, world.config.tick_rate)
            immune = self._crashes.immune(e, world.tick)
            enemies.append(
                SpriteInstance(
                    name,
                    e.x,
                    e.y,
                    e.z,
                    e.angle,
                    flash=flash,
                    crashed=self._crashes.green(e, world.tick, rate),
                    green_eyes=immune,
                )
            )
            if immune:
                spark = spark_name(int(self._clock / SPARK_SECONDS) + e.id)
                enemies.append(SpriteInstance(spark, e.x, e.y, e.z + e.kind.height))
        for gone in set(self._gaits) - {e.id for e in world.enemies}:
            del self._gaits[gone]
        staples = self._staples() + self.standins.sprites()
        lying = lying_pickups(world, self.mirror.player_id, self._clock)
        tags = charge_tags(world, self.mirror.player_id, tag_name, TAG_POSES, self._clock)
        self._waves = [w for w in self._waves if not w.gone(self._clock)]
        rings = slam_rings(world, self._waves, self._clock)
        self._blasts = [b for b in self._blasts if not b.gone(self._clock)]
        rings += blast_sprites(world, self._blasts, self._clock)
        return self._static + lying + others + enemies + staples + tags + rings

    def _staples(self) -> list[SpriteInstance]:
        """Staples in flight, drawn where they are now, not where the last
        snapshot had them: their flight is a straight line at a known speed,
        so it's carried on (by the time since that snapshot, plus half the
        round trip it took to arrive; capped) rather than drawn in the past
        as players are. What they hit is the server's: one that's hit
        something goes with the next snapshot. (DESIGN.md, Combat 6.)"""
        trips = sorted(self._round_trips)
        half_trip = trips[len(trips) // 2] / 2 if trips else 0.0
        world = self.mirror.world
        ahead = self._server_now() + half_trip - world.tick * self.mirror.config.dt
        ahead = max(0.0, min(ahead, EXTRAPOLATE_SECONDS))
        now = world.tick * self.mirror.config.dt + ahead
        out = []
        for s in world.projectiles:
            thrown = s.kind in ENEMY_ATTACKS
            if s.owner == self.mirror.player_id and not thrown:
                continue  # yours: the stand-ins (client/standin.py)
            x, y, z = s.x + s.vx * ahead, s.y + s.vy * ahead, s.z + s.vz * ahead
            heading = math.atan2(s.vy, s.vx)
            if thrown:  # an enemy's, or sent back by a block (no sprite of its own: a memo)
                name, middle = THROWN.get(s.kind, THROWN[MEMO_SPRITE])
                out.append(SpriteInstance(name, x, y, z - middle / ART_SIZE, heading))
            else:
                age = now - s.born * self.mirror.config.dt
                out.append(in_flight(s.kind, x, y, z, heading, age))
        return out

    def people(self) -> list[tuple[str, float, float]]:
        return list(self._people)

    def me(self) -> int:
        return self.mirror.player_id

    def boss(self) -> Enemy | None:
        return fighting_boss(self.mirror.world)

    def boss_recharge(self) -> float | None:
        boss = self.boss()
        return None if boss is None else self._crashes.recharge(boss, self.mirror.world.tick)

    def say(self, text: str) -> None:
        self.connection.send(Say(text))

    def in_run(self) -> bool:
        return in_run(self.mirror.world)

    def solo(self) -> bool:
        return False

    def you(self) -> PlayerState | None:
        return self.mirror.player

    def shoot(
        self, camera: Camera, muzzle: tuple[float, float, float], unconfirmed: int = 0
    ) -> None:
        me = self.mirror.player
        if me is None or me.weapon not in WEAPONS or WEAPONS[me.weapon].kind != "projectile":
            return
        weapon = at_level(me.weapon, me.levels.get(me.weapon, 1))
        world = self.mirror.world
        left = me.ammo.get(weapon.ammo, 0) - unconfirmed
        self.standins.launch(world, self.mirror.player_id, camera, muzzle, weapon, left)

    def loot(self) -> list[Loot]:
        return [item for item in self.mirror.world.loot if item.owner == self.mirror.player_id]

    def weapon_ready_in(self) -> float:
        me = self.mirror.player
        if me is None:
            return 0.0
        return max(0.0, (me.ready_at - self.mirror.world.tick) * self.mirror.config.dt)

    def alt_ready_in(self) -> float:
        me = self.mirror.player
        if me is None:
            return 0.0
        return max(0.0, (me.alt_ready_at - self.mirror.world.tick) * self.mirror.config.dt)

    def respawn_in(self) -> float | None:
        me = self.mirror.player
        if me is None or not me.dead:
            return None
        return max(0.0, (me.respawn_at - self.mirror.world.tick) * self.mirror.config.dt)

    def renamed(self) -> str | None:
        """Your name, if it isn't the one you joined with: someone in had
        it already, so the server numbered yours (BOB002)."""
        me = self.mirror.player
        if me is None or not self.asked_name:
            return None
        asked = " ".join(self.asked_name.split())
        return me.name if me.name.casefold() != asked.casefold() else None

    def names(self) -> dict[int, str]:
        return dict(self._names)

    def players(self) -> list[PlayerState]:
        return sorted(self.mirror.world.players.values(), key=lambda p: p.id)

    def mode(self) -> str:
        return self.mirror.mode

    def frag_limit(self) -> int:
        return self.mirror.config.combat.frag_limit

    def round_over_in(self) -> float | None:
        world = self.mirror.world
        if world.over_until < 0:
            return None
        return max(0.0, (world.over_until - world.tick) * self.mirror.config.dt)

    def lives(self) -> int | None:
        world = self.mirror.world
        return world.lives if in_run(world) else None

    def boxes(self) -> list[PlacedBox]:
        return world_boxes(self.mirror.world)

    def passes(self) -> frozenset[str]:
        return frozenset(self.mirror.world.passes)

    def power(self) -> bool:
        return POWER in self.mirror.world.flags

    def doors(self) -> list[Door]:
        return list(self.mirror.world.doors)

    def cubicle_doors(self) -> list[CubicleDoor]:
        return list(self.mirror.world.cubicle_doors)

    def dispensers(self) -> list[Dispenser]:
        return list(self.mirror.world.dispensers)

    def rummaging(self) -> tuple[str, float] | None:
        return rummage(self.mirror.world, self.mirror.player_id)

    def enemies(self) -> list[Enemy]:
        return list(self.mirror.world.enemies)

    def enemy_views(self) -> list[EnemyView]:
        """What snapshots carry: where each is, its facing, its goal."""
        return enemy_views(self.mirror.world)

    def spawn_angle(self) -> float:
        me = self.mirror.player
        return me.angle if me is not None else self._start_thing()[2]

    def _start_thing(self) -> tuple[float, float, float]:
        spawns = self.game_map.things_of_type(GAME_MODES[self.mirror.mode].spawn_thing)
        return (spawns[0].x, spawns[0].y, spawns[0].angle) if spawns else (0.0, 0.0, 0.0)

    def ended(self) -> str | None:
        return self._ended

    def close(self) -> None:
        self.connection.close()
