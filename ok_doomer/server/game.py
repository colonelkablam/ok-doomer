"""The server's core: the one real World, the clients in it, and each tick.

No sockets and no clock here. Whatever carries the messages (TCP, or a
direct link in single-player) calls `join`, `receive` and `leave` as
messages arrive, and `tick` at the tick rate; `tick` returns what to send
to whom. Timeouts are counted in ticks, so all of this is deterministic
and tested without a network.

Each tick, each client's oldest queued input is used (one per tick, so a
tap of "use" shorter than a tick isn't lost). More than `input_slack`
left waiting are merged (presses kept): a backlog would otherwise stand,
lag for good. A client with nothing queued
has their last input repeated for `hold_ticks` (late packets don't make
them stutter), then stands still (one who's dropped off doesn't walk on).

Each tick's Update carries the world as a Delta against the tick before
(the same for everyone: what changed), and whole, a keyframe, only to a
client that's just joined or arrived on a new floor (docs/DESIGN.md,
Networking, "Sending less"). The transport is TCP, so a client always
has the tick before: no acks of snapshots, no history kept per client.
"""

import dataclasses
import logging
import random
from collections import deque
from dataclasses import dataclass, field

from ok_doomer.server.config import ServerConfig
from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.bots import Fighter, bot_names
from ok_doomer.shared.building import (
    RUN_FLOORS,
    START_FLOOR,
    arena_map_text,
    floor_map_text,
    floor_name,
    next_floor,
)
from ok_doomer.shared.combat import check_match, respawn_due
from ok_doomer.shared.events import (
    Chat,
    Event,
    LevelComplete,
    PlayerJoined,
    PlayerLeft,
    TokensGained,
)
from ok_doomer.shared.generator.floor import Coming
from ok_doomer.shared.generator.schedule import SCHEDULE
from ok_doomer.shared.looks import parse as parse_look
from ok_doomer.shared.looks import random_look
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.modes import DEATHMATCH, GAME_MODES
from ok_doomer.shared.password import check, derive, new_nonce, new_salt
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.protocol import (
    MAX_CHAT,
    PROTOCOL_VERSION,
    WRONG_PASSWORD,
    Answer,
    Bye,
    Challenge,
    Hello,
    Input,
    Message,
    NewFloor,
    Reject,
    Say,
    Update,
    Welcome,
)
from ok_doomer.shared.roles import NEWB
from ok_doomer.shared.runs import check_run, run_over
from ok_doomer.shared.seeds import next_seed, world_seed
from ok_doomer.shared.sim import idle_input, step
from ok_doomer.shared.snapshot import Delta, Snapshot, capture, delta
from ok_doomer.shared.spawn import arrive_on_floor, return_player, spawn_player, start_run
from ok_doomer.shared.world import World, drain_events, new_world

log = logging.getLogger(__name__)

MAX_NAME = 16
EMPTY_LOG_SECONDS = 5  # an empty server's countdown to a new run, logged this often

# The next floor's made in slices of ~0.3 ms, 5,000 to 12,000 of them (on
# Claude's cloud machine): this many a tick, and more as the lift goes up,
# everyone standing in it.
SLICES = 2
RIDE_SLICES = 10

# What to send whom, after a tick: player id -> messages, in order.
Outbox = dict[int, list[Message]]


@dataclass(slots=True)
class Client:
    player_id: int
    name: str
    inputs: deque[Input] = field(default_factory=deque)
    last_input: PlayerInput | None = None
    held_for: int = 0  # ticks the last input has been repeated
    ack: int = 0  # the last input applied
    newest: int = 0  # the newest input queued (older ones arriving are stale)
    last_heard: int = 0  # GameServer.ticks when a message last came from them
    said: deque[int] = field(default_factory=deque)  # GameServer.ticks of recent chat
    keyframe: bool = True  # their next Update has the world whole (new here, or a new floor)
    # What's been logged about them once already (a flood logs a line, not
    # one a message): "chat" while their chat's being dropped, and the
    # types of message they've sent that have no business here.
    logged: set[str] = field(default_factory=set)


@dataclass(slots=True)
class Departed:
    """A player who's left, kept a while for them to rejoin."""

    state: PlayerState
    left: int  # GameServer.ticks when they went
    moved: bool = False  # the team's gone up a floor since


def numbered(name: str, number: int) -> str:
    """`name` as the `number`th of that name in the game: "bob002" (cut to
    fit MAX_NAME); the first is just "bob"."""
    if number == 1:
        return name
    suffix = f"{number:03d}"
    return name[: MAX_NAME - len(suffix)].rstrip() + suffix


def same_name(name: str, asked: str) -> bool:
    """Is `name` (someone's in the game) the name `asked` for, as it is or
    as numbered when it was taken ("bob002", for bob)?"""
    if name.casefold() == asked.casefold():
        return True
    number = name[-3:]
    return (
        number.isdigit()
        and int(number) > 1
        and (name.casefold() == numbered(asked, int(number)).casefold())
    )


def tidy_chat(text: str) -> str:
    """A chat message as everyone sees it: printable ASCII (anything else,
    a control character, an escape sequence for a log's terminal, dropped),
    spaces collapsed, MAX_CHAT long at most."""
    kept = "".join(c if " " <= c <= "~" else " " if c.isspace() else "" for c in text)
    return " ".join(kept.split())[:MAX_CHAT]


def merge_inputs(earlier: Input, later: Input) -> Input:
    """Two ticks' inputs as one: the later one's movement and view, and a
    press of use, jump or fire, or a weapon key, in either (so a tap isn't
    lost)."""
    a, b = earlier.input, later.input
    merged = dataclasses.replace(
        b,
        use=a.use or b.use,
        jump=a.jump or b.jump,
        fire=a.fire or b.fire,
        weapon=b.weapon or a.weapon,
        upgrade=a.upgrade or b.upgrade,
        take=b.take or a.take,
    )
    return Input(later.seq, merged)


def _other_version(hello: Hello) -> Reject:
    return Reject(f"version {hello.version}; this server speaks {PROTOCOL_VERSION}")


class GameServer:
    def __init__(
        self, config: ServerConfig | None = None, seed: int = 0, map_text: str | None = None
    ) -> None:
        """`map_text`: a map to start on instead of the building's floor
        `config.storey` (a test room, a deathmatch map); deathmatch without
        one plays the arena. `seed`: the first run's (shared/seeds.py);
        the runs after it follow from it."""
        self.run_seed = seed
        self.config = config or ServerConfig()
        if map_text is None:
            deathmatch = self.config.mode == DEATHMATCH.name
            map_text = arena_map_text() if deathmatch else floor_map_text(self.config.storey)
        self.map_text = map_text
        # Where a new run starts: the start floor; a map that isn't one of
        # the building's (a test room), itself.
        ours = any(map_text == floor_map_text(label) for label in RUN_FLOORS)
        self.start_text = floor_map_text(START_FLOOR) if ours else map_text
        game_map = parse_map(self.map_text)
        self.world: World = new_world(
            game_map, self.config.mode, self.config.sim, world_seed(seed, game_map.storey)
        )
        self.clients: dict[int, Client] = {}
        self.departed: dict[str, Departed] = {}  # by name, casefolded
        # Who's in the run going on, by name (casefolded): fixed as the lift
        # leaves the start floor. Empty: anyone may join.
        self.team: set[str] = set()
        # The floor above, being made while this one's played.
        self.coming: Coming | None = self._next_up()
        self._next_id = 1
        # Bots (deathmatch): players with no connection, a brain each.
        self.bots: dict[int, Fighter] = {}
        if self.world.mode == DEATHMATCH.name and self.config.bots > 0:
            self.add_bots(self.config.bots, seed)
        # Ticks since the server started: the world's tick starts again on
        # each floor, so timeouts count these.
        self.ticks = 0
        # The tick the last player left at, the server empty; -1: it isn't,
        # or nobody's been in since the run was new.
        self.empty_since = -1
        # The last tick's snapshot, sent to everyone: the next delta's base.
        self.last_snapshot: Snapshot | None = None
        # The password stretched once, with a salt of this run's: each
        # join's answer is then checked with one HMAC (shared/password.py).
        self.salt = new_salt()
        self._key = derive(self.config.password, self.salt) if self.config.password else None

    @property
    def has_password(self) -> bool:
        return self._key is not None

    @property
    def timeout_ticks(self) -> int:
        return round(self.config.timeout_seconds * self.config.sim.tick_rate)

    def greet(self, hello: Hello) -> Challenge | Reject | None:
        """The first answer to a Hello: a Reject (another version), a
        Challenge (a password: their Answer goes to `join` with it), or
        None, nothing to ask (call `join`)."""
        if hello.version != PROTOCOL_VERSION:
            return _other_version(hello)
        return Challenge(self.salt, new_nonce()) if self.has_password else None

    def join(
        self, hello: Hello, challenge: Challenge | None = None, answer: Answer | None = None
    ) -> Welcome | Reject:
        """A client's Hello (and with a password, the Challenge they were
        given and their Answer): let them in (a player in the world,
        spawned at the start), or say why not."""
        if hello.version != PROTOCOL_VERSION:
            return _other_version(hello)
        if self._key is not None:
            if challenge is None or answer is None:
                return Reject(WRONG_PASSWORD)
            if not check(self._key, challenge.nonce, answer.proof):
                return Reject(WRONG_PASSWORD)
        name = " ".join(hello.name.split())[:MAX_NAME] or f"player {self._next_id}"
        self._replace_silent(name)  # (first: their old self mustn't make it full)
        if len(self.clients) >= self.config.max_players:
            return Reject(f"the server's full ({self.config.max_players} players)")
        name = self._unique(name)
        if self.team and name.casefold() not in self.team:
            floor = floor_name(self.world.map.storey).lower()
            return Reject(f"a run's going on ({floor}): join when it's over")
        player_id = self._next_id
        self._next_id += 1  # ids aren't reused: a late message can't reach a newcomer
        back = self._departed(name)
        if back is not None:
            return_player(self.world, player_id, back.state, back.moved)
        else:
            spawn_player(self.world, player_id, name)
        self.world.players[player_id].look = parse_look(hello.look).code
        self.clients[player_id] = Client(player_id, name, last_heard=self.ticks)
        self.empty_since = -1
        rejoined = back is not None
        self.world.events.append(PlayerJoined(self.world.tick, player_id, name, rejoined))
        log.info("%s %s as player %d", name, "rejoined" if rejoined else "joined", player_id)
        return Welcome(player_id, self.world.mode, self.world.config, self.map_text)

    def _replace_silent(self, name: str) -> None:
        """Someone of this name (or numbered from it: they may have been
        "bob002") is still in but silent: it's them on a new connection, the
        old one not yet timed out. Drop the old one (the longest silent, if
        more), and they take its place. Someone playing is never silent
        that long: their inputs come every tick, menu open or not."""
        silent = round(self.config.reconnect_silent_seconds * self.config.sim.tick_rate)
        quiet = [
            c
            for c in self.clients.values()
            if same_name(c.name, name) and self.ticks - c.last_heard >= silent
        ]
        if quiet:
            self.leave(min(quiet, key=lambda c: c.last_heard).player_id, "reconnected")

    def add_bots(self, count: int, seed: int = 0) -> list[int]:
        """`count` bots in the game, named as office workers of the time;
        their ids."""
        rng = random.Random(seed)
        taken = {p.name.casefold() for p in self.world.players.values()}
        ids = []
        for name in bot_names(count, taken, rng):
            player_id = self._next_id
            self._next_id += 1
            spawn_player(self.world, player_id, name)
            self.world.players[player_id].look = random_look(rng).code
            self.bots[player_id] = Fighter(random.Random(rng.random()))
            self.world.events.append(PlayerJoined(self.world.tick, player_id, name))
            ids.append(player_id)
        log.info("%d bot%s in the game", len(ids), "" if len(ids) == 1 else "s")
        return ids

    def _unique(self, name: str) -> str:
        """`name`, or numbered if someone in has it already (a bot too): BOB,
        BOB002 (a name's shown in capitals: Bob and bob are the same name)."""
        taken = {c.name.casefold() for c in self.clients.values()}
        taken |= {self.world.players[b].name.casefold() for b in self.bots}
        number = 1
        while numbered(name, number).casefold() in taken:
            number += 1
        return numbered(name, number)

    def _departed(self, name: str) -> Departed | None:
        """Their player, if they left recently enough to have it back (in a
        run: at any time in it)."""
        self._forget_departed()
        return self.departed.pop(name.casefold(), None)

    def _forget_departed(self) -> None:
        if self.team:
            return  # kept as long as the run
        window = round(self.config.rejoin_seconds * self.config.sim.tick_rate)
        for key in [k for k, d in self.departed.items() if self.ticks - d.left > window]:
            del self.departed[key]

    def update_for(self, player_id: int) -> Update:
        """The world as it is, for a client that's just joined (so it's in
        the world before the next tick). Whole; and their next tick's is
        whole too, as this isn't the snapshot the next delta is against."""
        client = self.clients[player_id]
        client.keyframe = True
        return Update(client.ack, capture(self.world))

    def receive(self, player_id: int, message: Message) -> None:
        """A message from a client that's joined."""
        client = self.clients.get(player_id)
        if client is None:
            return
        client.last_heard = self.ticks
        if isinstance(message, Input):
            if message.seq <= client.newest:
                return  # a repeat or out of order: already have newer
            client.newest = message.seq
            client.inputs.append(message)
            while len(client.inputs) > self.config.input_queue:
                client.inputs.popleft()  # sending too fast: drop the oldest
        elif isinstance(message, Say):
            self._say(client, message.text)
        elif isinstance(message, Bye):
            self.leave(player_id, message.reason or "left")
        elif message.TYPE not in client.logged:
            client.logged.add(message.TYPE)
            log.warning("player %d sent a %s; ignored (and any more)", player_id, message.TYPE)

    def _say(self, client: Client, text: str) -> None:
        """Chat, to everyone (as an event, in the next tick's Update)."""
        text = tidy_chat(text)
        if not text:
            return
        window = round(self.config.chat_window_seconds * self.config.sim.tick_rate)
        while client.said and self.ticks - client.said[0] >= window:
            client.said.popleft()
        if len(client.said) >= self.config.chat_burst:
            if "chat" not in client.logged:
                client.logged.add("chat")
                log.info("%s is chatting too fast: dropping it (from %r)", client.name, text)
            return
        client.logged.discard("chat")
        client.said.append(self.ticks)
        self.world.events.append(Chat(self.world.tick, client.player_id, client.name, text))
        log.info("%s: %s", client.name, text)

    def leave(self, player_id: int, reason: str = "left") -> None:
        client = self.clients.pop(player_id, None)
        if client is None:
            return
        state = self.world.players.pop(player_id, None)
        if state is not None:  # kept a while, to rejoin
            self._forget_departed()
            self.departed[client.name.casefold()] = Departed(state, self.ticks)
        if not self.clients:
            self.empty_since = self.ticks
        self.world.events.append(PlayerLeft(self.world.tick, player_id, client.name, reason))
        log.info("%s (player %d) left: %s", client.name, player_id, reason)

    def tick(self) -> Outbox:
        """Advance the world one tick; what to send to each client."""
        out: Outbox = {pid: [] for pid in self.clients}
        for pid in [
            pid
            for pid, c in self.clients.items()
            if self.ticks - c.last_heard >= self.timeout_ticks
        ]:
            out[pid].append(Bye("timed out"))
            self.leave(pid, "timed out")
        inputs = {pid: self._next_input(c) for pid, c in self.clients.items()}
        for pid, brain in self.bots.items():
            if pid in self.world.players:
                inputs[pid] = brain.think(self.world, self.world.players[pid])
        step(self.world, inputs)
        resolve_attacks(self.world)  # what this tick's swings and shots hit
        check_match(self.world)  # deathmatch: won? the next round?
        respawn_due(self.world)  # the dead whose time's up: back in
        check_run(self.world)  # the campaign: the top reached?
        if not run_over(self.world):
            think(self.world, self.world.events)  # enemies take in the tick (shared/ai.py)
        events = drain_events(self.world)
        if any(isinstance(e, TokensGained) for e in events):  # theirs too, for when they're back
            for gone in self.departed.values():
                gone.state.tokens += 1
        arrived = next(
            (e.next_floor for e in events if isinstance(e, LevelComplete) and e.next_floor), None
        )
        if arrived is not None:
            events += self._new_floor(arrived, out)
        elif self._run_due():
            events += self._new_run(out)
        snapshot = capture(self.world)
        changes: Delta | None = None
        if self.last_snapshot is not None and not all(c.keyframe for c in self.clients.values()):
            changes = delta(self.last_snapshot, snapshot)  # once, for everyone
        shared = tuple(events)
        for pid, client in self.clients.items():
            sent = snapshot if client.keyframe or changes is None else changes
            client.keyframe = False
            out[pid].append(Update(client.ack, sent, shared))
        self.last_snapshot = snapshot
        self.ticks += 1
        if self.coming is not None:
            riding = self.world.ride >= 0.0
            for _ in range(RIDE_SLICES if riding else SLICES):
                self.coming.work()
        return out

    def _next_up(self) -> Coming | None:
        """The floor above this one, to be made, if it's one that is."""
        mode, storey = GAME_MODES[self.world.mode], next_floor(self.world.map.storey)
        if not (mode.runs and self.config.generated and storey in SCHEDULE):
            return None
        return Coming(self.run_seed, storey, alone=not mode.classes)

    def _next_input(self, client: Client) -> PlayerInput:
        if client.inputs:
            message = client.inputs.popleft()
            # Don't let a backlog stand: it would be lag for good, since one
            # input is used a tick and one arrives a tick. Merge the excess.
            while len(client.inputs) > self.config.input_slack:
                message = merge_inputs(message, client.inputs.popleft())
            client.ack = message.seq
            client.last_input, client.held_for = message.input, 0
            return message.input
        if client.last_input is not None and client.held_for < self.config.hold_ticks:
            client.held_for += 1
            return client.last_input
        return idle_input(self.world.players[client.player_id])

    def _new_floor(self, storey: str, out: Outbox) -> list[Event]:
        """The lift's arrived: everyone on to the next floor. Clients get
        the map before the first Update of it."""
        log.info("on to floor %s", storey)
        if not self.team and GAME_MODES[self.world.mode].runs:
            self._set_off()
        team = [*self.world.players.values(), *(d.state for d in self.departed.values())]
        if self.coming is not None and self.coming.storey == storey:
            map_text = self.coming.map_text({p.role for p in team if p.role != NEWB})
        else:
            map_text = floor_map_text(storey)
        for gone in self.departed.values():
            gone.moved = True
        arrived = arrive_on_floor(self.world, map_text, world_seed(self.run_seed, storey))
        return self._move_to(map_text, arrived, out)

    def _set_off(self) -> None:
        """The team's fixed, for the run: everyone aboard, and anyone who
        dropped out moments ago and had a class (if there are any)."""
        self._forget_departed()
        classes = GAME_MODES[self.world.mode].classes
        self.departed = {
            name: d for name, d in self.departed.items() if d.state.role != NEWB or not classes
        }
        self.team = {c.name.casefold() for c in self.clients.values()} | set(self.departed)
        log.info("run %d; the team: %s", self.run_seed, ", ".join(sorted(self.team)))

    def _run_due(self) -> bool:
        """Time for a new run? The last one's over and its pause up, or
        everyone's gone, for longer than they've got to rejoin."""
        if run_over(self.world):
            return self.world.tick >= self.world.over_until
        if self.empty_since < 0 or not GAME_MODES[self.world.mode].runs:
            return False
        rate = self.config.sim.tick_rate
        left = round(self.config.rejoin_seconds * rate) - (self.ticks - self.empty_since)
        if left > 0 and left % (EMPTY_LOG_SECONDS * rate) == 0:
            log.info("nobody here: a new run in %d s", left // rate)
        return left < 0

    def _new_run(self, out: Outbox) -> list[Event]:
        """Back to the start floor, everyone new to it (shared/runs.py)."""
        self.run_seed = next_seed(self.run_seed)
        log.info("a new run: %d", self.run_seed)
        self.empty_since = -1
        self.team.clear()
        self.departed.clear()
        fresh = start_run(self.world, self.start_text, world_seed(self.run_seed, START_FLOOR))
        return self._move_to(self.start_text, fresh, out)

    def _move_to(self, map_text: str, world: World, out: Outbox) -> list[Event]:
        """Everyone's in `world` now, built from `map_text`."""
        self.map_text, self.world = map_text, world
        self.coming = self._next_up()
        self.last_snapshot = None  # the old floor's: nothing to send a change from
        for pid, client in self.clients.items():
            out[pid].append(NewFloor(self.map_text))
            client.keyframe = True
            # Inputs meant for the old floor don't play out on this one.
            client.inputs.clear()
            client.ack = client.newest
            client.last_input, client.held_for = None, 0
        return drain_events(self.world)
