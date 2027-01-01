# OK Doomer: design

A Doom-style shooter in Python for home LAN play (Fedora and Windows clients,
Raspberry Pi 5 server), with co-op, deathmatch and a level editor. Set in a
1980s office block. This file is the engine and code design; the setting,
characters, enemies and furniture are in [GAME.md](GAME.md); level design
rules and limits in [LEVELS.md](LEVELS.md). The Python
package is `ok_doomer` (the project name, `ok-doomer`, with the hyphen a
module name can't hold).

## Architecture

- **Server** (Pi 5): authoritative. Owns player positions, health, scores and
  hits. Never renders. asyncio TCP, JSON lines, 60 Hz fixed tick.
  `TCP_NODELAY` on every socket.
- **Clients**: render locally with pygame-ce (numpy for per-pixel maths,
  numba to compile the ray casting).
  They send inputs and receive state snapshots. Never pixels.
- **Model/view/input separation**: `ok_doomer/shared` holds the map, player state
  and collision. It is standard library only (no pygame, no numpy), so the
  server runs it unchanged. `tests/test_architecture.py` enforces this.
- **One code path for input**: `PlayerInput` -> `step(world, inputs)`
  (`shared/sim.py`) -> new world state. Networked play calls it on the
  server (and later on the client for prediction). The client game loop
  talks to a `GameSession` Protocol, so swapping `LocalSession` for a
  `NetworkSession` doesn't change it.
- **Single-player runs the server in-process** (decided for milestone 3, as
  Quake III and Minecraft since 1.3 do): `LocalSession` becomes a thin
  wrapper round the same `GameServer` core the Pi runs, joined by a direct
  in-memory link instead of a socket (no JSON). One code path for spawning,
  floor changes and pickups, so single-player exercises the multiplayer
  code. Hosting from the game is the same plus a TCP listener; the
  dedicated Pi server is the same core with no client in it. [built:
  `client/local.py`: `LocalSession` is a `NetworkSession` on a
  `LocalLink`, the server ticking in lockstep, one tick per input sent;
  it plays to the same numbers as calling `step` directly (tested), and
  costs ~0.2 ms a tick more (a snapshot each way, the predictor).]
- **Fixed timestep**: the model advances in fixed steps (`shared/timestep.py`).
  Rendering runs as fast as it can and interpolates the camera between the last
  two simulation states, so a 60 Hz simulation looks smooth on a 144 Hz screen.
- **Collision**: the player is an axis-aligned square (half-width 0.25 cells),
  moved one axis at a time, which gives wall sliding for free. Moves are
  sub-stepped so nothing can tunnel through a wall.

## Code design rules

The aim is that adding a feature (a weapon, a pickup, a door, a game mode)
means adding a module and registering it, not editing a dozen files.

1. **Dependencies point one way**: `client`, `server` and `editor` import
   `shared`; `shared` imports nothing of theirs. The client also imports
   the server's core (`server/game.py`, for single-player in-process);
   the server never imports the client. Enforced by
   `tests/test_architecture.py` (extend it as packages are added).
2. **Data and logic are separate.** State is plain typed `@dataclass(slots=True)`
   objects. Behaviour lives in functions that take state and return or mutate
   it. No god-objects with fifty methods.
3. **The simulation is deterministic and side-effect free.** `step(world,
   inputs)` (fixed `dt` from the world's config) touches no clock, socket, file or random module. Randomness
   comes from a seeded `random.Random` stored in the world. This makes it
   testable, replayable, and usable for client prediction.
4. **The simulation emits events, it doesn't call out.** A shot, a death or a
   pickup is appended to an event list (`ShotFired`, `PlayerDied`, ...). Sound,
   HUD, networking and scoring consume events. New consumers never need
   simulation changes.
5. **Registries for things that grow.** Thing types, weapons and game modes
   are looked up by name in a registry (a dict populated by a decorator or an
   explicit table). Adding a pickup = one new definition + one registration.
6. **Interfaces as `typing.Protocol`, not base classes.** e.g. an
   `InputSource` (keyboard, network, bot), a `Transport` (local, TCP). Swap
   implementations without inheritance trees.
7. **Wire format is defined in one place.** Every network message is a typed,
   frozen dataclass in `shared/protocol.py` with explicit `to_dict` /
   `from_dict`, plus the protocol version. Nothing else builds JSON by hand.
8. **Config is data.** Tunables (speeds, tick rate, resolution, key bindings)
   live in typed config dataclasses, loadable from TOML (`tomllib`), not as
   magic numbers scattered through the code.
9. **Logging via `logging`**, never `print`, outside CLI entry points.

### Deliberately not doing

- **Full ECS (entity-component-system).** It pays off with thousands of
  entities and many combinable behaviours. We'll have tens of entities, and in
  Python an ECS mostly adds indirection. The registry + event approach gives
  the extensibility without that cost. Revisit if entity behaviours start
  combining in awkward ways.
- **Plugin loading, dependency-injection frameworks, abstract factories.**
  Plain functions and Protocols are enough at this size.

### Tooling

- `ruff` for lint and formatting, `mypy --strict` for types, `pytest` for
  tests. All three must pass before a commit; CI runs them on Linux and
  Windows with Python 3.13, and on Linux with the newest Python too
  (3.15, added 18 Dec 2026: an up-to-date Fedora's, so a break shows in
  CI before it shows on a player's machine) (`.github/workflows/ci.yml`).
- Every public function is type-annotated. Tests sit alongside every module in
  `shared` and `server`; rendering is checked by rendering to PNG.

## Networking

- **Who does what.** The server owns the one real `World`: each tick it
  takes every client's queued input, runs `step`, and sends each client a
  snapshot and the tick's events; it decides anything two players could
  disagree about (who got the cup, hits, when the lift goes, the next
  floor), and handles joins, ids and timeouts. The client reads input and
  sends one input per tick, keeps a copy of the world (built from the map
  the server sent, its changing state overwritten from each snapshot),
  renders from it, and turns events into the HUD and sound; it decides
  nothing. Keeping a whole `World` on the client means every renderer
  helper works unchanged, and prediction is `step` run on that copy.
- **Inputs are per tick, numbered, and queued** on the server, one used per
  tick. "Use" is a press (this tick held, last tick not: `use_held`), so a
  server that kept only each client's latest input could lose a tap
  shorter than a tick. A player whose input hasn't arrived gets
  `sim.idle_input` (stands still, keeps their view and crouch); the server
  may repeat their last input instead.
- **Snapshots, measured**: the whole changing state of `office.map` with 4
  players is ~1.2 KB of JSON (12 doors, 10 cubicle doors, 12 pickups); at
  60 Hz to 4 clients ~2.3 Mbit/s, fine on a LAN. (Co-op, with three Drones
  at ~70 bytes each and 14 pickups: ~1.5 KB, ~2.9 Mbit/s; 8 Dec 2026.
  With a dozen Drones, 10 Dec 2026: ~2.1 KB, ~4 Mbit/s, their floats sent
  to 0.001 (`snapshot.DRAWN_DIGITS`: clients only draw enemies; full
  digits were ~2.3 KB moving). Deltas still not needed on a LAN.) So full snapshots first;
  deltas since 18 Dec 2026 (below, "Sending less": an idle floor's tick is
  72 bytes, not 2.6 KB). A tick with 4 players took 0.58 ms
  on the cloud VM (budget 16.7 ms); a Pi 5 is perhaps 2-3x slower.
- **Snapshots** (`shared/snapshot.py`): only what changes in play. The
  client builds its own `World` from the map the server sent, so a
  snapshot's doors, pickups, switches and dispensers go positionally (each
  a row of its changing fields, in map order); players go whole, with ids,
  as they join and leave. `capture(world)` and `apply(world, snap)`
  (players updated in place, so a session holding one sees it move).
  Each entity type's fields are listed as `STATE` (sent) or `FIXED` (by
  the map: a lift's `here`, a cubicle's `locked`); the tests check every
  field is listed, that every field play changes is sent (a run that uses
  every switch, dispenser and door, the lift arriving), and that a fresh
  world given a snapshot then plays on identically. Not sent: `rng` (the
  server's alone), events (alongside, in the same message). Projectiles
  and enemies go whole too, with ids (from `World.next_id`, never reused
  on a floor: enemies take the first, as the world's built).
  815 bytes of JSON for `office.map` with 4 players, before rounding.
- **The protocol** (`shared/protocol.py`, version 15: 2 added join events,
  3 LAN discovery, 4 chat, 5 combat's player fields, 6 weapons (held, in
  hand, ready; fire and a weapon key), 7 ammo and projectiles, 8 looks,
  9 deathmatch rounds, 10 hit heights by pose, 11 enemies (in snapshots;
  their hurts and deaths), 12 an enemy alerted, 13 an enemy's swing,
  14 fists, a weapon key held (one press, one switch) and how hard a
  hit shoved an enemy, 15 deltas (an `Update` carries a `Snapshot`
  whole, as `"snapshot"`, or a `Delta`, as `"delta"`), 16 zlib after the
  handshake (the framing: no message changed, the fingerprint is 15's),
  17 a server password (`Challenge`, `Answer`; `GameInfo.password`);
  bumped whenever the
  wire format changes, so different code refuses at once with both
  versions rather than half-working: a version 1 server, from before
  join events, let newer clients in and they never heard who came and
  went. `schema_fingerprint()` hashes every message, event and field,
  and a test pins it to the version): `Hello(version,
  name)` -> `Welcome(player_id, mode, config, map_text)` or `Reject`;
  then `Input(seq, input)` from the client each tick and `Update(ack,
  snapshot, events)` from the server each tick; `Say(text)`, chat, from
  the client whenever (version 4), which the server tidies (printable
  ASCII, 80 characters), limits (4 in 5 s a player, more dropped) and
  passes to everyone, the sender too, as a `Chat` event; `NewFloor(map_text)` when
  the lift arrives; `Bye(reason)` either way. One JSON object a line, a
  `type` key; `encode` and `decode` are the only way in or out. The
  config goes in the welcome so `step` runs the same on both sides.
  Events convert by walking the `Event` subclasses: a new event needs no
  protocol change. Only the class its module holds counts: `dataclass(
  slots=True)` makes a new class, and the one it started from lingers
  among the subclasses, same name, until it's garbage-collected; decoded
  as that twin, an event failed every `isinstance` (the HUD said nothing
  of a networked `Dispensed`; single player, which doesn't decode, was
  fine). Everything decoded is checked (a client's data is
  untrusted): malformed is a `ProtocolError`, never a crash; numbers in
  inputs must be finite (NaN, `Infinity` and `1e999` refused: a NaN angle
  would spread through the world); lines over 1 MB are refused. An
  `Update` of the ground floor with 4 players, moving, is ~1.2 KB (~2.1 KB
  in co-op, with its dozen Drones).
- **The server core** (`server/game.py`, `GameServer`): no sockets, no
  clock. The transport calls `join(hello)` (a `Welcome`, or a `Reject`:
  wrong version, full), `receive(player_id, message)` and `leave`, and
  `tick()` at the tick rate, which returns what to send whom (each
  client's `Update`, same snapshot and events, its own `ack`). Inputs:
  one queued input used per tick; more than `input_slack` (2) left
  waiting are merged into it (the later one's movement, a press of use
  or jump from either), since one arrives and one's used each tick, so a
  burst would otherwise stand as lag for good (measured: a 1.5 s first
  frame left 6 queued, 152 ms from key to screen; merged, 52 ms); the
  client also sends at most 2 inputs a frame; repeats and stale ones (seq not newer)
  ignored; the queue capped (`input_queue`, the oldest dropped, so a
  flooding client can't build up lag); a client with none queued has
  their last input repeated for `hold_ticks` (6: 100 ms, smoothing
  jitter), then stands still (one who dropped off doesn't walk on).
  Timeouts count the server's own ticks (`GameServer.ticks`: the world's
  start again on each floor), `timeout_seconds` of silence. The lift
  arriving: `NewFloor` to everyone, then the new floor's first `Update`;
  inputs queued for the old floor are dropped (and acked). Each tick's
  world goes as a delta against the last tick's snapshot
  (`GameServer.last_snapshot`), worked out once for everyone; a client
  flagged `keyframe` (just joined, or a new floor) gets it whole. A
  joiner's `update_for` (single player's first, taken between ticks)
  leaves them flagged: the next tick's delta is against a snapshot from
  before they were in it. Player ids are
  never reused. Names tidied (spaces collapsed, 16 characters, never
  empty). Settings in `server/config.py` (`ServerConfig`).
- **The transport** (`server/net.py`, `TcpServer`; run with `python -m
  ok_doomer.server`): asyncio, one thread, so the `GameServer` is never
  touched by two things at once. `TCP_NODELAY` on every socket (Nagle's
  algorithm would hold small packets back to batch them); a `Hello`
  within 5 s; anything that won't decode ends the connection with a
  `Bye` saying why; a client whose unsent data passes 1 MB is dropped
  (it can't keep up). After the `Welcome`, each way is a zlib stream
  ("Sending less", 3): a `Deflater` per client (a tick's messages to it
  packed together) and an `Inflater` per connection. The tick loop ticks by the loop's monotonic clock,
  each tick due `dt` after the last (no drift), skipping ahead after a
  stall of more than 8 ticks. SIGTERM (systemd stopping it) and Ctrl+C
  stop it cleanly, a `Bye` to everyone.
- **Bots** (`ok_doomer/bot`, `python -m ok_doomer.bot --connect HOST:PORT
  --count N`): standard library and `shared` only, asyncio, many to a
  process. A `WorldMirror` (`shared/mirror.py`: the client's copy of the
  world, built from the `Welcome`, kept in step by `Update` and
  `NewFloor`, numbering inputs and noting the `ack`) and a brain
  (`bot/brain.py`, `Wanderer`: walk ahead; stuck for 10 ticks, press use
  and turn a random way). The game client's `NetworkSession` uses the
  same mirror. A bot talks through `bot.client.Link` (asyncio: the
  handshake, then compressed both ways), which the tests that speak to
  a server by hand use too. The mirror keeps the last whole snapshot (`WorldMirror.snapshot`),
  patches it with each delta and applies the result; a delta that
  doesn't fit (another base, a row that isn't there) is a
  `ProtocolError`, and the game client ends the game with "out of step
  with the server" (every delta after it would fail too).
- **Load, measured** (the cloud VM, bots in the same process as the
  server): 60 ticks/s held at 4, 8 and 16 bots; tick median 0.96 / 1.32 /
  2.37 ms, p99 1.28 / 2.38 / 7.33 ms; sent 2.1 / 5.5 / 16.4 Mbit/s.
  Bandwidth grows with the square of the players (each update carries
  every player, to every client): fine on a LAN at 8. Again 19 Dec 2026,
  after "Sending less" (the ground floor in co-op, Wanderer bots, real
  TCP on localhost, counted at the server's `Deflater`): still 60
  ticks/s, tick median 0.84 / 1.34 / 2.03 ms; the server sends 0.31 /
  0.98 / 2.98 Mbit/s before compression and **0.09 / 0.32 / 0.99**
  after (17-23x less than above); all the bots' inputs in, 0.30 / 0.60
  / 1.20 to 0.03 / 0.05 / 0.10. Measured by a script in the session,
  not kept in the repository.
- **Server CPU, cut ~3x** (profiled, then measured; a tick's work, 8 / 16
  players: 2.02 / 4.56 ms before, 0.69 / 1.46 ms after). Two-thirds of
  the simulation was collision checking every player against every desk
  and door on the floor: `sim.move_player` now keeps only obstacles,
  doors and cubicle doors within reach of the move (conservative; tested
  bit-identical to unfiltered over 3,000 moves aimed at all three, and
  each too-tight filter fails it). Encoding was a third of the rest, the
  same snapshot once per client: `protocol.Encoder` encodes a tick's
  shared snapshot and events once and splices on each client's `ack`
  (byte-identical to `encode`). Not done then: rounding floats on the
  wire (would make the client's world differ from the server's by
  rounding, so prediction would correct every update) or deltas. Both
  since done the other way ("Sending less"): deltas, and players'
  positions rounded in the simulation itself, so both sides hold the
  rounded number.
- **Sending less** [steps 1-4 built 18-19 Dec 2026, `claude/netcode`; decided 11 Dec 2026, the user: "I am all for
  cheaper/efficient data use wherever possible"]. Bytes on the wire are
  worth cutting even where a LAN doesn't need it: the same game should
  play over the internet and on poor Wi-Fi. What prompted it: every
  snapshot carries every enemy, dead ones too, though a corpse never
  changes (~56 bytes a Drone a tick, 60 times a second, to each client:
  40 killed on a floor is ~130 KB/s per client of bodies lying still).
  In order:
  1. **Deltas: send what changed since the last tick** [built:
     `snapshot.delta`, `snapshot.patch`, `Delta`, `Rows`]. The connection
     is TCP: every message arrives, in order, so a client always holds
     the snapshot of the tick before. A delta against it needs no acks
     and no history of what each client has (Quake III over UDP kept
     both, since its packets could be lost), and it's the same for every
     client, so `protocol.Encoder` still encodes a tick once. A full
     snapshot (a keyframe) only to a client that's just joined and after
     `NewFloor`. Each section as rows: positional ones (doors, pickups,
     switches, dispensers, cubicle doors) as the indices that changed;
     ones by id (players, enemies, projectiles) as the ids changed, rows
     new (whole), and ids gone (and their order, only if it isn't the
     old one less the gone then the new: it never is today, but the
     patch must be exact). A changed row goes as only its changed
     fields: `[key, field, value, field, value...]` (a running player
     is `[1, 2, 16.275108001239055, 3, 9.5]`, not 21 fields). A corpse,
     a shut door, a pickup on the floor: nothing; nothing at all
     changed is `{"base":N,"tick":N+1}`. The client (`WorldMirror`) keeps the last
     whole snapshot, patches it with each delta and applies the result
     as now, so `apply`, prediction and reconciling (which compare
     against the latest snapshot's own player, changed or not) stay as
     they are; lossless, so nothing drifts. Tests:
     over a run that changes everything (the snapshot tests' run), a
     keyframe then deltas leaves the client's world identical to full
     snapshots every tick; a fresh client after a keyframe plays on
     identically; a delta for an unchanged world is (near) empty
     (`tests/test_delta.py`). Single player gets deltas too (as objects,
     never encoded: the in-memory link), so it runs the same path as
     multiplayer.
     **Ready for UDP** (13 Dec 2026: internet play may move to UDP,
     below): each delta names the tick it's against (`base`), and the
     code is a pair that doesn't care which base it's given,
     `delta(old, new)` and `patch(old, delta)`. Over TCP the base is
     always the tick before; over UDP it would be the last snapshot the
     client says it has (so a lost packet costs nothing: the next delta
     is against what did arrive), with only the choice of base to change.
  2. **Measure** [18 Dec 2026, the cloud VM]. The server benchmark
     (`python -m ok_doomer.server.bench`, its worst case: two players
     running and firing, every Drone chasing) now shows the keyframe and
     the delta each tick sends: 12 Drones 2.0 KB whole, 0.50 KB a delta
     (p90 0.61); 48 Drones 3.9 KB, 0.98 KB (p90 1.16). The snapshot's
     share of the tick got cheaper too (48 Drones: 0.64 ms to 0.40;
     encoding less outweighs working out what changed). An idle ground
     floor, 4 players standing: a keyframe of 2.6 KB, then 72 bytes a
     tick (only the message's envelope). In the worst case's 0.53 KB,
     the moving Drones are ~210 bytes, staples in flight ~115, the
     players ~63 (their positions' 17 digits then: step 4). The bot
     load test: re-run after compression (above, "Load, measured").
  3. **A compressed stream per connection** [built 19 Dec 2026;
     protocol 16]. zlib, one stream each way for the connection's life
     (`protocol.Deflater`, `Inflater`), flushed (`Z_SYNC_FLUSH`) after
     each batch of messages, so each arrives whole: JSON's repetition
     compresses well, and the dictionary carries over from message to
     message, which compressing each alone loses. The `Hello` and the
     `Welcome` or `Reject` stay plain lines, so a client of other code
     still hears why it can't join; everything after is compressed. The
     server packs a tick's messages to a client together: the tick's
     JSON is still encoded once (`Encoder`), compressed once per client.
     The level, measured (zlib's 1, 6, 9): 6, its default: updates ~3.7x
     smaller (the benchmark's worst case 444 bytes to 120; 4 players
     wandering 291 to 92), inputs ~5x (164 to 33), at 12-18 us a message
     to compress (16 clients: ~0.3 ms of a tick's 16.7) and 1-2 to
     inflate; 1 left ~20% more bytes, 9 took twice the time for 2% less.
     A zlib bomb (a few KB that inflate to gigabytes) can't fill memory:
     `Inflater` inflates 64 KB at a time and refuses a line past
     `MAX_LINE`. Found on the way: the game client read the `Welcome`
     through one buffered reader and started a new one for the rest,
     so an update in the same packet as the `Welcome` could be lost;
     `Connection` now goes on with the same reader (a test fails the
     old way). Then, only if a measurement calls for it: a binary
     encoding behind `shared/protocol.py` (what's left is ~1 Mbit/s
     from the server at 16 players). Not planned: a lower send rate (remote players are drawn
     between snapshots 3 ticks behind; fewer snapshots means drawing
     further behind, a gameplay cost) or rounding players' positions on
     the wire alone (prediction would restart from a number the server
     doesn't hold: a "correction" every update, sub-millimetre and unseen,
     but it blinds the corrections count, the tests' check that both
     sides agree; and a hair inside a wall could slide differently).
  4. **What the simulation sends, rounded where it's worked out** [built
     19 Dec 2026; the user: "Why 17 digits for player location? Seems too
     accurate?", then "All positional info needs to be rounded"]. Every
     float `json` writes is Python's `repr`, the shortest decimal that
     gives back the same double: after a few ticks' arithmetic, 16 or 17
     digits. Now each is rounded to 4 places (`shared/rounding.py`,
     `DIGITS`, `kept`) in the code that changes it: a player's `x`, `y`,
     `z` and `z_velocity` after each move (`sim._walk`) and the view's
     angle and pitch (`sim._steer`; an angle that rounds to a full turn is
     0); a staple's start and speed (`projectiles.launch`, which the
     client's stand-ins share) and its position each tick
     (`projectiles.flight`); how far each door, cubicle door and lift car
     has gone (`doors.update_doors`, `cubicles`, `sim._ride`), the lift's
     `arrive_in` and the ride's clock. The server and the client's
     prediction run the same code, so the server holds the short number,
     the snapshot is exactly its state, and prediction stays exact (its
     tests still demand no corrections). Enemies are the exception, as
     before: clients only draw them, so they're rounded on the wire
     (`snapshot.DRAWN_DIGITS`, 3 places) and the server's AI keeps every
     digit; Drones are the only enemy, and every enemy's row goes that
     way. `tests/test_rounding.py` checks every float in every snapshot
     over the run that uses everything, a fight and a lift ride: a new
     float field not rounded fails it (it fails with the staples' or the
     doors' rounding taken out). What it costs: each tick's increment
     loses what rounding drops, under 0.1% of walking speed (0.2%
     crouched, by direction: ~2 cm short over 10 s), up to 0.2% of a
     door's or the ride's timing (a tick at most over the 2.5 s ride),
     and a direction within 0.05 degrees of an axis loses its sideways
     part. And a catch, found by a test before the fix (walking into
     Drones and furniture from all round): `move_box` lets a box that's
     already inside something walk out (for one spawned there), and
     rounding could leave a player 0.00005 inside the Drone that stopped
     them (contact on a Drone or a rotated screen has every digit), so
     they walked on into it. Within `collision.TOUCH` (0.0001) of an
     obstacle or thin wall now counts as outside it; cells and the map's
     furniture stop a box on a short decimal, which rounding moves by a
     float's last digit, so they keep their 1e-9. Measured: 4 players
     wandering on the ground floor, their part of a tick's delta 442
     bytes to 210, the whole update 525 to 294 (zlib stream: 181 to 93);
     the benchmark's worst case (12 Drones chasing, staples flying) 533
     to 468 (staples 115 to 72, players 63 to 41, doors 38 to 26: the
     Drones' ~208, already at 3 places, are most of what's left).
- **Password and flood limits** [built, `claude/netcode`, 20 Dec 2026,
  protocol 17; asked for by the user 13 Dec 2026; were Internet, step 5
  (a) and (c), worth having on a LAN too]:
  - *A server password* (`shared/password.py`; optional: the server's
    `password` setting, `--password` or the environment's
    `OK_DOOMER_PASSWORD`, which other users of the machine can't read as
    they can a command line; HOST GAME's PASSWORD line). Never sent as
    itself. The server makes a random salt when it starts and stretches
    the password with scrypt once (2^14 rounds, 16 MB, ~40 ms): the key.
    To a Hello it answers `Challenge(salt, nonce)`, a nonce fresh for the
    connection; the client stretches what it was given the same way and
    answers `Answer(hmac_sha256(key, nonce))`; the server compares
    (`hmac.compare_digest`, constant time). So nothing to sniff, a
    recorded answer useless on another connection, and a recorded
    handshake costs scrypt per password guessed offline (it's what a LAN
    eavesdropper could try). The server pays one HMAC per join, so
    joins can't be used to load it. Wrong: `Reject("wrong password")`
    (`WRONG_PASSWORD`, which the client acts on). The start screen asks
    for it when a server challenges, or first when LAN discovery says one
    is needed ("PASSWORD" on its line); a password that worked is kept in
    memory for REJOIN, never saved (a file of passwords is worth
    stealing; typing it again after a restart is the cost). Bots take
    `--password` or the environment too. Not encryption: the game after
    the handshake is in the clear, and a man in the middle could relay a
    handshake and take the connection over; for the internet, that's TLS
    or DTLS (below), and the challenge works inside either.
  - *Flood limits* (`server/limits.py`, applied by `server/net.py`;
    numbers in `ServerConfig`): a client's line at most `max_line` (4 KB:
    an input is ~150 bytes; only the server sends big ones, maps), before
    joining and after (the Inflater's cap), longer ends the connection; a
    token bucket per client of `messages_per_second` (120, twice the
    inputs an honest one sends) and `message_burst` (120, for TCP
    delivering a stall's backlog at once): past the bucket, messages are
    dropped quietly, and a second burst past it (sending well over the
    rate for seconds) disconnects, "flooding". Inputs past the queue and
    chat past `chat_burst` were already dropped. Connections open from
    one address `per_address` (4) and handshaking at once `max_pending`
    (16), refused with a Reject saying which; the Hello and any Answer
    within `handshake_seconds` (3); `wrong_passwords` (5) from one
    address in `wrong_password_window_seconds` (60) and it waits until
    the oldest is out of the window. Each refusal logged once a minute
    per address and reason, a joined client's odd messages and dropped
    chat once, not once a message.
  - *For the internet* (when that milestone comes): the challenge carries
    over to UDP unchanged, and there also proves the client is at the
    address it claims (no replies aimed at a spoofed one). Limits by
    address assume one machine an address, true on a LAN; on the
    internet many players can share one (carrier-grade NAT, a
    university), so one guessing passwords would lock out the rest
    behind it: `per_address` and the lockout want loosening there, or
    keying on something else once there are accounts or tokens. 4 KB
    lines are already more than a ~1200-byte UDP packet: the line cap
    becomes the packet size.
- **Internet play** [planned, its own milestone (the user, 13 Dec 2026),
  after netcode; its place in the order not yet decided]. Today it works
  over a private network (Tailscale and the like: Internet, step 5) with
  nothing to build. What the milestone is for is the link itself: over
  TCP one lost packet holds up everything behind it until it's resent (a
  round trip or more: a visible hitch), though a newer snapshot would
  make the lost one worthless. Fast shooters use UDP for that reason
  (Quake, Source). Likely shape, to confirm by measurement first (the
  lag proxy's `--loss` on TCP, then the same with UDP):
  - Snapshots unreliable, as deltas against the client's acknowledged
    base (above); a client that falls too far behind gets a keyframe.
  - Inputs sent with the last few repeated in each packet, so a lost
    one is covered by the next.
  - What must arrive (joins, chat, the tick's events, a new floor's map)
    on a small reliable channel over the same socket: numbered, resent
    until acknowledged (as ENet or QUIC do; a library only if a pure
    Python one is small and maintained, else our own).
  - Packets kept under ~1200 bytes (below the internet's usual MTU, so
    nothing is fragmented): deltas and compression are what make that
    possible, so netcode comes first.
  - A connection handshake with the challenge above (built: "Password
    and flood limits"; also stops spoofed addresses being used to aim our
    replies at someone else).
  - Then what a public server needs (Internet, step 5): TLS or DTLS if
    anything secret is sent, the server as a sandboxed service, one port
    forwarded. A relay (players without an open port) only if asked for.
- **The game client on a server** (`client/network.py`; `python -m
  ok_doomer.client --connect HOST:PORT --name NAME`): a `Connection` (a
  plain socket, `TCP_NODELAY`; a reader thread blocks on it, inflates
  ("Sending less", 3) and queues each message, since the game loop is
  pygame's, not asyncio's) and a
  `NetworkSession`, the same `GameSession` interface as `LocalSession`.
  It sends one input per tick (its own `FixedTimestep`), drains the queue
  once a frame onto a `WorldMirror`, and keeps players' poses in a short
  history on the server's timeline (tick x dt: receipt times bunch up
  when two updates land in one frame). It predicts you (below; without prediction, you're
  drawn 1 tick behind the newest snapshot, the server's word), and draws
  others 3 ticks behind (50 ms, room for jitter), interpolating between the snapshots
  either side, angles the short way round, never extrapolating. Other
  players are drawn as `office_worker` (`client/sprites.py`): a voxel
  model baked into 16 views (white shirt, red tie, navy trousers, a dark
  quiff; ~1.8 m), turned by the player's angle, so you see their back as
  they walk away. One look for everyone until the characters (GAME.md)
  are drawn. Posed (`client/people.py`): standing, a 4-pose walk (left
  foot forward, passing, right forward, passing; arms against the legs),
  crouching and jumping, each a model baked to its own 16 views and
  sprite name. Legs and arms are straight segments swung from hip and
  shoulder; the crouch leans the upper body 30 degrees about the hip (a
  resampled rotation: a shear would keep its height); smoothed normals
  (`VoxelModel.smooth`) stop staircase slopes shading in stripes. The pose
  is picked by `client/animation.py` (`Stride`): the walk advances by
  distance (`STRIDE_CELLS`, a cycle per cell, set by eye: the game moves
  at ~7x a real walk), so feet keep pace, a blocked player stops
  mid-stride, backwards runs it backwards; standing after 4 still frames.
  From the interpolated positions: nothing new on the wire. The crouch is
  33 voxels against the game's crouch height of 27 (a big head; a lean
  steep enough looks like falling): decide hit boxes with 3b. It shows:
  the reception counter's ledge (0.425) hides a crouched player's body
  (0.42) but not the sprite's head (0.52), which gets a name over it. The server
  going away or saying `Bye` ends the game (`GameSession.ended`).
- **A bad network on one machine** (`server/lagproxy.py`, `python -m
  ok_doomer.server.lagproxy --to HOST:PORT --listen 5030 --lag 30
  --jitter 10 --loss 1`): a TCP proxy delaying each direction by `lag`
  plus up to `jitter` ms. By TCP's rules: nothing lost or reordered; loss
  is a stall of 200 ms (about TCP's shortest resend delay) holding up
  everything behind it, as head-of-line blocking does. A separate
  process, so the server keeps no test-only paths.
- **Help** (F1 in the game; `client/help.py`): over the game, darkened
  (it goes on behind: not a pause), CONTROLS from the key bindings (so a
  rebound key shows as it is), the toggles (F1 help, F2 scoreboard, F3
  stats, Tab map, backquote console: `ControlsConfig`, rebindable, as
  laptops often need Fn for the F keys) and the fixed keys (F11, Esc).
  Who's playing is the scoreboard's (F2; Combat, step 10). Each game
  starts with "PRESS F1 FOR CONTROLS" (the help key, as bound) for 6 s.
  F12 is kept free for a screenshot key.
- **The boss's PC** (27 Dec 2026, `claude/dos-pc`; `client/deskpc.py`,
  `client/dos.py`): tap E at its lit screen, from its screen's side, and
  the view leans in to it (0.35 s, the picture only), then the monitor
  fills the frame: a pretend DOS (no emulator: a few commands over a dict
  of files, `DISK`, where more jokes go). Esc or EXIT gets you up. The
  client's alone, nothing on the wire: the server sees you standing
  still, the game goes on, and being hurt, dying or being shoved off has
  you out at once. A *tap* (E let go within 0.3 s), since holding E there
  is the IT Guy's download. The painted screen is kept until its text or
  cursor changes (~3 ms to paint, ~0.01 ms kept).
  **A game on it** [planned, after the generator]: a mini-level in our
  own engine, not real Doom (decided 28 Dec 2026, the user: real Doom
  was too much complexity): Open work, "The game on the boss's PC".
- **Network stats** (F3 in the game, with the fps; `NetworkSession.net_stats`): round
  trip (an input sent to the update confirming it, median of 60: wire,
  plus the waits for a tick at each end), jitter (spread of the gaps
  between updates), updates a second, inputs unconfirmed, prediction
  corrections. All measured by the client: nothing extra on the wire.
- **Who's here.** The server tells everyone when someone joins or leaves
  (`PlayerJoined`, `PlayerLeft` with why: quit, timed out, lost
  connection), as events: the HUD says "Bob joined", "Bob timed out"
  (your own joining isn't news); on joining, "Here: Bob, Cath" (from the
  first update; anyone joining in that same tick is in it, not news
  twice). HUD messages stack, up to 6 (`max_messages`), each for its own 3 s, so bots
  joining together all show (it was one line, the newest replacing the
  last). Messages are drawn into the frame like the names: the 5x7 font
  (`pixelart.FONT_5X7`, capitals, digits, the punctuation messages use;
  completed from the lobby sign's letters, which are unchanged), green on
  black panels (`message_scale`), down the left from the bottom, the newest
  lowest, wrapped short of the middle (the user, 27 Dec 2026: across the
  middle they hid the fight; only a floor's name and "complete" are there). Kept
  short ("+20 staples", "Blue pass", never "picked up") and coloured by
  what they are (`hud.message_colour`): what you got or what happened,
  green; a no (locked, empty, full), red; people (chat, who's come and
  gone, deaths), cream. Hints, what to do next, are amber, under the
  messages on lines of their own (`Hud.say`), so no pickup moves them. A test
  checks every character any message can produce is in the font. All
  the game's words are drawn this way now (no system font): a floor's
  name on arrival (5x7 at twice; the map's name under it unless it says
  the same), the "complete" banner across a black band, the fps and F3
  stats top left, "Click to play" (`Hud.draw_frame`, `hud.draw_text`).
  Behind the words (`hud.PANEL_STYLE`): "shade", the game darkened 15 of
  32 light levels (the frame is 8-bit, so no alpha: the colormap does
  it) with each letter outlined in black; or "outline" (no panel), or
  "solid" (black). Lines stacked (the messages, the meters, a banner and
  its line) are drawn by `hud.TextStack`, which shades the gaps between
  their panels too (as wide as both lines span), so a stack reads as one
  block with the spacing kept. The console's system font is 30 px.
- **The status bar** (`client/statusbar.py`, 8 Dec 2026; GAME.md, The
  status bar): Doom's layout, chosen over a bar laid over the full view
  (the crosshair sat below the middle of what's seen, and the rows under
  the bar were rendered for nothing) and corner panels. The frame stays
  320 x 200; the 3D view is drawn in its top 168 rows
  (`RenderConfig.status_bar`, 32; `RenderConfig.view()` is the config the
  renderer, the held weapon and the benchmark use) and the bar in the 32
  under it. The projection comes from the width (the field of view is
  across), so the shorter view is the same picture with 16 rows less
  above and below: every golden frame, re-stored at 168 rows, was
  checked identical to the middle of the old one, pixel for pixel. The
  saving, timed interleaved: 7-11 % a frame (not the 16 % of the rows:
  the ray casting is per column). What's drawn over the view (messages,
  crosshair, name tags, the automap, the held weapon) goes in its rows;
  the pause menu and help over the whole frame. Passes held moved from
  window-drawn cards to the bar, sampled from the card's own art.
- **Whose news.** Every event goes to every client, but your HUD tells you
  only yours and the team's (`hud.news_for`): someone else at a locked
  door, the cooler or a lift button isn't news to you (a stuck bot
  pressing use was filling everyone's screen); a pass anyone finds is
  ("BOB PICKED UP THE BLUE PASS": the team holds it); joins, leaves and
  the power are everyone's. Everything, everyone's, with who and the
  tick, goes to the console (backquote; `client/console.py`, the system
  font: a debugging tool), and to the log at debug level. Names over heads: the renderer records
  what it drew of each sprite, after walls and desks hid their share
  (`Renderer.seen`: pixels, top row, middle); a name goes just over the
  top of what's seen of someone, if at least a few pixels are and
  they're within 12 cells. Exact, with no depth guessing: a head over a
  desk gets a name, someone behind a wall doesn't. Drawn into the frame
  before it's scaled (chunky, like the rest): the 3x5 pixel font in
  capitals, phosphor green on a black panel, a terminal readout
  (`name_scale`, `name_panel` in the client's `[render]` config).
- **Finding games on the LAN** (protocol 3: `Seek`, `GameInfo`). A client
  asks, by UDP broadcast on 5028 (`client/discovery.py`, `GameFinder`);
  every server that hears answers the asker directly with its name
  (`ServerConfig.name`, else the machine's), floor, map, mode, players
  and TCP port (`server/discovery.py`, started by `TcpServer.start` given
  a discovery port; `discovery = false` turns it off). Asking rather than
  announcing: the list is there as soon as someone looks, and servers
  say nothing while nobody does. Seeks go to 255.255.255.255, each local
  network's own broadcast address (/24 assumed: the standard library
  can't ask for a netmask; on Windows the first can leave by a virtual
  adapter) and 127.0.0.1 (a game on this machine). A game heard two ways
  is listed once (`server_id`), by its LAN address; one silent for 3 s is
  forgotten; one from other code is listed as needing updating (its
  version and name are read before the rest, which may not decode). The
  responder can't be used to flood: datagrams over 1 KB ignored, small
  replies, one address answered at most every 0.2 s. `python -m
  ok_doomer.client --find` lists what it hears. Wi-Fi with AP isolation
  passes no broadcasts: join by address there.
- **Full screen, and freezes.** F11 (or Alt+Enter) switches the window's
  mode in place (`pygame.display.toggle_fullscreen`); rebuilding it
  (`set_mode` again, vsync requested again) froze on Windows going into
  full screen, with no message; switching in place fixed it (confirmed on
  Windows). Rebuilding is kept only as a fallback where switching in
  place fails. A
  freeze can't say where it is, so `client/watchdog.py` does: each frame
  puts a deadline back; none for 10 s and Python's faulthandler writes
  every thread's stack to `hang.log` in the data folder (from a thread of its
  own: it works while the game's is stuck inside SDL).
- **The start screen** (`client/menu.py`; `python -m ok_doomer.client`
  with no map and no `--connect`, which still go straight in): SINGLE
  PLAYER, HOST GAME (below), JOIN GAME (the games found, live, and an
  address to type), YOU (your name, remembered: `client/settings.py`;
  and your look), ABOUT (Packaging, below), QUIT; keys or the mouse, Esc back a
  screen. Green 5x7 text, bare (no panels), on flat navy: the title in
  the middle, the items down the left, a `>` before the selected (the
  others indented to line up). On the right (main and name screens; the
  game list wants the width) one of the game's own objects, picked at
  random, turning once every 12 s (`client/showcase.py`): the Mac SE/30,
  the boss's PC, a cup of coffee, the water cooler, a desk phone; seen
  from 20 degrees above (a fixed angle, so a flat phone shows its top,
  not an edge). Box models, so drawn by the renderer
  itself, in an empty room from 48 points round: each view rendered with
  the object and without, the pixels that differ are the object (the room
  cut away). The camera's distance is guessed from the model's size, then
  measured and put right so its widest view fills 85% of a 120-pixel
  square. Baked on a thread (~0.5-1 s), the first view at once. (An 80s
  office block at night, turning, was tried first: not quite right.) A failed join says why on the
  menu; leaving a game (Esc twice) comes back to it, closing the window
  quits. `Menu` is the state and what keys and clicks do, apart from
  pygame's loop (`run_menu`) and the program (`start`), so it's tested
  without a window. The window is a `Display` (`client/app.py`), shared
  by the menu and the game (`play`). The font gained `>` and `_`; a test
  checks everything the menu writes is in it.
- **Hosting from the start screen** (`client/hosting.py`, HOST GAME): the
  game runs the dedicated server (`python -m ok_doomer.server --name
  "NICK'S GAME" --exit-with-stdin`) as a process of its own and joins it
  over 127.0.0.1, prediction and all. Not the in-process server
  single-player uses (it ticks in step with your inputs; hosting must
  keep real time for everyone) nor a thread of the game's (it would share
  Python's lock with the renderer: another server in-process was
  measured taking a frame from 17 to 30 ms). As a process it has its own
  core, is the server a Pi runs (found on the LAN as "NICK'S GAME"), and
  can't outlive the game: it stops cleanly, telling everyone, when the
  pipe from the game closes, however the game ends (a test kills the
  game outright and sees the server go; without the flag it stays). Port
  5029 if free, else another (discovery says which); a server whose
  discovery port is taken plays on, unfound. Its log:
  `host.log` in the data folder; a failure to start says why on the menu. The
  HUD starts with where others can join ("Hosting: others can join at
  192.168.1.20:5029", 8 s).
- **TCP and JSON lines** are fine on a LAN. Their weakness, head-of-line
  blocking (a lost packet holds up everything behind it until resent),
  matters on the internet, not here. Framing and encoding stay behind
  `shared/protocol.py`, so UDP stays possible. One thing that won't
  carry over as it is: the zlib stream ("Sending less", 3) needs every
  byte, in order, to keep its dictionary, which UDP doesn't promise.
  Over UDP each packet would be compressed alone (with a preset
  dictionary of typical messages, `zlib`'s `zdict`, to get some of the
  gain back): measure then.
- Join handshake: client sends protocol version and name; server rejects on
  version mismatch, with a password challenges (below, "Password and
  flood limits"), otherwise sends the map file text and the player id.
  (No map hash check: the server is the source of the map.)
- Client owns its view angle: turning is instant locally and the angle is sent
  with each input. Movement is server-authoritative.
- Remote players are drawn 3 ticks behind, interpolated between the
  snapshots either side (the game client on a server, above).
- **Client-side prediction of your own movement** [built:
  `shared/prediction.py`, on by default; `--no-predict` to compare].
  Built after testing showed "a little pause before I move": measured, a
  key press took 52-68 ms to show on one machine without it (a tick
  waiting to send, a tick waiting at the server, drawn a tick behind, a
  frame), 17 ms (one frame, as single-player) with it. Each tick the
  input moves a private copy of your player at once (`sim.predict_move`:
  look, walk, jump, fall, never use or pickups: those change the world
  and are the server's); each `Update`, the inputs the server has applied
  (`ack`) are dropped and the rest replayed from where the server has
  you. The same `step` code both sides, so walking, sliding along walls,
  jumping and crouching need no corrections at all (tested up to 200 ms
  each way); a disagreement (a door that opened sooner there, a merged
  input) goes into a drawn offset that fades over 0.1 s (a glide), more
  than half a cell snaps.
- Mid-game join, timeouts and rejoin: built (the server core above;
  Open work, Networking, 2). Finding the Pi without typing an address:
  built (finding games on the LAN, above).
- **Pickups, dispensers and meters are server state** (GAME.md, Pickups).
  The server runs the one deterministic `step`; it decides who touched a
  pickup first, applies damage and coffee's absorption, and hands out from
  dispensers. Clients predict their own movement only, never pickups or
  meters: they wait for the server, so a cup can't vanish for two players
  at once. In the world state:
  - `PlayerState.health` and `PlayerState.coffee` [both there; coffee
    topped up by cups, `pickups.PICKUP_EFFECTS` ({type: {meter: amount}})
    and `METER_MAX`; a full meter leaves a pickup lying; `Refreshed`
    events].
  - `World.pickups`: passes already, with a `taken` flag; coffee cups,
    snacks and the like join them, each pickup type's amounts from the
    thing registry (`health=`, `coffee=`; config as data).
  - `World.dispensers` [built: `shared/dispensers.py`]: per dispenser, its
    type (`DISPENSERS`: the meter, how much a use, the allowance per player)
    and what it has given each player, `{player_id: given}`. Used with E
    (switches first, then dispensers, then cubicle doors, then doors);
    `Dispensed` events,
    with a `reason` when nothing's given ("full", "empty", "no power"). A player who joins later starts with
    the full budget. On the main circuit (the vending machine), it works
    only while there's power.
  - Snapshots carry each client its own meters and budgets (a HUD hint
    when the cooler's nearly dry) and which pickups are gone; events
    (`PickedUp`, `Dispensed`, `Hurt`) drive the HUD and, later, sounds.
  - Deathmatch: pickups respawn (a tick to come back on), budgets refill
    on respawn.
  Build order: the data model now or with networking (so snapshots carry it
  from the start), damage and the HUD meters with weapons (3b).

## Runs [partly built]

How a game goes, from the network's side; it shapes the floor generator.
Choices still open are marked [open].

**Built** (`claude/run-rules`, 28 Dec 2026; `shared/runs.py`, and
`GameServer._new_run`): the shared lives, dying, and a run's end and
restart, on the floors there are. Lives count from the moment the lift
leaves the ground floor, the team counted then: three, and one more for
each player past the first (`lives_per_player`; the user, 28 Dec 2026).
Dying on the ground floor takes none (it takes ammo, as anywhere). The last life lost ends the run for everyone, whoever's still standing; 8 s, then all are back on the
ground floor as Newbs with nothing, their looks kept. Reaching the top of
what's built does the same. The server empty for `rejoin_seconds` (30)
starts a new run too, its log counting down. A map that isn't one of the
building's floors restarts itself. Between runs `World.over_until` is set,
as between deathmatch rounds: nobody moves or is hurt, the enemies and the
lift stop. `World.lives` is in the snapshot. Rejoining on
the same floor keeps your weapons and ammo; left while dead, you're back
at its lobby, the ammo paid.

- **A run** is one go at the game: the starting floor, then a number of
  floors generated fresh for the run, then a boss floor; it ends with the
  boss beaten, or the team out of lives (below). The next go is a new run, new
  floors (a roguelike's word for it, and its shape).
- **The server's states.** (Words: *the start floor* is the hand-made
  first floor, the ground floor; *a lobby* is a floor's lift lobby, where
  you arrive on it.) *Waiting*: on the start floor, where an idle server
  sits and anyone joining arrives. *In a run*: from the start floor's
  lift up to the end. Taking that lift together *is* starting the game
  (no start button: the lift goes when the team's aboard, as between
  floors now); floor 1 of a new run is generated as it rises. The run
  over (won, lost, or everyone gone), the server goes back to waiting on
  the start floor. A hosted game (HOST GAME) starts there the same way;
  the dedicated server (the Pi) idles there.
- **Joining.** The server waiting: you arrive on the start floor, and go
  with the next lift. A run going on with others in it: you can't join it
  (decided 28 Dec 2026, below), only rejoin if you were in it. A run going on with nobody
  left in it: it's abandoned, the server back on the start floor, so a
  newcomer to an empty server always starts fresh, after a grace of 30 s
  (someone whose Wi-Fi dropped can get back in: rejoin, built), the
  server's log counting it down every 5 s while it's empty.
- **The run's state, on the server** (beside `GameServer`; the current
  floor's `World` is one part of it): the run's seed, which floor of how
  many, and what each player carries from floor to floor (health and
  coffee now; weapons and ammo with 3b). It decides what the lift's next
  floor is: generated, then the boss's.
- **Floors generated on the server**, never the clients: from the run's
  seed, by a generator in `shared` (standard library: the server runs it),
  following LEVELS.md's rules, each map checked by `validate.py` before
  it's played; sent as text in `NewFloor`, as hand-made floors are now.
  So every client has the same floor, and a run is reproducible ("run
  41327, floor 3" replays exactly: bugs, and a seed of the week to
  compare). The boss floor can be hand-made, loaded the same way.
  **The seed** [built 31 Dec 2026: `shared/seeds.py`]: up to five digits,
  picked by chance as the game starts (it was 0 unless told, so every
  game had the same chances), or `--seed 41327`; in the server's log as
  the lift goes. The next run's follows from it (`next_seed`). Each use has
  random numbers of its own, `stream(seed, floor, "rooms")`, and what
  happens by chance in play on a floor starts from the run's seed too
  (`world_seed`), not from how the floor below was played.
  **When** [built 1 Jan 2027: `GameServer.coming`, `generator/floor.py`'s
  `Coming`, `shared/slices.py`]: in small slices while the floor below is
  played. Two a tick, ~0.3 ms each, and ten a tick as the lift goes up; a
  floor takes 5,000 to 12,000 (each failed try starts again), so 40 to 100 s.
  Called sooner, the lift waits while the rest's done: 1.5 to 3.5 s at most.
  (Timings: Claude's cloud machine; the Pi's slower, not measured.) The
  same floor either way. Not a thread: Python runs one at a time, and
  a busy one holds the game up for milliseconds at a go.
  **Who for**: the team's classes aren't known till the lift leaves the
  ground floor, so a floor's stocked and checked for every class, and what's
  for the absent ones is taken out as the lift arrives
  (`stock.for_team`). Whoever's dropped out counts as there.
  **If none can be made** in 20 tries: `floor1.map`, as that floor. The made
  floors only: `generated = false` in the server's config.
- **Dying, and rejoining: one rule** (decided). You're back in the
  run at the lobby of the floor the team's on (its arrival lift lobby,
  its `coop_start`), with full health and your weapons (below). One world
  a run: the server keeps a single floor's world, as now.
- **Shared lives** (decided 27 Dec 2026) [built]: the team has one pool for the
  run. Dying takes one and you're back in the lobby; with none left, the
  run's lost. The same rule alone or together (it replaces "the whole
  team dead", which alone was your first death). Three, one more for each
  player past the first, and one more for each boss beaten (agreed 28 Dec 2026; to tune in play).
  **The boss's life is gone** [built; the user, 31 Dec 2026]: instead, each
  even floor (2, 4, 6, 8, 10) has lives to find, in its supply room or the
  like: a temp's contract, taken once for the team, worth one life for each
  player in the game then [the pickup built, `runs.gain_lives`; the floors
  come with the generator]. Off the main route, never secret. Why: "Tried on paper", below.
- **Alone: the Newb, and any weapon** (the user, 27 Dec 2026) [built 28 Dec
  2026: a mode of its own, `modes.SOLO`, never hosted; `--mode coop` with a
  map still plays alone with classes, for testing]. SINGLE
  PLAYER (the menu's choice, not being alone on a server) has no classes:
  100 health, the plain walk, and every weapon you find is yours. Classes,
  their stats and weapons are co-op's: chosen on the ground floor, kept
  for the run. The Newb has no special (agreed 28 Dec 2026; he has every
  weapon instead). [Open: his column in LEVELS.md, "Supplies", with no
  charge to count.]
- **Weapons have levels** (the user, 27 Dec 2026), in both; bought with
  tokens (30 Dec 2026; below). Three levels, changing how it behaves, not only its damage (agreed 28
  Dec 2026; what each does: GAME.md, "Weapon levels") [built 28 Dec 2026];
  What a level changes is data
  (`weapons.LEVELS`: fields replaced, each level on top of the last), and
  everything asks `at_level(name, level)` for the weapon as it is; a
  player's are `PlayerState.levels`, a shot carries its own
  (`Projectile.level`), so a floppy in the air keeps what it was fired
  with. Shots fly by one function, `projectiles.travel` (through one enemy,
  off one wall), on the server and in the client's stand-ins. What an
  enemy's own move does to it (shoved into a wall, its blow blocked) waits
  in `World.aftermath` for the next tick's hits. Protocol 26.
- **A boss gives everyone a token** (the user, 30 Dec 2026) [built 31 Dec
  2026: `shared/tokens.py`, `PlayerState.tokens`, protocol 29], in both,
  replacing the weapons bosses dropped (one each in co-op, a choice of two
  alone: built 28 Dec, taken out with `World.loot`). Level 2 costs one,
  level 3 two. Those who'd dropped out get theirs too (`GameServer.tick`,
  on `TokensGained`). How it's spent: GAME.md, "The whole set of weapons".
- **The run's schedule** (the user, 27 Dec 2026): broad rules for which
  weapons, how much ammo, coffee and health each of the ten floors has;
  each floor generated to them as it's needed. Claude's proposal: about
  one weapon or upgrade a floor, the main one dropped by the boss. From
  another plan agreed the same day (`claude/solo-upgrades`, never merged:
  its levels, its half of your ammo on dying and its fixed table of which
  weapon on which floor gave way to what's built): a *new* weapon lies
  before the floor's boss, to use on them, an *upgrade* comes from the
  boss; and a floor has ammo only for weapons you could have by then,
  alone sharing what it needs between nails and floppies, not doubling it.
  **Where it's got to** (30-31 Dec 2026): one set of rules for solo and
  co-op, asked who's playing, which floor it is, and what they should have
  by then. A target for floor 11: every kind of weapon and ten tokens
  (GAME.md, "The whole set of weapons"). Tried on paper
  (below), then agreed (the user, 31 Dec 2026), to tune in play:

  | Floor | New weapon | Ammo, to what's needed |
  |---|---|---|
  | Ground | melee, staple gun | plenty |
  | 1 | heavy | 1.3 (was 1.5) |
  | 2 | none; lives | 1.3 (was 1.5) |
  | 3 | trap | 1.45 |
  | 4 | none; lives | 1.45 |
  | 5 | big hit | 1.4 |
  | 6-10 | none; lives on 6, 8, 10 | falling to 1.3 |
  | 11 | none | a full restock before the CEO |

  A new weapon is off the main route, before the boss, never secret; the
  next floor's lobby has it for whoever missed it. Except floor 1's heavy
  (agreed 31 Dec 2026): in the first room on the way, as the ammo counts
  on your having it. Floors 1 and 2 while in development [built:
  `shared/generator/schedule.py`]: 560 and 590 health of ordinary enemies
  for one player (7 Middle Managers, and 7 then 8 Office Drones). The user
  played floor 1 at 450 and ammo for 1.5 times the need (31 Dec 2026):
  too few enemies, too much to pick up; so more, and 1.3. The later
  floors' ammo [open]: 1.45 falling to 1.3 was meant to come down from
  1.5, so it wants looking at again when they're built. It was to
  be 290, as on `floor1.map`, and about 320; but generated floors have
  about three quarters more room than that map, so they'd have felt empty
  (the user, 31 Dec 2026: more enemies, not smaller floors). The ammo goes
  with it. The Sales Manager on both
  (the user: titles for the bosses come with the ten floors' rules). Secrets hold extras.
  Ammo is counted from the health of all that's on the floor, whatever
  you carry, so saving it pays. Health: about a full bar a player a floor,
  less higher up. Alone, the run picks your heavy and your trap at random,
  from any class, and stocks ammo for those: runs differ, and tokens are
  where you choose.

  **Tried on paper** (31 Dec 2026; `docs/prototypes/run_model.py`, 1,500
  runs a row): sums on what scripted fights measured, not the game played.
  Guessed: what traps, the CRT and most levels add; that each player's
  losses don't depend on the others; and how much worse a person is than
  the script (below, losing twice the health, unless said). So it's for
  comparing rules, not for saying how often you'd win. Runs won:

  | | Alone | Two | Four |
  |---|---|---|---|
  | A life a boss, for the team (as agreed) | 94% | 79% | 10% |
  | A life every other boss, for the team | 68% | 24% | 0% |
  | A life a boss for *each player* | 94% | 97% | 98% |
  | **A life every other boss for each player** | 68% | 74% | 73% |
  | Enemies' health 1.5 times floor 1's by floor 10 | 96% | 93% | 63% |
  | 2 times (the rows above) | 94% | 79% | 10% |
  | 3 times | 75% | 14% | 0% |
  | Level 3 costing two tokens | 94% | 72% | 5% |

  - **Lives must grow with the team.** Everyone dies about as often as
    they would alone, from one pool, so one life a boss starves a team of
    four. Agreed: one for each player, every other floor (found on it, not
    from its boss: a little kinder than the row, being there before the
    boss, but only if it's found).
  - **Enemies' health can't much more than double** by floor 10: with all
    the levels, traps and the CRT you kill only about twice as fast.
  - **1.1 times the ammo needed is too little**: by floor 10 the average
    player runs dry on 73% of floors. Falling to 1.3, 30%; level at 1.5,
    8%. Agreed: 1.5 falling to 1.3.
  - **What level 3 costs** hardly changes the difficulty: choose it for
    the choices it gives. Agreed: two.
- **Dying keeps your weapons and their levels** (decided 27 Dec 2026,
  replacing "dying, you lose your heavy weapon") [built]; it costs a shared life and a quarter of each ammo you carry (agreed 28
  Dec 2026), but you come back with at least a box's worth for each gun
  you hold (20 staples, 40 nails, 5 floppies; the user, 28 Dec 2026)
  [built: `roles.come_back`].
- **Weapon keys** go by kind: 1 melee, 2 the staple gun, 3 heavy, any new
  kind (traps, explosives) the next; pressed again, the next you hold of
  that kind (`weapons.in_slot`, built).
- **Joining only on the ground floor** [built 28 Dec 2026] (decided 28 Dec
  2026, replacing joining mid-run): once the lift goes up, the team's fixed. So classes,
  supplies and enemy numbers are set once, and `Hello` needs no class.
  Someone in the run who drops out may rejoin for as long as it lasts
  (30 s before). The list of games shows a run going on, and its floor.
  Built: `GameServer.team`, names, fixed in `_set_off` as the lift arrives
  on floor 1: everyone aboard, and anyone with a class who dropped out in
  the 30 s before. Anyone else is refused, and told why. Those who go are
  kept (`departed`) till the run ends; back on a later floor, they start
  at its lobby with all they had. Everyone gone for 30 s still ends the
  run. A boss beaten while they're away is a token for them too. The name is all
  that says who you are. A server started on a higher floor (`--storey`,
  for testing) lets anyone in until its first lift. Protocol 28.
- **The lift on generated floors.** Today it goes when *everyone* is in
  the car: one player far off or idle holds the team. Recommended: once
  most are aboard, a countdown (~10 s), then it goes, and anyone not
  aboard is carried along to the next floor anyway. "Most" is a majority:
  more than half the players on the floor (decided).
- **What you start a run with:** full health and your
  class's basic starting weapon (decided; GAME.md, Player characters).
- **Choosing a class**: on the start floor, by taking the class's melee
  weapon in the store cupboard (decided 22 Dec 2026, replacing the menu
  choice of 20 Dec: GAME.md, Player characters). The lift waits until
  everyone has one (28 Dec 2026) [built: `sim._classless`, the event
  `LiftWaiting`, protocol 27; only where the map has a class weapon].
- **The run's floors** (decided 20 Dec 2026): the ground floor (made),
  floors 1-10 generated (only 1-2 while in development), floor 11 the
  boss floor, made. Each floor has a small boss of its own, holding the
  pass that sends the lift up (GAME.md, Enemies).
- **Order of building**, before the generator (the rules set how much a
  floor needs): the run state and the start floor
  (its lift starting a run, back to it at the run's end, a fixed list
  of hand-made floors standing in for generated ones); then the
  join/respawn policy and the lift countdown; then the generator (with
  LEVELS.md); then the boss floor.

## Coordinates

- Map units are cells. `x` increases to the right (east), `y` increases down
  the file (south), so the file reads like a top-down view.
- Angles: degrees in map files, radians in code. 0 = east; with `y` pointing
  down, positive angles turn clockwise on the top-down view (90 = south).
- Heights are in walls (1 = one storey, 2.7 m; a cell is as wide as a storey
  is tall). Players have feet height `z`, `z_velocity`, `on_ground`,
  `crouching` and `pitch`.
- **Vertical movement** (`shared/sim.py`, `MovementConfig`): gravity ~3.4 g;
  jump apex 0.30, as played (clears a desk at 0.25, basins and a tall bin
  at 0.30, not a counter at 0.375; chosen 19 Dec 2026: it was 0.32
  configured, as if time were smooth, and reached 0.30, as speed drops
  before each tick's move; the user kept the jump and had the config say
  it. `MovementConfig.jump_speed(dt)` solves for the tick-by-tick climb:
  the same 2.4 a second off the ground); body 0.67
  standing / 0.42 crouched, eye 0.6 / 0.35; steps up to 0.125 climbed
  automatically; crouching halves speed and holds while there's no headroom.
  Collision is height-aware: a cell blocks you if its floor is above your feet
  plus the step height, or its ceiling leaves no room for your body. You
  stand on the highest floor under your collision box. A box may always move
  out of a cell it's already in. Furniture obstacles still block at any height.

## Map format

One plain-text file per map in `maps/`, `*.map`. `#` starts a comment only at
the start of a line outside the grid sections.

```
name: Test Room

[walls]
#######
#.....#
#..2..#
#.....#
#######

[things]
# type        x     y     angle
coop_start    1.5   1.5   0
exit          5.5   3.5   0
dm_spawn      1.5   3.5   0
```

- `[walls]`: `.` = empty floor, `1`-`9` then `a`-`z` = wall types 1-35
  (texture), `#` = alias for `1`. Rows may be ragged; missing cells are walls. The map edge is treated as
  solid.
- `[floor]` / `[ceiling]` (optional): one character per cell, `0`-`9` then
  `a`-`z` for 10-35; defaults 0 and 8; same dimensions as `[walls]`. Heights
  are in **eighths of a wall** (~34 cm with a 2.7 m office ceiling), so a
  double-height atrium has `[ceiling]` `g` (16).
- **Low blocks (raised floors)**: a wall cell (digit in `[walls]`) whose
  `[floor]` value is 1-7 is a block of that height instead of a full wall:
  2 = desk (0.68 m), 3 = counter (1 m). Its sides use the wall type's texture;
  its top colour comes from `TOP_COLOURS` in `client/textures.py`. `0` (or 8+)
  keeps the full-height wall, so maps without `[floor]` are unchanged. A low
  block is also a raised floor: you can stand on it if you can get up (steps
  of 1 unit are climbed automatically; a desk needs a jump). Wall type `e` is a
  plain raised floor (galleries, steps). Things may stand on a low block and
  are drawn on its top. A raised floor must have a wall type (its sides need a
  texture), so `[floor]` on an empty `.` cell is an error.
- **Stairs** (wall type `h`): a stair cell's floor slopes up across the cell
  towards its `[facing]`, by half a storey (`STAIR_RISE` = 4 units); its
  `[floor]` value is the height at the top edge. Two stair cells climb a full
  storey. `GameMap.floor_at(x, y)` gives the floor at any point. Movement
  uses the smooth slope; the renderer draws real steps (see Rendering).
- **Balconies** (wall type `i`): a raised floor with a 1.1 m railing along
  every edge that drops to a lower floor. Where stairs arrive level with it
  there's no railing, so the opening appears by itself. Railings stop you
  walking off; plain raised floors (`e`) don't.
- **Ceilings**: `[ceiling]` sets each cell's ceiling. Walls are drawn up to the
  ceiling of the space in front of them; where the ceiling drops between cells
  a bulkhead face is drawn. Wall types may register an `UPPER` texture for
  the part above one storey (plain wallpaper above an office wall's dado).
  **No room over room**: one floor and one ceiling per cell, as in Doom. Other
  storeys of the building are separate maps.
- `[facing]` (optional): one of `n`, `e`, `s`, `w` per cell (`.` or missing =
  `s`): which way a cell's front faces, for wall types with different
  textures per side (desks: the front is where you sit).
- `[areas]` (optional): one of `o`, `e`, `l`, `s`, `c`, `w` per cell (`.` or
  missing = `o`): open-plan office, executive, lobby, service, lift car,
  washroom. Cosmetic (the server
  ignores it): it picks the cell's floor and ceiling textures, and how plain
  walls (`#`) look from that side. A plain wall face takes the look of the
  area it faces, so one wall can be stone on its lobby side and painted
  block on its plant-room side. A bulkhead (where the ceiling steps down)
  follows the same rule: it looks like the area it's seen from. Looks are
  in `client/areas.py`.
- `storey: <floor>` (optional header, after `name:`): which floor of the
  building the map is (`shared/building.py`; G if none).
- `[things]`: one per line, `type x y angle [key=value ...]`. Positions are
  floats in cell units (`1.5` = centre of cell 1). Unknown types are an
  error at load time. Properties after the angle are declared per thing
  type (`ThingType.properties`, with their allowed values): a door's
  `lock=blue|red|gold`. An unknown property or value is a load error.
- **`at=`** (any thing but a door; `shared/placement.py`): places the thing
  against a wall of its cell from its own size, so neither a hand-made map
  nor the generator works out coordinates. `at=n|e|s|w`: moved across to
  0.01 off that wall's face (its footprint, turned to its angle; flat
  things like posters have none), turned to face out of it; its position
  along the wall stays as written, so a row of servers or posters shares a
  wall. `at=nw|ne|sw|se`: into that corner, angle kept, plants (ficus,
  fern) turned up to 25 degrees by a random number seeded by their cell;
  anything else facing into either wall is a load error (a cooler in a
  corner turned to the wall was easy to write and looked wrong). No full wall there, or too big for the cell, is a load error. The parser
  resolves it (the sim and renderer see the final x, y, angle); the
  `Thing` keeps what was written (`written`) so `format_map` writes the
  `at=` line back. Why the thing places itself rather than the generator
  nudging x, y: the generator thinks in cells and walls, a model's size
  lives in one place (the thing type), and resizing one doesn't mean
  moving every copy in every map. A wall over a doorway isn't a wall cell,
  so signs above doors are still written by hand.
- Supported modes are derived, not declared: **co-op** if there is a
  `coop_start` and an `exit`; **deathmatch** if there are at least 4
  `dm_spawn`s. The server ignores things not relevant to the current mode.

## Rendering

- Grid raycaster (DDA) at 320x200 internal resolution, scaled up to the window
  (nearest-neighbour): a 4x window by default (1280x800), resizable, or full
  screen at the monitor's resolution (F11 / Alt+Enter, or `fullscreen`). The
  picture keeps its shape, centred; `integer_scaling` (default) scales by a
  whole number so every game pixel is the same size, with black borders
  (1600x1000 on a 1080p screen), else as large as fits (1728x1080), pixels
  unevenly sized. The HUD draws inside the picture (`app.view_rect`).
- **Two-phase frame**: the DDA (one ray per column, 320 a frame) is compiled;
  everything per-pixel is vectorised numpy over the whole frame.
- **Compiled ray casting** (`client/fastcast.py`): the renderer's DDA is the
  same algorithm as `shared/raycast.py`, compiled to machine code with numba
  (`@njit(cache=True)`: ~3 s to compile on first launch, cached on disk
  after). All 320 rays in one call, written as struct-of-arrays (field x span
  x column) that the numpy passes read directly; it also adds the camera's
  own-space spans, face texture slots and back-face flags. Why: in Python the
  per-column loop was ~40% of a frame, nearly all interpreter overhead (~17k
  Python calls a frame, an object per hit); compiled it's ~0.3 ms, and frames
  went from 12.5 to 8.4 ms in the lobby (9.0 -> 5.9 ms open plan) on the
  cloud VM. `shared/raycast.py` stays pure Python (the server will use it
  for hitscan, and it's the readable reference); `tests/test_fastcast.py`
  checks the two agree exactly, ray for ray. numba over C/C++: no compiler
  toolchain needed on Windows (wheels for Linux x86/ARM and Windows), and it
  stays Python. `NUMBA_DISABLE_JIT=1` runs it uncompiled, for debugging.
- **Per-pixel z-buffer** (w x h perpendicular distances). Walls write it;
  low blocks and sprites draw only where nearer, so a desk hides the bottom
  of the wall and of any sprite behind it regardless of draw order. (Doom used
  per-column clip ranges instead; a z-buffer was unaffordable in 1993, but is
  a handful of numpy comparisons now.)
- **Low blocks**: the ray continues through them (`RayHit` carries `top`,
  `base` and `exit_distance`) and stops at the first full wall. Each block is
  drawn as a front face (base..top at the entry distance, texture anchored to
  the floor) plus a top surface if below eye level. A row y on a horizontal
  surface at height h is at perpendicular distance
  `(eye - h) * projection / (y - horizon)`, the same similar-triangles rule as
  the floor. Blocks are drawn in layers (each column's k-th block), each layer
  cropped to the band of rows it can occupy.
- **Per-side textures**: a wall type may register a different texture for
  each side, from its own point of view: FRONT, RIGHT, BACK, LEFT
  (`client/textures.py`). Every ray hit records the compass face it entered
  and left by; the side is `(face - facing) mod 4`, with compass faces
  numbered clockwise from north. The atlas lookup is `slot_table[type, side]`.
  Types registered once use the same texture on every side. A back face seen
  through an open desk is viewed from inside, so its `u` is mirrored to match
  the outside view.
- **Masked textures (open desks)**: a texture may carry an opacity mask
  (`build_opacity()`, parallel to the atlas). Low-block faces skip transparent
  texels without touching the z-buffer, so the floor, walls and sprites behind
  show through the space under a desk. For see-through blocks the ray's exit
  face is drawn too (the desk's back legs), unless the ray goes straight into
  another block of the pod. Full walls ignore masks: the ray stops at them, so
  there's nothing behind to show. Costs ~2-3 ms with desk pods filling the
  view (~8.5 ms/frame total): the first place to optimise if needed.
- **Contact shadow**: floor seen through the gap under an open desk, at a
  distance between where the ray enters and leaves the desk's cell, is
  darkened by a fixed number of colormap levels, so desks sit on the floor
  instead of floating.
- **Texture tiling rule**: frames and trims are split evenly between opposite
  edges of a tile, and desk legs are flush with face edges, so blocks line up
  and corners meet (see `client/textures.py`).
- **8-bit indexed colour.** Every pixel is a byte indexing a 256-colour palette
  (`client/palette.py`), laid out as `index = (ramp << 4) | shade`: 16 hue
  ramps x 16 brightness steps. Brightness is linear in the low nibble, so
  darkening never changes hue and can be computed exactly.
- **Light by lookup table**: `COLORMAP[level, index]` (32 light levels, like
  Doom's COLORMAP) gives the darkened index. Shading a frame is one numpy
  fancy-index.
- **Textures are 64x64**, a power of two (coordinates wrap with `& 63`), stored
  as palette indices, transposed to `[u][v]` so a wall column is contiguous.
  64 matches the 320x200 resolution: larger textures would be minified and
  alias (shimmer) without mipmapping. Currently generated procedurally with
  numpy (`client/textures.py`), registered per wall type; slot 0 is a magenta
  checker for missing textures. Imported image files can come later
  (quantised to the palette).
- Ceiling and floor darken with distance, with 4x4 ordered (Bayer) dithering to
  hide banding. Precomputed, so free per frame.
- **Camera**: position, angle, eye height `z` and pitch. A point at height h and
  perpendicular depth d is drawn at row `horizon + (eye - h) * projection / d`;
  everything uses that formula or its inverse.
- **Look up/down by y-shearing**: `horizon = middle + tan(pitch) * projection`,
  clamped to +/-25 deg. Verticals stay vertical (not true pitch, as in Heretic
  and Duke Nukem 3D).
- **Span renderer**: the raycaster reports changes of space (low blocks,
  ceiling changes); each change can draw a riser face, a bulkhead face, and
  floor/ceiling surfaces at its heights until the next change, z-tested. The
  default floor (0) and ceiling (1) are a background cached per (horizon, eye
  height). Runs of identical blocks are merged into one hit. Each layer is
  drawn in a lower pass (risers, back faces, shadows, floors) and an upper
  pass (bulkheads, ceilings), each cropped to its rows. Explicit surfaces are
  dithered like the background. A ceiling stretch carries on over desks
  inside it (desks don't interrupt the ceiling); the camera's own space is
  split into its ceiling (to the next ceiling change) and the floor it
  stands on (to its cell's edge). ~4 ms in corridors, ~10 ms among desk pods
  or in the double-height lobby.
- **Textured floors and ceilings** (`client/areas.py`, the kernel in
  `client/fastcast.py`): floor casting. Each floor or ceiling pixel's
  distance (the row formula, inverted) puts it at a world point, camera +
  ray x distance; the texture is the one for that cell's area, and the
  texel `(frac(x), frac(y)) * 64`. The default floor and ceiling are one
  compiled pass that also shades, lights and dithers (the light map still
  sampled once per 2x2 pixels); ceilings at other heights (the atrium) and
  the tops of raised floors (`areas.TOP_KIND`: raised floors' carpet; a
  balcony takes its area's floor;
  desk tops stay flat colours, with their seams) use the same lookup per
  pixel. Textures come from a table by (area, kind): floor, ceiling, soffit
  (a ceiling lower than a storey, over a doorway: a lining, not ceiling
  tiles), then the raised tops. Desk pairs' tops are per cell instead
  (`areas.cell_tops`: a kind past the table's columns reads a per-cell
  grid): mahogany with paperwork, four variants by position, turned to the
  pod's facing. Paperwork as texture, not boxes: flat things cost nothing
  that way, as the pixels are shaded anyway; each box adds a slab test per
  screen column it covers. Stair treads are box tops, stretched once
  over each step (a cell wide, an eighth deep), so their carpet is drawn
  pre-squashed 8:1 to come out square.
- **Texture shading rule**: a texture's gentle variation (noise, ± a
  fraction of a shade) must sit mid-shade, e.g. 10.0 ± 0.25, never 8.5 ±
  0.5: textures are quantised to whole shades, and variation that crosses a
  step turns into big blotches up close. **Mipmaps**: seen at a slant, many texels fall
  in one pixel and a fine pattern shimmers as you move. Each texture has 7
  levels, each averaging 2x2 texels of the last (in RGB, then the nearest
  palette colour) down to one colour; a pixel takes the level where a texel
  is about a pixel: log2 of its footprint in texels, depth / projection
  across the ray, x depth / eye height along it at a slant. The level is
  Bayer-dithered between neighbours so there's no seam. Cost: ~1 ms per
  frame over flat colours (the level splits into a per-row and a per-column
  part, so there's no log per pixel). `RenderConfig.floor_colour` /
  `ceiling_colour` draw flat colours instead (tests use them).
- **Default ceiling depth**: background ceiling pixels get their real depth in
  the z-buffer wherever the default ceiling really is the ceiling, so a low
  ceiling hides a higher one beyond it (looking from a normal room into the
  atrium). Inside stretches with a different ceiling it doesn't exist, so
  those pixels stay infinitely far. The default floor stays infinitely far
  (open floor is never raised).
- **Sloped floors**: hits carry the floor height where the ray enters and
  leaves a cell (`top`, `exit_top`); along a ray a slope's height is linear,
  so each pixel's distance is closed-form: `d = (eye - top + m near) /
  ((y - horizon) / projection + m)` (m = 0 for flat floors). Surfaces may be
  above the horizon. Stair cells are not drawn this way any more (their span
  draws nothing; it still carries heights for the spans around it): their
  steps are box models, below.
- **Desk-pair seams**: the top of a back-to-back desk pair (`d`,
  `textures.TOP_SEAM_WALL_TYPES`) gets a dark line across its middle,
  perpendicular to its facing, where the two desks meet, and a fainter join
  at each cell edge shared with another pair facing the same way (between
  pairs in a row, not at its ends). Each top pixel is put back into the
  world (camera + ray x distance), and its own cell looked up in a per-map
  grid of pair facings (a ray merges a run of identical cells into one span,
  so the span's first cell isn't enough); the line is at least half a pixel's footprint wide (depth^2 /
  (projection x eye height above the top) along the ray, at a slant), or it
  falls between pixel centres and vanishes.
- **Railings** are drawn above balcony edges where the ray climbs onto the
  balcony (from below) or leaves it over a drop (from on top), as a masked
  texture.
- **Sparse pixel work**: in the lower pass, masks are built with cheap
  comparisons over the band of rows, then textures, shading and dithering
  are evaluated only at the pixels drawn (`np.nonzero`). Texture slots per
  (cell, face) are precomputed per map. With these, the double-height lobby
  with its stairs and balcony is ~13-14 ms/frame, the tightest part of the
  map.
- **Ceiling lights** are panels set into the ceiling, not sprites: ceiling
  casting. Each `ceiling_light` thing marks a cell; the panel's corners are
  projected to a screen bounding box, and for those pixels the world point on
  the ceiling plane decides whether it's inside the panel: the middle 2 x 2 ceiling tiles (1.35 m square), the grid's bars carried across it. Drawn
  only where nearer than what's there (the default ceiling's own depth where
  the z-buffer is empty). Full-bright diffuser, shaded grey frame.
- **Sprites** (`client/sprites.py`): 64x64 palette art with an opacity mask,
  spanning one cell wide by one wall tall and standing on the floor, so texel
  size matches the walls; ceiling-hung things are drawn at the top of the
  image (`on_ceiling`, so they ignore desks below). Keyed by thing type name;
  things without art (spawns) are invisible. A sprite in a low-block cell
  stands on the block's top (`SpriteInstance.z`). Z-tested per pixel.
  `fullbright` sprites (lights, signs) skip distance shading.
- **Rotating sprites** (`client/models.py`): a sprite can have 16 frames,
  one per 22.5 degrees round the thing (Doom had 8); the renderer picks the
  frame from the direction the camera is in relative to the thing's map
  angle. Frames aren't hand-drawn: the thing is a small voxel model (boxes in
  a 64^3 grid, 1 voxel = 1 sprite texel), rendered orthographically to each
  view at startup (~25 ms) with per-voxel normals lit from a light fixed to
  the model, so all views agree. Views look down 10 degrees, since you mostly
  see furniture from above; the nearest parts then hang below the base line
  (`sink` rows), and the sprite is z-tested from its nearest point (`reach`)
  so a desk top in front of its centre doesn't hide them. Meant for enemies
  (a model per animation pose) and irregular things; the players (a
  model per pose) and the Office Drone use it. A model's `glow` voxels
  are baked unlit and kept as a per-pixel mask (`Sprite.glow`): the
  renderer leaves those pixels unshaded, so a Drone's eyes show in the
  dark (`fullbright` is the whole sprite: an exit sign). (The beige PC, `terminal`, did too, until the
  Mac and the boss's PC, box models, replaced it.)
- **Box models** (`client/boxes/`, a file per family: split from one
  3,600-line `boxes.py` on 5 Dec 2026): `core.py` (Box, PlacedBox, the
  texture registry, helpers the families share), then `computers` (Mac,
  PC, phone), `posters`, `seating` (chair, sofas, coffee table, fern),
  `pickups` (coffee, passes, weapons, SPINNING), `stairs`, `screens`,
  `furniture` (filing cabinet, cooler, ficus, vending machine, bins),
  `doors` (and lifts, card readers), `lobby` (reception desk, welcome
  sign), `executive`, `signs` (exit signs), `plant_room` (breaker,
  servers), `washrooms`. `__init__.py` gathers them into BOX_MODELS and
  stacks the textures; what the rest of the game imports is its
  `__all__`, so `from ok_doomer.client.boxes import ...` is as it was. A
  new model: its boxes and textures in its family's file (or a new one),
  a line in BOX_MODELS. Families import from core and only one way from
  each other (the reception desk and welcome sign share their lettering,
  so they're one family, the lobby). Moved statement by statement with
  their comments, no line changed: the 70 models' 587 boxes identical
  in geometry and every face's picture (only texture id numbers, the
  order textures are painted in, differ), every golden frame unchanged.
  They are small box-shaped things drawn as real
  geometry: a few axis-aligned boxes in the thing's frame, turned to its map
  angle, a 64x64 texture per face (with an opacity mask). Each box gets the
  screen columns its bounding circle can cover (`_in_view`; conservative,
  so most boxes, behind or beside you, are dropped and far ones cover a few
  columns), and each (box, column) pair is slab-tested in one numpy pass;
  the face a ray enters by is drawn like a wall slice at the entry depth,
  the top (or underside) like a floor between entry and exit depth, then
  see-through texels are dropped and all box pixels are z-tested together.
  Correct from any angle and height with no frame popping, which sprites
  can't do. ~2.5 ms for ~220 boxes in view (testing every box against all
  320 columns took ~10). Box-model things are drawn within 16 cells. Box
  models: the Mac SE/30 (`mac`, with keyboard and mouse), the filing
  cabinet, the water cooler and the ficus. A box can be turned about the
  model's origin (`Box.turn`); round things are octagonal prisms made of
  four strips, two of them turned 45 degrees (two squares would make an
  eight-pointed star: a union keeps the corners). `Box.glow`: lights itself
  (lit signs), full brightness regardless of light map and distance. Text
  is one thin box per letter, each with its own see-through letter texture
  from a 5x7 font, since one texture stretched across a whole sign would
  smear it. Foliage is crossed cards:
  thin boxes with see-through leaf textures, four upright at 45 degrees to
  each other and two flat, as games have long done for plants. Big
  furniture stays as map cells.
- **Weapons** (`boxes/pickups.py`, "Weapons"): the staple gun (a red hand
  tacker: a steel base track, a frame with the grip slot see-through in
  its side textures, the nose block, and the lever one straight bar of
  black ribbed rubber along the top, overhanging the back: box models
  can't tilt, and a sloping lever as steps looked bad; `STAPLE_GUN_PRESSED`
  has it squeezed down onto the body; red, not chrome, it stands out
  across a room), the string mop (handle,
  clamp, four crossed cards of strings) and a box of staples. As pickups
  they're drawn bigger than in your hands (1.7x, 1.3x, 1.6x: Doom's
  pickups were big, and at real size a tacker is a sliver across a room)
  and the weapons spin (`SPINNING`, as the passes do). Chrome (the mop's
  clamp; the staple gun was chrome at first) is bands of reflection
  across the face (bright, a dark horizon line, lighter below) and a
  diagonal glint: high contrast is what reads as chrome in a few shades.
- **Baked pictures are kept** (`client/bakecache.py`): the voxel sprites
  (0.56 s to bake) and the held weapons' frames (~0.6 s) are saved as numpy
  arrays in cache/ in the data folder and loaded next run (0.08 s), under a key
  hashing every source file of the game: hashing only the files thought
  to matter is how a cache goes stale; hashing all means any code change
  bakes once more, and a stale picture can't happen. Unreadable or
  unwritable: it bakes. `OK_DOOMER_BAKE_CACHE`: another folder, or `off`
  (the tests). The box models' textures (~0.45 s) aren't kept: they're
  made as the module builds its models, ids and all, so keeping them means
  keeping the models too.
- **Working on the held weapons**: `python -m ok_doomer.client.heldview
  [staple_gun|mop]` shows them as the game draws them, over the room
  they're baked in, and bakes again whenever viewmodel.py or a file of boxes/ is
  saved (in a fresh process, ~2 s); Space uses it, Tab the other one, Z
  zooms on it.
- **The weapon in your hands** (`client/viewmodel.py`): a picture over the
  bottom of the view, as Doom's, but not drawn by hand: the weapon's own
  box model, rendered once at start-up (~0.4 s for all frames) from the
  eye in an empty room, with and without it, the pixels that differ cut
  out (as the menu's showpiece is). Drawing the model in 3D each frame
  instead would push it through walls you stand close to (games give the
  weapon its own depth range for that; the ray caster has none) and cost
  the most of anything on screen; a picture costs a copy. Shaded by the
  light where you stand (`draw_held(light=...)`), offset by a bob. The
  hands and sleeves are in your own look's skin and top (12 Dec 2026, the
  user's ask): `viewmodel.Dress` (only those two choices show in first
  person: 5 x 6 at most), its textures made once a dress (`_kit`, shades
  from the look's own: tops lighter, sides darker), the frames baked and
  cached per dress (`held-<view>-<skin>-<top>`). The loading screen
  bakes your saved look; `HeldWeapon.wear` follows the look the server
  has for you, baking only if it changed. No recolouring of finished
  pictures: the mop's strings share the old sleeve's cream. Box
  models only turn about the vertical, so the mop, which tilts as it's
  swung, is rendered once side on and its picture turned (nearest pixel,
  so it stays pixel art) and enlarged (2.04x) in 2D for each frame: at
  rest low on the right, then 13 frames of a swing (0.035 s each, inside
  the 0.6 s cooldown): 2 winding up, 8 tweened with an ease (smoothstep)
  through three key poses sweeping its head right to left, 3 back to
  rest. Hands round the handle in the player's skin, knuckles outward. The staple gun is
  held as a gun, as a tacker is held to a wall: its base (where staples
  come out) pointing away, the nose block up, the lever's end hanging at
  the back as the grip. That's the pickup's model pitched forward a
  quarter (`viewmodel._pitched`): a quarter turn keeps boxes square to
  the axes, so only the axes swap and the side textures turn a quarter
  (`boxes.quarter_turned`). Low on the right, coming up from the bottom of
  the view, turned in a little; of the hand only what shows: a U of
  blocks in your skin wrapped close round
  the grip (the lever's end), the palm's side and the back of the hand
  0.035 down it, the thumb's side 0.015, and out of the back of the hand
  towards you (your arm, held out: not down the grip) your shirt's
  cuff,
  nothing more (a whole hand and forearm, seen whole, looked all wrong;
  only their top is ever seen). The black grip's end stands out of it. Firing, the lever squeezes in and the gun kicks up
  (rendered higher: shifting the picture would leave a gap along the
  bottom); the hand stays put (moving forward with the lever, it rose up
  the view and hid the gun). (Held side on, palm on the lever and fingers through the slot,
  was tried first: wrong for a gun.)
- **Cubicle doors** (`shared/cubicles.py`, drawn by
  `boxes.cubicle_door_boxes`): each run of toilet cubicles has a door per
  cubicle in `World.cubicle_doors`, how far open (0-1, swinging over 0.3 s)
  and whether it's locked (ENGAGED: the second of each run, for good). Use
  (E) toggles a vacant one, from outside or in; a locked one emits
  `CubicleDoorUsed` with `engaged` and the HUD says someone's in there.
  Hinged on the cubicle's +y side (so a run's first door folds back against
  the end wall), they swing out, a quarter turn. Collision follows the
  state: shut (under half open), a door is a thin wall across the
  cubicle's front; open, its leaf is a thin obstacle standing out into the
  room. A shutting door waits while someone's in its sweep (it never shuts
  through anyone); an opening one doesn't (whoever it reaches walks out of
  the leaf, as obstacles let a box that's already overlapping them leave).
  The run's partitions, pans and cisterns are footprints like any
  furniture's. A cubicle is sized for a player (0.6 wide, its door 0.52 between
  fixed returns, 0.9 deep: 0.54 clear in front of the pan), so you can shut yourself in, and jump onto
  the toilet's lid so your feet don't show under the door. The run's fixed
  parts (partitions, headrail, toilets, the feet under the engaged door)
  are an ordinary box model; the doors are drawn from their state, a box
  turned about the model origin by the swing, offset so it turns on its
  hinge.
- **Standing on furniture**: an `Obstacle` carries its footprint's `top`.
  It blocks only a body whose feet are more than a step below that
  (`collision.obstacles_in_the_way`), and you stand on the highest top under
  you that you're up on (`collision.obstacle_support`, with the floor in
  `sim.standing_height`). So furniture low enough to jump onto (apex 0.30)
  can be stood on, as desks can: a toilet's lid (0.18), a coffee table,
  a sofa, a vanity counter; taller things (a counter, a cabinet, the
  boss's desk at 0.33) still block. Things with only a radius block at
  any height. The map checker uses the same rules.
- **Lifts and the building** (`shared/doors.py`, `shared/building.py`):
  the building's floors are data (`FLOOR_LABELS` bottom to top, B3 to the
  penthouse; `FLOOR_MAPS` the ones built), and a map's `storey:` header
  says which it is. A lift `Door` carries where its car is (`car_floor`, a
  floor index, fractional while moving), this floor's index (`here`),
  `called`, and `arrive_in`. The call button (E outside) brings the car,
  a floor every `FLOOR_SECONDS`, and opens it; E inside the car (its
  panel, whichever way you face) shuts or opens the doors; shutting doors
  reopen for anyone in them (`in_lift_doorway`). The ride (`sim._ride`):
  once every player is in a car that's here, shut, unlocked for the team
  and not just arrived, `World.ride` runs for `RIDE_SECONDS`, the occupied
  cars' `car_floor` climbing a floor (the panel counts), then
  `LevelComplete(next_floor)`. The session then moves the team on
  (`spawn.arrive_on_floor`: a new world, every player at its
  `coop_start` in a car, health and coffee carried, passes not); the
  server will do the same, and tell the clients. A floor whose `coop_start` is in a
  car is an arrival: that car starts here and opens after
  `ARRIVE_SECONDS`. The map checker treats it as open, and counts a lift
  as a way out only once the team can unlock it.
- **Doors** (prototype; `shared/doors.py`, drawn by `boxes.door_boxes`): a
  door is a thing in a doorway cell (open floor between two wall cells),
  standing at one end of it, `DOOR_SET` (0.45) from the cell's middle:
  0.05 cells (~13 cm, a frame's depth) in from that edge, flush with the
  room it serves, the rest of the doorway a recess on the other side (a
  corridor's). Hinged and double doors stand at the end away from their
  swing (facing) and swing out into that recess: a leaf (0.6) is shorter
  than the recess (0.95), so the swing never reaches the corridor itself or
  the room's furniture. A leaf swings through anyone in its way (collision
  is only the doorway's closed part); it just won't shut on them. (Pushing
  people out of the swing was tried: walking in from the corridor, through
  the swing, you were pushed back every tick, so doors only worked one
  way.) Sliding and lift doors stand at the end they
  face, flush with that room; their leaves slide inside the walls either
  side, not over the room's wall face (on the edge itself they'd poke out
  and flicker against it).
  `Door.plane` is that plane (collision, light); fittings (card readers, a
  lift's surround) keep the doorway's centre. The doorway's side walls
  (plain wall faces facing into a door's cell) take a door lining
  (`areas.REVEAL_WALL_TYPE`: plaster, timber architraves at each end), as
  a doorway belongs to neither room. State (how far open,
  opening or closing) lives in the simulation's `World.doors`, so the server
  will own it; the client draws boxes from it each frame (passed to the
  renderer as `boxes`). Hinged: two fixed jambs and a leaf whose model
  origin is the hinge, turned by how far open it is, so it really swings;
  use (E) opens and closes it, and it won't shut on someone in the doorway.
  Double: two leaves hinged at either side of the doorway, meeting in the
  middle and swinging the same way, between narrow jambs; used the same way.
  Sliding: two glass leaves (a dithered, see-through texture) that part
  towards the walls either side, stopping with ~32 cm of each still in the
  doorway (`SLIDE`, as real ones park behind fixed side panels; lift doors
  the same), opening by themselves for anyone within 1.6
  cells. Collision: the closed part of the doorway as thin walls. A lowered
  ceiling over the doorway (6/8) gives a lintel through the existing
  bulkhead drawing; with lighting on, a ceiling lower than a storey (the
  lintel's soffit) takes the plain light times `soffit_shade` (0.85), not
  the square root other ceilings get, so it sits in shadow like the walls.
- **Circuits and powered things**: a thing is on the main circuit unless
  its map line says `circuit=emergency` (ceiling lights, and things with
  screens: `mac`, `pc`). Its boxes carry that
  (`PlacedBox.emergency`, from `SpriteInstance.emergency`), and the
  renderer decides per box whether it's live: the floor has power, or
  it's on the emergency circuit (`render._powered`). A dead box on the
  mains with `off_faces` (a screen) shows those, unlit; a dead indicator
  lamp isn't drawn; a dead mains glow (a lit sign) is lit like anything
  else. Screens are boxes of their own over the case (the Mac's too), so
  only they change. The lifts' indicators, call buttons and car panels
  work the same way, so `door_boxes` takes no power: the renderer decides.
- **Indicator lamps** (`Box.indicator`, `blink`, `blink_phase`;
  `boxes.lit_now`): a small lit box on a panel, drawn only while lit, the
  dark socket painted on the panel behind showing otherwise. Unlit when it's
  on the mains (`mains`) and there's no power, or in the off half of its
  blink (seconds per cycle; things of a model offset by where they stand,
  so a row doesn't blink in step). The breaker's lamps (battery: red
  blinking, then green) and the servers' (mains) use it; the renderer
  filters lamps by `now` and `power` before drawing boxes.
- **Things that move by the clock** (`boxes.SPINNING`): the renderer takes
  `now` (seconds) and turns those box models by it, with a small bob, as
  an ID pass card does. Cosmetic, so not part of the simulation: each
  client turns its own.
- **The automap** (`client/automap.py`): Tab toggles it; it draws an 88 x 88 map into
  the 8-bit frame's top-right corner before it's scaled up (chunky pixels
  like the rest). North up: each zoom (2, 4, 8 px a cell) has an image of
  the whole floor drawn once (`floor_image`: wall faces, desk outlines,
  door lines, lift cars); each frame a square is cut from it round you,
  masked to the cells you've seen, given a one-pixel shadow, and written
  over the scene (see-through). Seen cells: each frame, every 4th
  column's ray is sampled out to the z-buffer's depth at the horizon row
  (`Renderer.eye_level_rays`) and the cells it crosses are marked.
  Client-side state.
- **The map checker** (`shared/validate.py`, `check_floor`; on the command
  line `python -m ok_doomer.shared.validate maps/*.map`): can a co-op floor
  be finished? It floods the space a player can reach from the co-op start
  on a quarter-cell grid of positions, each step tested with the
  simulation's own `move_box` and height rules (steps, a jump onto a desk,
  railings, furniture, cubicle screens, door leaves), so it can't disagree
  with how players move. Doors open only if the team can open them (its
  pass in hand; a lift's with power); passes and the breaker within the
  game's reach are taken, which can open more: flood again until nothing
  changes. Problems come back as sentences ("the red pass is only
  reachable through the red-locked door at (11.5, 12.5)"). A test runs it
  on every map in `maps/`; the level generator will run it on what it
  makes. The flood is `shared/walking.py` (31 Dec 2026): each step tested
  against the furniture near it (`sim.furniture_near`), not all of it, and
  its answer kept by the door panels near it, so flooding again after a
  door opens costs only the steps by that door. Answers are kept as plain
  numbers, not objects (1 Jan 2027): Python's garbage collector goes over
  every object kept, and tens of thousands of them stopped the game for 0.2 s
  at a time. The office: 7.5 s before,
  0.6 s now, floor 1 1.1 s and 0.25 s (Claude's cloud machine), the same
  answers. A run's floors have more rules: `shared/run_checks.py`
  (LEVELS.md, "Checks for a run's floors").
- **Posters** (`poster` things, `kind=`): one thin box each against a
  wall, drawn as `type:kind` from BOX_MODELS. Hung at slots (10 Dec 2026):
  three to a wall cell's face (`things.POSTER_SLOTS`, a third of a cell
  each), checked as a map loads (`mapfile._check_posters`: on a wall by
  `at=`, at a slot, one to a slot, the founder's portrait (`WIDE_POSTERS`)
  alone in its cell's middle); each kind at most a slot wide
  (`boxes.posters.poster_half`, tested). The fire plan (`kind=plan`)
  is drawn from the map with a dot where it hangs, so its texture is made
  when a map's boxes are (`Renderer._map_boxes_for`, `boxes.poster_plans`):
  box textures can grow after import (`boxes.box_textures()` restacks them
  when they do).
- **The view through glass** (`textures.panorama`, `Renderer._outside`):
  glass in wall textures (windows `4`, curtain wall `f`, entrance doors
  `g`) is a reserved palette index, `GLASS`; when walls are drawn, those
  pixels show a panorama instead, looked up by the column's ray angle
  (512 texels round) and the row's height over the horizon (a tangent,
  square texels), as Doom draws its sky: infinitely far, so it turns with
  you but never moves as you walk. Unshaded (the city lights itself). Only
  computed when glass is on screen: ~0.3 ms a frame. Ground floor for now;
  higher floors would lower the horizon line of the ground (more city).
  **Two scales** (8 Dec 2026): the city is drawn in city texels (512
  round, 2-3 screen pixels each, chunky like the walls), but a moon drawn
  in them was a staircase. The table the renderer reads is 4x finer
  (`PANORAMA_FINE`: 2048 x 168, under a screen pixel a texel): the city
  scaled up exactly (every golden frame drew the same), the moon over it
  at the fine scale, sampled 4 x 4 points a texel so its rim fades through
  darker creams and its seas have soft, ragged shores (`MOON_SEAS`: soft
  blobs placed after a photograph of a rising full moon, broken up by
  noise), and a surface of noise over it all (`MOON_MOTTLE`, `MOON_GRAIN`,
  `MOON_CRATERS`: soft mottling a few texels across, grain a texel at a
  time, under a screen pixel, so it reads as a photograph's grain, and
  bright crater specks). ~16 degrees across (`MOON_RADIUS` 11.25 city
  texels), its middle ~10 degrees up: higher, the back of the lobby, under
  the gallery, sees only its foot. The towers in front of it are capped
  just under its middle, each a few rows off the next so the line is
  ragged, after the whole city is drawn, so its size never changes the
  random numbers the rest of the city takes (when it did, resizing the
  moon rebuilt the skyline); gaps between them get a low building, or the
  moon's foot shows through as a bright pole. (Cutting them down flat to
  a third of its height, as at first, lost the buildings in front of it.)
  The lookup costs the same (0.15 ms for a frame of it, timed).
- **Light through doorways lights floors, not walls above**: the light map
  is a floor plan, and faces take their light from the floor just in front
  of them; so a pool of lobby light through the glass doors lit the face
  over the doors on the office side, which that light passes under and
  can't reach. A second map (`LightMap.upper`, `high()`) is baked with
  lowered ceilings (lintels) and every door plane stopping light; faces
  above head height (bulkheads, the face over a doorway) take their light
  from it. Floors use the first. A third (`LightMap.walls`,
  `wall_faces()`), baked only when the map has glass doors, has every door
  plane stopping light but no lintels: full walls and full-height ceilings
  take their light from it, so light through a glass door lights the floor
  beyond, not the walls either side (it only grazes them) or the ceiling
  (out of its line through a door-high opening). In the dark this showed:
  the exit sign over the office side of the glass doors lit the lobby's
  wall up its two storeys, and a pool on its ceiling. Soffits (low, over a
  doorway) keep the floor map. (Three bakes: ~0.2 s for the office on this VM;
  per frame, no extra lookups: each pixel reads one map or the other.)
- **Furniture footprints** (`things.Footprint`, `shared/furniture.py`): a
  blocking thing type can give its floor plan as rectangles in its own frame,
  each with a top height, instead of the square `radius`. Placed at the
  thing's angle (snapped to quarter turns), they are its collision
  (`collision.Obstacle` is a rectangle) and the surfaces other things rest
  on: a thing inside another's footprint stands on its top
  (`resting_height`, used for sprites, box models and pickups), unless
  it's placed `at=` a wall: then it's on the floor (or hangs on the wall),
  since a sofa backed onto the same wall reaches the same line and lifted
  the picture over it by its height (10 Dec 2026). The
  reception desk is the first: a ledge at the front (~1.15 m), a work
  surface behind it (~0.73 m).
- **Lifts** (`door_lift`, `shared/doors.py`): brushed steel doors parting
  like the glass ones. A lift is one cell off its lobby: the car is the
  doorway cell itself (`Door.car`), walled in on three sides, its doors its
  outer wall at the lobby end (they face out), under a 6/8 ceiling (~2 m). Use calls the lift, only with
  power (else `LiftNoPower`); a called lift's doors open for anyone near.
  When every player stands in a lift car, the doors close, and once those
  with people behind them are shut the floor is done (`LevelComplete`,
  `World.complete`; the HUD shows a banner). Its fittings are box models
  drawn from its state (`boxes._lift_fittings`), kept simple: a steel
  architrave on the lobby wall and a sill; a plain call plate beside it
  with one round button (amber once called); a black indicator strip over
  it (an amber G with power); inside the car, a panel of round buttons by
  the door (G lit with power). Co-op needs a lift or an `exit`. Riding to the next floor comes
  with the tower of floors.
- **Dark rooms and the palette**: each ramp's 16 shades are evenly spaced
  (shade s is (s + 1)/16 of full), so dim surfaces sit where steps are big:
  shade 2 -> 3 is +33% (12 -> 13 is +8%). Texture detail there either
  vanishes or jumps a whole step, and dithering between two far-apart
  shades shows as a checkerboard: dark rooms looked blotchy. Measured
  options: spacing the shades on a curve only helps the very darkest
  (step at 10% brightness 62% -> ~45%; at 20% no better) and coarsens the
  bright end (6% -> 10-13%), so the palette stays linear. Instead, the
  baked light is bent by `LightingConfig.lift` (0.65): light^0.65 raises
  dim light most (0.1 -> 0.22, 0.3 -> 0.46; 0.9 -> 0.93), putting dark
  surfaces where shade steps are smaller. A power cut stays dark; what
  disappears is the murky middle. Truecolour lighting (multiplying RGB,
  not palette shades) would remove the steps entirely, at the cost of the
  banded 8-bit look; not done.
- **Power** (`shared/switches.py`): level flags in `World.flags`, set by
  switches. The breaker sets `power`; a map with a breaker starts without it
  (a map without one is powered). Use (E) near the breaker, facing it,
  throws it (`SwitchThrown`); it's one-way. The client draws the breaker from
  its state (lever down/up, lamp red/green). Without power, the light map
  is recomposed from the panels' patches: a lower ambient
  (`unpowered_ambient`, 0.1) plus only the emergency lights: exit signs
  (`exit_sign`, a dim light at each, `exit_sign_intensity` 0.7 of a panel,
  so pools of light mark the doors on the way out) and any
  `circuit=emergency` panels, and display spotlights (`spotlight`, 22
  Dec 2026, the store cupboard's: a tight pool straight down, a Gaussian
  on the horizontal distance, `spotlight_pool` 0.35 cells, as bright as
  a panel at its middle; `Panel.pool`); main panels draw dark; ceilings take the plain light instead of its square root (with
  little light there's little to bounce); and glowing boxes marked `mains`
  (the lobby sign) are lit like anything else until the power's back.
- **ID passes and locks** (`shared/pickups.py`, `door lock=`): passes are
  pickups (walk within 0.75 cells, about an arm's reach beyond your box, at
  most 0.5 storeys above or below your feet); the team shares them
  (`World.passes`), so any player can open a door locked with that colour.
  A locked door stays shut for a team without its pass (using it emits
  `DoorLocked`, which the HUD shows); a card reader on the wall either side
  shows the colour wanted and a lamp, red until the team holds that pass.
  Deathmatch (`GameMode.all_passes`) starts with every pass. The status
  bar (`client/statusbar.py`) shows passes held; the HUD
  (`client/hud.py`) messages from events.
- **Cubicle screens** (`shared/screens.py`, drawn by `boxes.desk_screens`):
  on `j` desk pairs, thin world-aligned panels (5 cm thick, to ~1.25 m) down
  the middle of each pair and across every cell edge (a shared edge once).
  Worked out once per map in `shared/` so the simulation and the renderer
  agree; drawn as boxes, built once per map with the stairs. Collision: thin
  walls (`collision.ThinWall`) resolved per axis like obstacles, active only
  while your feet are between the desk top and the screen top (the railing
  rule), so they shape movement on the desks and nowhere else.
- **Stairs as steps** (`boxes.stair_boxes`): each stair cell is drawn as 8
  step boxes (1/16-storey risers, 1/8-cell treads), built once per map and
  never distance-culled. Each step's top is level with the slope at its back
  edge, so feet following the slope are at most a riser below the tread.
  Step sides are textured in world units (`tiled_sides`) so the 8 read as one
  wall; a step's front and back faces are drawn only one riser tall at the
  top (`riser`), since the step in front hides the rest. ~2 ms in the lobby.
- **Blocking things** (`ThingType.blocking`, `radius`) are square footprints
  that the shared collision code treats like walls.

### Lighting [planned]

Today brightness depends only on distance from the eye (Doom's "fog",
`shade_distance`), plus a fixed darkening of north/south faces. Ceiling
light panels are drawn full-bright but light nothing. The plan: light that
comes from the fittings, keeping the 8-bit palette and the one-lookup shading
(`COLORMAP[level, texel]`), and the frame budget.

**Model: a baked light map** (as Doom's per-sector light and Quake's light
maps, simplified). Per map, at load, client-side:

- A grid of light values over the floor plan, 4 samples per cell (0.25 cell
  resolution; 96 x 64 floats for the office). Each sample:
  `ambient + sum over lights of intensity * falloff * visible`.
- **Falloff**: from the panel at its ceiling height `c` above the floor,
  `1 / (1 + (d / r)^2)` with `d = sqrt(horizontal^2 + c^2)`, cut off at ~6
  cells. A two-storey ceiling then gives dimmer, wider pools without a
  special case.
- **Visibility**: a sample is lit by a panel only if the segment between
  them crosses no full wall (grid DDA, cell resolution) and no shut opaque
  door (hinged, double, lift: the map is baked once, with doors shut; glass
  doors let light through). A door blocks at its plane only, so the
  doorway either side of it is lit (the lift doors' lobby face). Without
  this, lift cars' panels shone out through their doors and lit the lift
  wall in patches. Low blocks don't block light (the contact shadow under
  desks already exists).
- **Ambient**: a map header value (default ~0.35), with an optional
  `[light]` grid later for per-cell overrides (a dark server room, a lobby
  lit by its glazing).
- Each panel's contribution is kept as a separate patch (its radius only),
  so dynamic changes add or subtract one patch, not a rebake. Bake: well
  under 0.5 s; cached per map.

**Applying it**: brightness = light(x, y) x distance fade (the fade stays,
gentler, for atmosphere). Both multiply into one colormap level, so every
surface is still a single lookup.

- Walls and block faces: one light value per column, sampled just in front
  of the face (0.1 cell into the space it faces). Cheap.
- Floors and ceilings: no longer one cached background. Floor-cast: each
  pixel's world position (camera + ray x distance, as the desk seams do)
  samples the map bilinearly. Ceilings use a flatter curve (lit mostly by
  bounce). The biggest cost: ~2-3 ms at 320 x 200; if needed, evaluate at
  half resolution and let the dither hide it.
- Desk tops, box models: per pixel from their world positions (already
  computed). Sprites: one value at the thing.
- Light panels and the exit sign stay full-bright (emissive). Light stays
  white: the palette's ramps can darken a colour but not tint it.

**Dynamic light** (cosmetic first, gameplay later):

- Flickering or dead tubes (a `ceiling_light` variant): toggle that panel's
  patch; pattern seeded, client-side.
- Muzzle flashes, explosions: a short-lived patch at the source, added to a
  frame-local copy of the affected region.
- Power events (a switch; the CEO cutting the lights, emergency lighting
  only): the simulation owns which lights are on, so all clients agree; it
  emits events and the snapshot carries the light states. Lighting maths
  stays client-only.

**Phases**:

1. ✅ Bake (ambient, panels, falloff, wall occlusion) + tests (brighter
   under a panel than between; a wall blocks light; a two-storey room is
   dimmer under its panels); a top-down PNG of the map for tuning:
   `client/lighting.py`, `LightingConfig`, `python -m
   ok_doomer.client.lightmap_png maps/office.map --out out/light.png`. ~0.2 s
   for the office. Panels also fade smoothly to nothing at the cutoff, so
   there's no ring. First bake: the lobby and offices have pools; the open
   plan (a panel every 2 cells) saturates past 1 everywhere, so phase 3
   needs fewer panels there or a tighter falloff.
2. ✅ Apply to walls, faces, boxes and sprites: `Renderer(config,
   lighting)`; faces take the light `FACE_LIGHT_BACKOFF` (0.13 cell) back
   along the ray from where it meets them, in the space they face; box
   pixels at their own position, sprites at the thing's. Light is clamped
   to 1 and multiplies the distance fade (one colormap lookup still).
   `LightingConfig.enabled` switches it off. ~1 ms in the lobby. Floors and
   ceilings are still unlit until phase 3, so dark walls stand on a bright
   floor for now.
3. ✅ Floors and ceilings lit per pixel: the default floor and ceiling are
   built each frame (`_lit_background`) instead of cached, each pixel's
   world position sampling the map; light is looked up once per 2x2 pixels
   (it changes slowly) and shading stays per pixel. Desk tops, raised floors
   and non-default ceilings are lit per pixel too. Ceilings take the square
   root of the light (bounce light varies less). Tuned: ambient 0.3; with
   lighting on, the distance fade reaches its darkest at 20 cells instead
   of 14 (`LightingConfig.shade_distance`), since the two multiply. The
   open plan's 35 panels became 8 (one over each pod, four over the aisles)
   so it has pools. Cost on the cloud VM: +1.5-3 ms per frame (lobby ~17 ->
   ~20 ms). `LightingConfig.enabled = false` switches it off.
4. Dynamic: power events ✅ (emergency lighting until the breaker is
   thrown: see Power); flicker and muzzle flashes later.

## Combat (milestone 3b)

Built in steps on `claude/combat`:

1. **Damage, death, respawn** [built] (`shared/combat.py`): `hurt(world,
   victim, amount, by)`: coffee soaks a third of each hit while there's
   any (`CombatConfig.coffee_soaks`), health takes the rest; `Hurt`. At
   no health, `Died` (with both names: the killer may have left by the
   time it's read): the killer's `frags` +1, a suicide -1, the world's
   doing (`by` 0) nobody's. The dead (`PlayerState.respawn_at` >= 0)
   don't act, in the server's step and the client's prediction alike
   (no corpse drifting, then corrected), see from the floor, and aren't
   drawn to others (no corpse sprite yet). The server's tick, after
   `step`, brings back those whose `respawn_seconds` (3) are up
   (`respawn_due`): full health, no coffee, at the campaign's start, or
   in deathmatch the spawn farthest from the living (`place_player`).
   The HUD: COFFEE and HEALTH bottom right (now on the status bar); dead, "KILLED BY BOB" and
   "BACK IN 3"; deaths are news ("BOB KILLED ANN", "YOU KILLED ANN").
   Protocol 5 (`PlayerState` now in the fingerprint: snapshots carry
   its fields as rows). Frag limit: `CombatConfig.frag_limit` (10), used by
   step 10.
2. **The arena** [built]: deathmatch is playable from the menu (single
   player, or hosted for the LAN to join), in `maps/arena.map` ("Open
   Plan", `building.ARENA_MAP`): a small open-plan office, two storeys
   high at the north end with a railed balcony along the wall (stairs at
   its west end; from its east end a narrow way, one cell wide, through
   the wall and two steps down into the staff mess room: the rooms loop)
   to shoot down from; desk pods (jumpable cover), a counter in
   a U (too high to jump), pillars, partitions across the south end.
   Off its east side, through a hinged door: a back corridor (two
   cells wide), the staff mess room north of it (a kitchen counter with
   coffee on it, the vending machine, a table, a sofa, a spawn) and the
   WC south (five cubicles, urinals, basins, a dryer), each through its
   own door. Shut doors stop staples and swings, so the doors are the
   fights. Stocked with two staple guns (in the counter's U, and on the
   balcony), the mop (behind the partitions), seven boxes of staples and
   nine cups of coffee; in deathmatch a box or cup taken is back 30 s
   later (`sim.PICKUP_RETURN_SECONDS`). A server playing deathmatch with no `--map` plays it; `HostedServer`
   passes the mode. The map checker checks arenas too (`check_arena`:
   every spawn reachable from the first, none closer than 4 cells).
   Bots join by hand for now (`python -m ok_doomer.bot`); they wander.
Steps 3-7 are done a weapon at a time, each a thin slice through all of
them (registry, pickup, held view, use, hit), so each can be played at
once: the mop first [built], then the staple gun.

3. **Weapons and inventory** [built, mop slice]: a registry
   (`shared/weapons.py`: kind, number key (two can share one, ordered by
   `rank`: key 1 takes the mop, pressed again your fists, as Doom's fist
   and chainsaw; `in_slot`; a press, not a hold: `PlayerState.weapon_held`,
   as `use_held`), damage, how hard it shoves (`shove`: fists hard), cooldown; melee
   reach, arc, the heights it sweeps). `PlayerState.weapons` (names,
   comma-separated: snapshots carry plain values), `weapon` (in hand),
   `ready_at` (the tick it can next be used); `PlayerInput.fire` (held)
   and `weapon` (a number key's slot); protocol 6. The server merges a
   fire or weapon tap as it does use and jump. Hold fire and it repeats
   each cooldown; a switch (or a weapon just picked up) takes 0.3 s to be
   ready. You spawn with your fists (since 11 Dec 2026: before, with
   nothing, fire doing nothing); dying, you lose what you held but
   them, and in deathmatch the dispensers' allowance for you
   starts again. Ammo: `PlayerState.ammo` by type ({"staples": 30};
   a snapshot sends a dict as (key, number) pairs); a weapon's
   `ammo`, `per_use`, `given` (with it when picked up); `AMMO_MAX`.
   Fire with too little and it doesn't: you're switched to a weapon
   that needs none (the mop), if you hold one. Protocol 7.
4. **Weapon and ammo pickups** [built]: a weapon on the floor is a
   `Pickup` (`Pickup.weapon`) that stays where it is: anyone who hasn't
   got one takes it (`WeaponPickedUp`, "Mop"), into their
   hand, with its `given` ammo. A box of staples (`AMMO_PICKUPS`: 20) is
   taken by anyone not full ("+20 staples", a `Refreshed`); in deathmatch
   (`GameMode.pickups_return`) it's back 30 s later (`World.returns`,
   the server's alone: not in snapshots).
5. **Melee: the mop** [built] (`shared/attacks.py`): the simulation
   decides that you swung (`Fired`); the server's tick then works out
   what it hit (`resolve_attacks`, after `step`, as `respawn_due` is:
   hurting can kill, and dying respawns through `shared/spawn.py`, which
   depends on the simulation, so it can't be called from `step`).
   Attacks are registered by weapon kind (`ATTACKS`). The mop hits
   everyone within 0.85 of their body's edge, within 50 degrees of where
   you face (widened by how wide they look from you), whose body the
   swing's heights overlap (0.05-0.6 above your feet, lower crouched),
   with no wall or block as tall as the swing between (the DDA): 25 a
   hit, every 0.6 s. A shut door (or what of it is shut: its jambs, a
   leaf not yet open; cubicle doors too) between stops it
   (`sim.door_panels`, `collision.crosses`).
6. **Projectiles: staples** [built] (`shared/projectiles.py`; the record
   in `shared/shots.py`, so the `World` holds them without a cycle): an
   entity in the `World` (`World.projectiles`, ids from `next_id`;
   position, velocity, owner, the weapon that fired it), fired from the
   eye the way you face and look, at 20 cells a second, 10 a hit, every
   0.25 s; moved by the server's tick after `step` (`resolve_attacks`)
   in sub-steps of 0.1, so it can't pass through anything; stopped by
   walls, the floor, low blocks and furniture below their tops, the
   ceiling; gone after 2 s. Hits players as cylinders (their radius),
   as tall as they're drawn (`sim.hit_span`, `CombatConfig`): standing
   0.67; crouched 0.52 (the squatting figure's head is above the 0.42
   body you crouch under things with, which stays for collision); in
   the air from 0.05 (the feet tucked up). Swings use the same (protocol
   10: the config carries them). Never its owner.
   Shut doors stop them: each sub-step's line is tested for crossing a
   door's panels (a door, 0.02 thick, is thinner than a sub-step), as
   are the client's stand-ins; a bot can't see through one either. The owner
   is an id, so milestone 4's enemies fire them too. Snapshots carry
   them. (The staple gun was to be hitscan; projectiles are needed for
   enemies anyway, so it's built on them.) **Fired from the eye, drawn
   from the gun**, as shooters long have drawn tracers: the real staple
   (the server's) starts on the line from your eye along the way you
   look (`projectiles.launch`: on it, not at eye height a step ahead,
   which flew parallel to it, under the crosshair when you looked up or
   down), so it hits what the crosshair's on. Your own are drawn as
   **stand-ins** (`client/standin.py`), launched on the (predicted)
   click from the drawn gun's muzzle (`viewmodel.muzzle`: forward,
   right and up from the eye; as you look up or down the picture stays
   put and the horizon moves, so the point does too) and bending onto
   the real line within 1.5 cells (eased: ~0.075 s), then flying it by
   the server's rules (the same start, speed, and what stops it, players
   as last sent); your own server staples aren't drawn, so there's no
   second copy and no jump. What one hit is the server's alone (a
   stand-in that stops at someone who'd moved, or doesn't, is only
   cosmetic). Others' staples are drawn **extrapolated to now** from
   their last snapshot (a straight line at a known speed), not in the
   past as players are.
7. **Client** [built for the mop]: fire on the left mouse button (the
   click that captures the mouse doesn't fire), number keys switch
   (`ControlsConfig.weapons`). The weapon in hand is drawn
   (`viewmodel.HeldWeapon`), shaded by the light where you stand
   (`Renderer.light_at`), swaying as you walk (`client/bob.py`, in step
   with the view's bob: below). **Weapon prediction**
   (`client/firing.py`), as Quake III and Half-Life did: your own
   swing plays on the click, not a round trip later; what it hit is
   never predicted (damage, deaths, frags: the server's alone), and
   other players' swings wait for the server. The guess keeps the
   server's rules: a local cooldown never ahead of the server's
   (`GameSession.weapon_ready_in`, from the last snapshot: it covers a
   switch, a pickup, and keeps held fire in the server's step). Each
   predicted swing is matched to your next `Fired` from the server,
   which isn't shown again; a `Fired` nothing predicted is shown when
   it comes; a guess never confirmed in 0.5 s is forgotten (you died
   that tick: the death screen shows instead). Measured over TCP on one
   machine: the first swing shows 17 ms before the server's `Fired`
   arrives; held, swings stay 0.6 s apart (every other one then shows
   on the server's word: the server paces held fire from its first
   swing, a round trip after the click, and the guess never runs
   ahead of it). The HUD: the ammo of the weapon in hand over the
   meters ("STAPLES 29"; now on the status bar); a crosshair, four short green arms round a
   clear middle, while alive. A staple in flight: a small chrome U
   tumbling end over end as it flies (by the clock, cosmetic:
   `standin.staple_in_flight`), drawn as pixel lines, not rendered
   (`sprites.staple_frames`): at a few texels a rendered U, box or voxel,
   came out as blobs. For each of 8 poses tumbling about the axis across
   its flight and each of 16 views round it (picked by the renderer as
   players' are), the U's centre line is turned and laid flat as seen and
   drawn one pixel wide: from behind or in front the U, flipping; going
   round to the side it narrows; side on, a line turning over. Facing its
   flight; lit by itself, a glint. Your own isn't drawn until it's flown
   half a cell (close up it's big; the gun's kick covers it).
8. **Bots that fight** [built] (`shared/bots.py`): run by the server as
   players with no connection (`GameServer.bots`; `ServerConfig.bots`,
   `--bots`), deathmatch only; each tick a `Fighter` brain reads the world
   and gives the input a player would. With only its fists it goes for a weapon
   (or staples, running low; under 6 with a box within 8 cells it breaks
   off a fight to fetch it, rather than shoot itself dry); armed, it turns on the nearest player in
   sight (the DDA, full walls), closes in (the mop's reach; with the
   staple gun 2.5-6 cells, sidestepping) and uses it once lined up. Made
   beatable: it walks at 0.8 of a player's speed, turns at 4 rad/s, aims
   up to 0.08 rad off (changed now and then) and each shot up to 0.035
   rad more, and fires only after 0.35 s in sight. (One bot at 4 cells or
   so: 58% of staples hit someone standing still; a target strafing at
   full speed, ~12%: it doesn't lead.) Harder to hit: it hops now and then (0.35 a
   second in a gunfight, 0.3 running in with the mop, 0.08 wandering)
   and in a gunfight ducks for 0.4-1.2 s (0.25 a second). Stuck (only while it's trying to move: standing to
   fight isn't stuck), a jump, then a new heading for a while.
   **Routes** (`shared/routes.py`): what it wants isn't in a straight
   line (another room, round a counter), so it goes cell by cell: the
   cells as a graph (neighbours within a jump, 0.3; stairs join what
   they climb to), a breadth-first search out from each goal cell, kept
   (~1 ms a goal), and it heads for the furthest cell along the route
   it can see in a straight line, but never past a doorway's middle (a
   door's opening is 0.6 for a body 0.5 wide: to the middle, then
   straight through). It opens a shut door in front of it. Wandering
   is to a random cell 6 or more away. A goal up on a counter is
   reached from beside it. 5 bots: ~0.5 ms a tick. Names:
   British office workers of the time (Gary, Sharon, Trevor...), never one
   in use. The menu: deathmatch asks how many (none, 1, 3, 5), single
   player or hosted; the network bot (`python -m ok_doomer.bot`) fights
   with the same brain in deathmatch. Three alone in the arena: ~19 kills
   in two minutes, ~0.1 ms a tick between them.
   **Feedback** (`client/feedback.py`, from the `Hurt` events: nothing
   new on the wire): your hit lands, a hit marker (an X of four short
   ticks round the crosshair) for 0.2 s; you're hit, a flinch by how hard
   (30 damage: full): the view washes red (as Doom's did) and fades over
   0.4 s, and the camera jerks up and aside and settles over 0.2 s. The
   jolt moves only the view, never your aim or what's sent.
   **The view's bob** (`client/bob.py`, 11 Dec 2026, the user: "it looks
   too smooth"): the eye dips once a cell walked (3.5 a second at full
   speed), 0.02 walls (~5 cm) at most, its size following your speed
   (smoothed over 0.12 s: half crouch-walking, none in the air); landing,
   it dips by how fast you came down (0.012 walls a wall a second, at
   most 0.05) and comes back in ~0.3 s. The held weapon sways in step,
   lowest at either side. Like the jolt, the picture only: shots and aim
   use the steady eye, nothing is sent. Up and down only (a raycaster
   can't roll the view). `[render] bob` scales it, 0 for none (bobs make
   some people queasy). Measured: no cost (the renderer draws from any
   eye height every frame anyway: stairs, crouching).
9. **Player looks** [built]
   (`shared/looks.py`): body type (1: broader shoulders and a tie; 2:
   narrower, an open collar), hair (quiff, short, long, bob, bald) and
   its colour, skin (light, pale, tan, brown, dark), top, trousers; a
   code ("1.quiff.dark.light.white.navy") in your Hello and your
   player's state (protocol 8; unknown parts read as defaults, and an
   older Hello without one still reads). Not sprites on the wire: each
   machine bakes the sprites for each look it meets
   (`client/looks.py`: one thread, a look at a time, ~0.7 s, kept in the
   bake cache; the default look meanwhile). `people.py` builds the figure
   from the look; the palette's ramps make the choices (skin from SAND
   and, darker, WOOD). Bots get random looks. Other players are drawn in
   their look, in a pain pose (thrown back, arms flung up) for 0.3 s
   after a `Hurt`, and dead, lying where they fell (the standing figure
   turned a quarter onto its back). The menu's LOOK page ("HOW YOU
   LOOK"): a line per choice, left and right (or Enter, or a click) to
   change it, kept in your settings at once; your figure turns beside it
   (`looks.FigurePreview`: the standing pose re-baked on a thread as you
   change it, ~80 ms, the last one turning meanwhile).
   **Holding what they hold** (`client/holding.py`): not a sprite for
   each look, pose and weapon, but a body and a weapon baked apart and
   drawn together. Each pose is baked a second time armed
   (`people.armed`: the arms forward), keeping its depth per pixel
   (`models.Baked.depth`) and where its right hand is
   (`people.right_hand`); each weapon is baked once as held
   (`people.HELD_MODELS`: the red tacker held like a gun, as in your
   own hands: base ahead, nose block up, the lever down its back the
   grip; the mop head up, as you hold it to swing, leaning forward, the
   handle's end by the knees), its grip at a fixed point. Holding one: the weapon's views moved to where the
   hand projects in each view (as the baker projects) and drawn into
   the body's, the nearer winning, so from behind the gun's hidden by
   the body. Made the first time a look, pose and weapon are seen
   together (~0.4 ms), kept with the sprites. A weapon that would reach
   below the feet (the mop's end, crouching) slides up in the hand. Looks
   bake ~1 s now (the armed poses too).
10. **The scoreboard and the frag limit** [built]. The scoreboard
   (`client/scoreboard.py`): F2, a small list top right on one dark
   panel ("FIRST TO 10", then everyone, best first, you marked >), not
   over the middle: you play with it showing. F1 is the controls alone;
   F3 is the fps and network stats. Rounds (`combat.check_match`, each
   tick after the hits, deathmatch only): the first to
   `CombatConfig.frag_limit` (10) wins (`MatchWon`) and
   `World.over_until` is set `intermission_seconds` (8) on; meanwhile
   inputs only steer (nobody moves, fires or picks up), and the client
   shows "ANN WINS" (or "YOU WIN") and "NEXT ROUND IN 5" across the
   middle with the scoreboard. At `over_until` a fresh round
   (`MatchStarted`): frags to nothing, everyone placed again at full
   health, only their fists, every pickup and dispenser back, nothing in
   flight. The winner is drawn from the frags (most, the first in on a
   tie, as the server picks), so someone joining mid-intermission sees
   it too. `over_until` rides in snapshots (protocol 9).
Classes and specials moved out to their own milestone (3c, on
`claude/classes`), built a weapon at a time as the mop and the staple
gun were. 3b's last steps, done: doors that stop attacks, hit heights
by pose, bots fetching staples and finding their way (below), other
players holding what they hold, the arena's mess room and WC.

## Gameplay defaults

- Weapons: the mop (melee) and the staple gun (projectiles: see Combat).
  No lag compensation needed on a LAN.
- Respawn: deathmatch = spawn point farthest from other players; co-op = start.
- Scoring: frags, first to N.
- Sound: `pygame.mixer` on each client, triggered by events in snapshots
  and by what the client sees move (below, "Sound").

## Sound

Milestone 3d, on `claude/audio` (13-18 Dec 2026, ahead of netcode:
it's client-only, so it changes nothing on the wire; 0.2.0). First
sounds, kept simple: footsteps, weapons, E, the Drones, the servers'
hum; then (the user, the same day) the water coolers and the vending
machine, footsteps by the floor's surface (carpet tiles for now; hard
floors and metal later) in four clearly different footfalls, the
servers' bleeps, then doors and the lift's ding; then (15-18 Dec) the
Drones searching, hits and cries, deaths and pickups. The rest is
parked for a second audio pass ("Not yet", below).

- **Made in code** (`client/sounds.py`): each sound a function registered
  by name, making numpy samples from a seeded generator (the same every
  run), some in several variants, chosen at random as they're played
  (never the same twice running). Variants only where a sound is heard
  over and over, and then different by design (the user, 15 Dec 2026:
  most had been copies but for the noise's grain): the footsteps and
  landings, the staple gun (`STAPLES`: its ring ~2.5 semitones apart,
  its thump and hammer's timing), the mop and fists (`MOP_SWINGS`,
  `PUNCHES`: slow and heavy to quick and light), E (`PRESSES`), the
  Drones' moans (`MOANS`: pitch, fall, length, vowels, swell, one with a
  catch in the throat), the alerts, the searching sniffs, the coolers' blubs and the servers'
  bleeps. Everything heard once at a time (doors, the lift, dispensers,
  the Drone's attack and death) is one sound. A test keeps variants
  apart: two sounds' loudness over time and spectra's shape, correlated
  and multiplied, under 0.93 for every pair (the old mop swings: 0.99).
  A maker is told which variant it's making, so variants differ by
  design, not only by chance: the four
  carpet footfalls (`FOOTFALLS`) are a heel's thud then the ball of the
  foot 45-85 ms later, each its own gap, pitch, brightness and scuff of
  the pile; deep and soft (the user, 13 Dec 2026): knocks at 40-70 Hz,
  a slow onset, their spectra's centres ~190 to ~600 Hz. The Drones'
  moan, lower and plaintive (the same day): ~65-80 Hz falling a
  quarter, a sigh's shape (lifting 12-20% early, sinking away), "oh" to
  "oo", no growl, soft and breathy (harmonics falling as 1/k^1.4, more
  breath noise: soft phonation's), its waver deepening as it fades, 2-2.8
  s. A harmonic's loudness is worked out every 32 samples and filled in
  between (no audible difference; the bank builds in ~1.2 s). The
  Drone's other calls in the same register (the user, 14 Dec 2026): its
  alert curious; then (15 Dec 2026, the user's pick of four tried:
  "spooky") a creature's, not a puzzled clerk's: clicks in the throat
  (vocal fry slowed until each pulse is heard: a click ringing at "uh"'s
  formants), quickening, into a rising "uh?" with a touch of the
  attack's snarl; or two sniffs (hiss in the nose's band, drawn harder,
  cut off) and a rising "hm?". Rising: it's found something. Searching
  (its goal `search` or `investigate`: it lost you, or heard a noise)
  it sniffs and clicks with no voice and nothing rising (`drone_search`,
  four: three sniffs; a slow steady run of clicks, fading; two sniffs
  and a few clicks; a long sniff and a huff out), every 1.4-2.6 s,
  instead of moaning, and half the time a second 0.8-1.0 s after the
  first (the user, 18 Dec 2026: strung together, hunting). Not
  searching, one call in four is a sniff, not a moan (the same day): a
  Drone round a corner gives itself away. All of them softer (the user, 17 Dec
  2026, the softest of three tried): the clicks darker (the formants
  x0.65, nothing above ~1 kHz) and starting over 4 ms, not 0.5 (a
  click's sharpness is mostly its onset: more a soft knock); the sniffs
  in a lower, narrower band (~540-1350 Hz), drawn in smoothly and eased
  off over 50 ms rather than cut; the searching at half the level
  (0.275), heard close; their brightness ~470-920 Hz (was ~760-2600).
  The alerts keep their level: they should stand out. Its attack vicious, then snarlier (the same day):
  "grrr-RAAH", a low growl in the throat (~0.15 s) then the burst
  through bared teeth ("ae": lips pulled back lift the second formant),
  loud at once, pressed (harmonics falling only as 1/k^0.7), `harsh`
  (jitter and shimmer: random wobble in pitch and loudness cycle to
  cycle) and `snarl`: period doubling (every other pulse weaker: the
  loudness swung at half the pitch, locked to it), a deep, clipped flutter
  at 25-70 Hz (the band heard as rough; the voice all but cutting out
  between bursts, as in vocal fry) and a rasp of breath through the teeth
  fluttering with it, then a hiss at the onset. Its flutter, measured as
  the loudness's swing at 20-55 Hz once its slow rise and fall is divided
  out: ~0.5 (the first vicious one's ~0.3, from a steady 31 Hz wobble);
  its death a breathy "ohh" sinking by half. No sound files: no licences, nothing to package. Noises are
  white noise band-limited in the FFT and shaped by an envelope; the
  staple gun's spring is inharmonic sine partials; the Drones' voices are
  additive synthesis (every harmonic of a gliding pitch, loud near the
  vowel's formants, a growl from the subharmonic); the hum is a 3 s loop
  whose partials are whole cycles in it (50 Hz mains and harmonics, a fan,
  a drive's whine); the vending machine's chiller is another (a 2 s
  compressor throb). Bubbles (the water cooler) are sines that start at
  a pitch set by their size, rise as they reach the surface and die in
  tens of milliseconds; the servers' bleeps are 2-5 soft sine notes
  from C, E, G and C (eight patterns); the vending machine's motor is a sawtooth buzz
  with gear noise, then a thump and a rattle as the snack drops. Made once on the loading screen ("TUNING THE
  SOUNDS", ~1.2 s on the VM, nearly all the Drones' voices), never in
  play. `python -m ok_doomer.client.sounds [folder]` writes them all as
  WAVs (default `out/sounds`) to listen to. A recorded sound could
  replace any of them later: what plays them only knows the name.
- **Played** (`client/audio.py`): `Audio` turns them into
  `pygame.mixer.Sound`s at the mixer's rate and format and plays one
  from a place in the world (`at`: 1 / distance past 1.5 cells, nothing
  past `AudioConfig.hearing`, 20 cells; panned equal-power by the side
  it's on, to 80% at most, less close up) or your own (`here`: the
  middle). 32 channels, the first kept for the loops, one each; a sound under
  2% isn't started; the same variant never twice running. No device or
  `AudioConfig.enabled = false`: it does nothing (said once in the log).
  Paused with the pause menu, stopped on leaving a game.
- **What plays when** (`client/soundscape.py`, through a `Speaker`
  Protocol, so the tests record instead of playing): footsteps,
  everyone's, by distance walked (a step each `bob.STEP_CELLS`, at the
  bottom of the view's dip), `step_<surface>` (`Soundscape.surface`:
  carpet everywhere for now; later from the floor's area), each 15%
  louder or quieter at random, softer crouching, a landing off a jump or a
  fall but not off a stair; `fire_<weapon>` on others' `Fired`, yours as
  the loop shows your shot (on the click, as the held weapon); `use` on
  each press of E (yours only: presses aren't events); each enemy type's
  `<type>_moan` on its own timer (5-12 s; one in four a `_search`
  instead), `_search` while it looks for someone (its goal, as sent: no
  event; now and then two back to back), `_alert`, `_attack` (the
  wind-up's grunt: a warning) and `_death` on its events; hits (the
  user, 18 Dec 2026), from where they land, on `Hurt` and `EnemyHurt`:
  the blow by what dealt it, `hit_<weapon>` for the hitter's weapon in
  hand (a staple's tick and dull thud, the wet mop's slap and flying
  drops, a punch's thump and knuckles' slap; the keyboard's hollow
  plastic bonk, its note dropping, and keycaps clattering off after it
  for half a second (the user picked the brighter of two, then asked
  for more clatter, a bit softer: 22 Dec 2026),
  the sound starting 0.13 s in, `KEYBOARD_STRIKE`, so it lands as the
  smash does on screen: the hit's worked out at the swing's start) or `hit_<attack>` for an
  enemy's (the Drone's swipe: heavier than a punch; an enemy's hit
  names nobody, `by` 0, so it's the nearest living enemy's, mid-swing
  first), then a cry from whoever took it, `hurt` for a player (one
  human voice for now, an octave over the Drones'), `<type>_hurt` for an
  enemy, at most one each CRY_GAP (0.4 s: not one a staple) and none for
  the blow that kills (its death says it: `death` for a player, on
  `Died`); pickups, yours in the middle, others' from them:
  `pickup_<thing type>` on `Refreshed` when it gave something (a box of
  staples rattling; coffee slurped, then a gulp, sometimes an "ahh"),
  `pickup_weapon` (a hand closing on it, two clacks), `pickup_pass` for
  everyone, in the middle, as it's the team's (a card's flick and two
  chimes rising a fifth, G5 and D6: not the lift's single C6);
  dispensers on
  `Dispensed`, from the machine nearest the player, `<type>_dispense`
  when it gives (the cooler's glugs, the vending machine's motor and
  drop), `<type>_refuse` when it won't (empty or full: the vending
  machine's two beeps; no power: dead, silent); `IDLE` things now and
  then on their own timers (the water coolers' bottles blub every 12-40
  s; the servers bleep every 3-12 s, power on, within 8 cells); doors,
  by watching each one's state frame to frame (`opening`, `open`, and a
  lift's `called` and `arrive_in`, all in snapshots already), so doors
  that move with no event are heard too (glass doors opening for whoever
  is near, a lift arriving, a door reopening rather than shut on
  someone): `<family>_open` as one starts to open, `_opened` as it gets
  there, `_close` as it starts to shut, `_shut` as it gets there (a
  wooden office door, the user, 15 Dec 2026: the latch's click opening,
  a clunk against its stop, then a clunk on the frame and the latch
  clicking home shutting; no creak; the glass doors harsh, the same day:
  a gearmotor spinning up, its whole drive chopped by the gear teeth ~67
  times a second, near where the ear hears roughness most, a roller
  squealing now and then, the panes rattling, a clunk and rattle at
  their stops, a bang, a ring and a clatter shutting; ~9-12% of their
  energy above 2 kHz, where the soft ones had none), the family by kind (`DOOR_FAMILY`:
  wooden `door`, `glass`, steel `lift`, `cubicle`); a lift opening as
  its car arrives (called, or the floor began with the team in it) dings
  first, but not reopened from the car's panel; `door_locked` (a rattled
  handle) on `DoorLocked`, `cubicle_engaged` on an engaged cubicle; `AMBIENCE` loops by thing type, only with the power on, each one
  loop whose volume is all of that type in reach (powers added): the
  servers' hum (rising over 3 s, fans spinning up) and the vending
  machines' chiller.
  ~13 microseconds a frame with 4 players and 24 Drones (the VM, a
  recording Speaker).
- **Not yet**, parked for a second audio pass (the user, 18 Dec 2026):
  the lift's ride and music; switches (the breaker), a lift called with
  no power, the lift leaving, the floor done; the Drones' shuffling feet; sounds
  muffled through walls and shut doors (shared/ai.py already carries a
  noise along the way it would go: the same could set a sound's
  loudness); others' E presses; a volume control in the menus (the
  client config has it).
- **Spoken lines** (the Middle Manager's "Synergy!", "Let's take this
  offline!"), parked 21 Dec 2026 after a first try. Our own formant
  synthesiser, in code, as the rest: `docs/prototypes/speech.py` (not in
  the game). Phones (formant targets F1-F3 and widths, voicing, a
  fricative's noise peak and high-pass, an affricate's burst) in a
  sequence, formants gliding 30 ms between them, a pitch contour; the
  voiced part is `_voice`'s additive harmonics with each harmonic's
  loudness from the resonances multiplied (a cascade), the source sloping
  1/k^0.9 and the widths (60, 90, 130 Hz) fitted to Peterson and Barney's
  measured formant levels (before that the upper formants were ~8 dB weak
  and it was muffled); an "s" ~12 dB under the vowels. Checked by
  numbers and with pocketsphinx's phone recogniser (scratch, not a
  dependency): "Synergy" came out "Z IH B, ZH IY": the "ee" and the
  "j" near, the "n" heard as "b", the schwa lost. Not yet judged by
  ear. Next, if picked up: the nasal (a murmur and an abrupt change at
  the release), the schwa's length, then the user's ear on each line.

## Level editor

Separate pygame-ce tool, top-down grid. Paint walls and wall types (number
keys), later floor/ceiling heights; place things. Shows mode readiness
("co-op ready", "needs 2 more DM spawns"). Saves the map format above.

## Milestones

The order was re-planned on 20 Dec 2026 (the user): after netcode, a
ranged enemy, then two classes, then a small boss on each floor, then
generated floors. The road to 1.0 is the full game loop: the ground floor
(made), floors 1-10 generated (1-2 while in development), floor 11 a made
boss floor with the CEO. Done, in the order built, then what's next in
order. Each is a `claude/<topic>` branch and a minor version (CLAUDE.md).

| # | Milestone | Done when |
|---|---|---|
| 0 ✅ | Scaffold: layout, requirements, CLAUDE.md, pytest, headless PNG helper | `pytest` passes; a test frame saves as PNG |
| 1 ✅ | Map loader, fixed-timestep model, movement with wall sliding, flat-colour DDA raycaster at 320x200, mouse look | Walkable test map at 60 fps on Fedora; ray-distance and collision tests pass |
| 1b ✅ | Textured walls by wall type | Wall types visibly differ |
| 2 ✅ | Billboard sprites, depth-clipped; office furniture, office textures, office map | A static thing renders correctly in front of and behind walls |
| 2b ✅ | Raised floors: low blocks (desk pods, counters) rendered with faces and tops, per-pixel z-buffer, things on blocks | Desks hide what's behind them; terminals sit on desks |
| 2c ✅ | Heights and movement: per-cell ceilings, span renderer, look up/down, jump, crouch, stand on desks, stairs; double-height lobby with a gallery | Walk up the steps to the gallery, jump onto a desk |
| 2d ✅ | Lighting: baked light map from the ceiling panels (falloff, wall occlusion, ambient), applied to walls, floors, ceilings, boxes and sprites; dynamic lights later (see Rendering, "Lighting") | Pools of light under the panels, dark corners; no frame over budget |
| 2e ✅ | The ground-floor loop: passes and locks, power and emergency lighting, lifts; areas (textured floors, ceilings, walls dressed by area); doors flush with rooms; the boss's desk; compiled ray casting (numba) | Lobby -> blue pass -> office -> red pass -> plant room -> breaker -> lift: "GROUND FLOOR COMPLETE" |
| 3 ✅ | Server: handshake, 60 Hz tick, snapshots, interpolation, bot client | Two clients and a bot move together; protocol tests pass |
| 3b ✅ | Weapons (the mop, the staple gun), health, death/respawn, bots, DM scoring | A playable deathmatch against bots or on the LAN |
| 4 ✅ | Enemies: entities, behaviours, sight, flow-field pathing, projectiles (see GAME.md "NPC design"); a status bar HUD (built 8 Dec 2026). Next, before 3c and 3d (decided 5 Dec 2026: the classes are made for co-op against enemies). First the Office Drone, melee only, a few on the ground floor for testing (GAME.md, NPC design). Built: step 1, the Drone standing and killable (`shared/enemies.py`: `EnemyType` registry, map things, co-op only; staples and the mop hit them; `EnemyHurt`, `EnemyDied`; in snapshots, protocol 11; drawn with glowing eyes; the hit marker); step 2, senses and memory (`shared/ai.py`, run by the server after the hits: sight in a field of view after a reaction, ~10 looks a second staggered; noises carried along the way a sound goes, muffled by shut doors; pain; memory fading after `memory_seconds`, kept server-side in `World.minds`; `EnemyAlerted`, protocol 12; ~0.1 ms a tick on the ground floor); darkness cuts sight (the power off: the type's `dark_sight`, unless you're in an exit sign's glow); step 3, goals and movement (`shared/brains.py`: registered goals scored each tick from memory and the type's weights, the current one sticky; `shared/steering.py`: `routes.Routes` with the enemies' climb (a step) and a bounded cache of flow fields, turning before walking, keeping apart, a sidestep when stuck, opening unlocked doors, never walking off a drop; ~0.25 ms a tick with 4 players firing; `Routes(radius=)` knows the body's width: a straight line counts only if its edges are clear too, and through a doorway, or from the cell before one, only down its middle (within `DOOR_SLACK`), else it heads for a point on the middle line `CENTRE_AHEAD` on: a door's plane is at one end of its cell, so its jambs are met before the doorway cell); step 4, the Drone's swipe (`EnemyAttack` in `shared/enemies.py`, registered by name; the attack goal in `shared/brains.py`, a `Goal` now has a `leave` to cancel a swing when another goal takes over, and recoil scores 2.0 so a stun always does; the strike through `attacks.in_reach`, generalised to an enemy swinging and players only; `combat.hurt(what=)`: no player's doing, so `by` stays 0 (enemies' ids aren't players') and `Died.by_name` is the type's `title`; `Enemy.swing_at`, the tick its wind-up began, sent, from which the client draws the wind-up and strike poses with the attack's timings; `EnemyAttacked` for its sound later; protocol 13); step 5, the debug overlay (F4: `automap.draw_enemies`, from `ai.enemy_views`, the session's `enemy_views()`; routes and memories only where the server's world is to hand, single-player) and the server benchmark (Open work, "Enemies: what they cost") | Co-op on the ground floor against Drones; later a floor with staplers, chairs and a photocopier |
| 3d ✅ | Audio: `pygame.mixer`, sounds made in code, positional; footsteps first, then combat. Done on `claude/audio` (13-18 Dec 2026, ahead of netcode; 0.2.0): footsteps, weapons, E, the Drones (moans, alerts, searching, attacks, cries, deaths), hits, pickups, doors and the lift, dispensers, the servers' hum and bleeps (above, "Sound"); a second pass parked (Sound, "Not yet") | Footsteps you can place by ear; every weapon heard |
| net ✅ | Netcode (`claude/netcode`, 0.3.0, 20 Dec 2026): deltas, zlib, rounding in the simulation, a server password and flood limits (Networking, "Sending less", "Password and flood limits") | Played on the user's LAN |
| 4b ✅ | **A ranged enemy** (`claude/ranged`, 0.4): enemy projectiles, and the Middle Manager (GAME.md, Enemies): keeps a range, throws memos, steps aside after a throw, barks lines. Built (20 Dec 2026): `EnemyAttack` kind "throw" (`speed`, `aim_spread`), thrown by `projectiles.throw` from its hand; an enemy's projectile is owned by minus its id (`shots.enemy_owner`, `thrower`), hurts players only (stopped, harmless, by other enemies), and the death message names its type; the "soldier" brain (`shared/brains.py`): the grunt's goals with the chase stopping at `keep_range`, the throw, a step aside (`steering.strafe`) in its recovery, and **back_off** within `too_close`, cornered against a wall it throws anyway; protocol 18 (no new fields: the new type and owners below 0 are a change of meaning). Client: its voxel model and poses (`people.manager`), a memo sprite, `manager_*` and `hit_memo` sounds. Then (20 Dec 2026, after the user's look at the ground floor): enemy toughness measured in staple-gun hits (GAME.md, Enemies, "How tough each is"); the staple gun one shot a second, with a view-only recoil (`feedback.Feedback.recoil`); no re-stun for `PAIN_IMMUNE_SECONDS` after a stun; the stationery (green) pass; an enemy can carry a pass (`drops=`, `World.drops`): its pickup's taken until it dies, then each end puts it by the body (`world.place_drops`), so nothing new is sent; a weapon you hold is gone from where it lay, for you only (client side: `session.lying_pickups`); the ground floor rebuilt as a build-up (unarmed start, the Manager in the boss's office with the green pass, a print room behind the east office with the staple gun, fewer staples); a solid wet-floor A-frame and a mop bucket. Then (21 Dec 2026): falling dead in three frames before lying (players and enemies, timed from the death, nothing sent); see-through rows filled in baked sprites; searching enemies follow the way you went and stop to look round at each spot (8 s, was 5); the Drone sees 9 cells, 2 in the dark (were 12 and 3); someone in each ENGAGED cubicle, seen under a higher door. Not yet: spoken lines (a first try at our own speech synthesiser, parked: Sound, "Not yet"), cover | Co-op on floor 1 against Middle Managers (the ground floor keeps its Drones); dodging memos matters |
| 3c | **Two classes** (`claude/classes`, 0.5): the Caretaker (tank) and the IT Guy (ranged), chosen by taking the mop or the keyboard in the ground floor's store cupboard (22 Dec 2026); each a melee weapon of its own and the universal staple gun first, a heavy weapon (nail gun, floppies), a special and its bar later (GAME.md, Player characters, "Building the two classes"). Built (22 Dec 2026): `shared/roles.py` (a `Role` registry: its title and weapons; `PlayerState.role`, "" the Newb), `GameMode.classes` (co-op): the first class weapon you take makes you that class (`WeaponPickedUp.became`), another class's stays where it lies for you; dying, a new floor or rejoining you're `equip`ped with your class's weapon; protocol 19. The keyboard (`weapons.KEYBOARD`; its pickup, view frames and held model, sounds); the print room rebuilt as the store cupboard with display spotlights (`spotlight`: Rendering, Lighting) and exhibit labels (wide posters); the staple gun moved to the secretary's desk; a `store` bench view. Then a class's health and walking speed (`Role.health`, `Role.speed`; `roles.become` scales your health on choosing; the meters' caps per player in `sim._cap`). Then the specials (`shared/specials.py`, GAME.md "Specials": charge got by holding E at a class's sources, which are dispensers of `charge` with a `role` and a `hold`; Q to go berserk, protocol 20; the gauge, tags over sources, the glow, the sounds; the clinical waste bin). Then tips for new players (`client/tips.py`). Merged 22 Dec 2026 (0.5.0). Heavy weapons: 4d | Two players in co-op, one of each, play differently against the same enemies |
| 4c | **Floor bosses** (`claude/floor-boss`, 0.6): a head of department on each floor, from one template (GAME.md, Enemies: The Boss), holding the floor's lift pass; a boss health bar. Started 22 Dec 2026; the plan agreed with the user: health scaled by the players (~600, +300 each more), each attack answered by a move (a telegraphed charge that stuns it against a wall; a fanned memo volley to sidestep; a floor shockwave to jump), quicker and wider when enraged at half health, no locked doors (co-op players walk back in), a health bar across the top once the fight starts. While it's developed, floor 1's boss waits in the break room (the user); its own big room with cover and charge sources later. Built (23 Dec 2026): the base (`shared/bosses.py`, `register_boss`: a boss from a name, a title and its thrown thing, every number defaulted; GAME.md, Enemies, "Bosses from one template"); attack kinds "charge" and "slam" and a throw's volley (`EnemyAttack.count`, `fan`, `enraged_count`, `start_beyond`, `daze`, `wave_speed`); `EnemyType.health_per_player`, `enrage_at`, `enraged_pace`, `enraged_haste`, `boss`; `Enemy.max_health` and `Enemy.attack` (which of several attacks a swing is); the "boss" brain's `move` and `dazed` goals (shared/brains.py); the slam's ring spread by the server (`ai._spread`, players on the ground under it hurt), drawn by the client from `BossSlammed`; `BossDazed`, `BossEnraged`; protocol 21. Client: `people.boss` from a `BossLook` (a default for generated bosses), scaled up (`people.scaled`), its moves' poses (`EnemyArt.moves`, `dazed`); the brochure; the slam's dust ring (`session.slam_rings`); the health bar (`hud.draw_boss_bar`); the bosses' voice and sounds, any boss's falling back to them (`soundscape.voice`, `hit_sound`, `call_for`). Floor 1: the Sales Manager with the gold pass, first in the break room, then (it was too cramped, the user found in play) in his own sales conference room off the corridor's east end; more coffee and health on the floor; a test loadout (`--loadout CLASS`: `roles.loadout`). Then right-click (GAME.md, Player characters, "Right-click"): `WeaponType.alt` ("block", "shove") and its numbers, `PlayerInput.alt`, `PlayerState.guarding` and `alt_ready_at`, `combat.blocked` (a hit's `source` and `thrown`), `attacks.shove`, `EnemyShoved` handled in `ai._shoved` (`steering.push`; a boss shoved into a wall dazed: `ai._slid_into`), `EnemyType.heft`; `Shoved`, `EnemyShoved`, `Blocked`; protocol 22; the held frames `keyboard_guard` and `mop_shove`, sounds `shove`, `shove_hit`, `block`, a tip and a help line (and others see a raised keyboard; the keyboard held across, not like a club; your shove shown on the click). Merged 24 Dec 2026 (0.6.0). Not yet: tuning the boss and right-click by play; bosses on generated floors (milestone 7) | Floor 1's boss, fought by both classes, drops the pass to go up |
| 4d | **Heavy weapons** (`claude/heavy-weapons`, 0.7): the nail gun and the disk drive (GAME.md, "The heavy weapons"), on floor 1 where you arrive (in the ground-floor lobby, for testing, until 0.7.1). Started 25 Dec 2026. Built: `weapons.NAIL_GUN`, `DISK_DRIVE` (slot 3; `WeaponType.splash`, `blast`, `stun`); `Role.kit` (what a class comes back with, its melee; its heavy comes up the lift too; since 28 Dec 2026, everything does) apart from `Role.weapons` (all that's its own); `roles.may_use` (ammo); `projectiles.flight` says where every shot stopped, hit or not, and `attacks.explode` sets a floppy off there (`Exploded`, protocol 23); its data freezes enemies (`EnemyStunned`, the "crashed" goal: `brains.crash`; drawn through the `CRASH_GREEN` table, as a hit's red is; how long's left the client works out itself, `animation.Crashes`, from the same `crash_ticks`), BLAST_BACK short of a wall: rounded for the wire it could land just inside one, and the blast then went through; blasts heard where they go off (`ai.NOISES["blast"]`). Client: `standin.in_flight` draws a shot by its weapon; `session.blast_sprites`; `viewmodel.HEAVY_AT`, `HEAVY_KICK`. The nail gun's scatter (`projectiles.scatter`) is worked out from the shooter's id and the ammo they've left, not the world's random numbers, so the nails drawn on the click go where the server's do, with nothing sent. Click prediction needed nothing for ten shots a second: as many shown as fired, up to 120 ms round trip in a simulation (from 60 ms their rhythm goes uneven). Held fire is ~15 KiB/s a client before zlib (staples ~10, standing still ~6). Balanced by scripted fights (GAME.md); a rule for a boss's floor's ammo and charge (`shared/supplies.py`, in the map checker: LEVELS.md, "Supplies"), and floor 1 stocked by it. Finished 25 Dec 2026 (0.7.0). Not yet: tuning by play and by ear; full explosives as something else; a floor's boxes counted by its players | Both classes' fights feel different at range, and neither outclasses the other |
| 7 | **Generated floors** (`claude/generator`, 0.9): floors from LEVELS.md's rules, generated on the server from a run's seed (Runs); 1-2 floors first, each ending at its boss | A run: the ground floor, two generated floors, each new every run |
| 8 | Floors up to 10, more enemy types and themes (GAME.md, floor order), the boss floor 11 (made, as the ground floor is) and the CEO | The whole climb, the CEO beaten: 1.0 |
| 6 | Ramp cells (sloped floors) for proper-looking stairs and full-storey mezzanines | A storey-high mezzanine reached by a ramp/stair |
| 5 | Level editor: may not be needed now floors are generated; perhaps a viewer for the generator's floors instead (decided when the generator's built) | Round-trips a map; shows mode readiness |

Not yet placed in the order: an **internet server** (the user wants one
soon, 20 Dec 2026; today play is on a LAN, at home or over Tailscale):
TCP already works across the internet with a forwarded port and the
password; the milestone is running it as a service on a server and
measuring whether UDP is worth it (Networking, "Internet play"). Also
parked: lighting (Visual fixes), a second audio pass (Sound, "Not yet"),
the Tea Trolley as a third class.

Heights were pulled forward (2b, 2c) because they changed how the renderer
and collision work, and the network protocol carries the results (`z`, pitch,
jump, crouch). Steps are a whole cell deep (2.7 m), so stairs look terraced;
ramp cells (a sloped floor, drawn with a closed-form ray-plane intersection)
are the fix.

## Working method

How decisions get made here, so a new session carries on the same way:

1. **Look before judging.** Render the view in question headless
   (`ok_doomer.client.headless`, or a script calling `Renderer.render` and
   `save_png`), crop and enlarge the problem area, and look at it. Measure
   when it's numeric (frame times with a fixed set of views; shade counts;
   light-map values at points) before saying what's wrong.
2. **Find the cause, not the symptom.** Most "looks wrong" reports so far
   had a mechanism behind them: light-map spill through doorways, texture
   noise quantising into blotches, a ceiling cutting a texture, a use point
   left behind when doors moved. Say what it is, with the evidence.
3. **Prefer the simplest thing that's right**: textures over boxes for flat
   things; one rule over per-thing options (doors at the end of their
   doorway, faced by how they open); config knobs for taste (lift,
   integer_scaling) rather than hard-coded choices.
4. **Be honest about costs and mistakes.** Benchmark changes to the frame
   (`python -m ok_doomer.client.bench`: fixed views; the golden frames
   show nothing else changed); when an estimate was wrong (the
   shade-curve palette), say so and change course; when a fix breaks
   something (the door push made doors one-way), revert it and write down
   why.
5. **Every change: tests, the four checks, docs, commit, push.** Tests pin
   behaviour (and fail without the change: check that). DESIGN.md (engine),
   GAME.md (content, [built]/[planned]), LEVELS.md (rules for maps and the
   generator) are updated with the change, including dead ends worth
   remembering.

Rules that have come out of it (details in the sections above):

- Gameplay speed before launch speed, always (the owner's rule, 5 Dec
  2026): slow work goes up front, behind the loading screen, or into a
  cache, never into play. A faster start is only worth having when it
  costs nothing in play (keeping baked results), never by doing work at
  first use mid-game: lazy box textures (~0.4 s off a start, a hitch the
  first time a model is drawn) were weighed and dropped for that.
- Textures: gentle variation sits mid-shade (10.0 +- 0.25, never 8.5 +- 0.5)
  or it blotches up close; lines that must read (joints, grout) a third
  darker than what's round them, not a fifth, or the colormap rounds both
  to one shade at some light levels and a wall goes flat at some
  distances (the breeze blocks' joints were 9 against 11-12: flat at 7 of
  the 32 levels, some half lit; at 7, only the darkest two:
  `textures.BLOCK_JOINT`, 8 Dec 2026); avoid gradients and noise on things seen close
  (doors, surrounds); thin lines read best near the axes; small things are
  a few pixels, keep them rare and square-on; draw for the stretch of the
  face (box faces and screens stretch textures once).
- Flat things are textures (desk paperwork, Post-its on screens); things
  with height are boxes (the Mac, the boss's desk); a one-off centrepiece
  of a dozen boxes is cheap, dozens of repeated boxes aren't.
- Which kind of model (decided 2 Dec 2026). Nothing in a map is drawn as
  voxels: voxels are a workshop for making sprites. Boxy, static, seen
  close or walked round: a box model (`client/boxes/`), right from every
  angle. Organic, posed or animated (people, enemies that walk): a voxel
  model baked to 16-view sprites (`client/models.py`, `people.py`), a
  model per pose, cheap however many are on screen. A boxy enemy can be
  either: a box model if it only slides about, sprites baked from its box
  model if it needs frames. One model per thing, never both: a sprite of
  a box model is baked from that box model by the renderer (as the held
  weapons and the start screen's showpiece are), not from a second,
  voxel copy.
- Light: the light map is a floor plan; faces take their light from the
  floor in front of them, faces above head height from a second map in
  which lintels and doors stop light. Shut opaque doors block light at
  their plane. Emergency light is the exit signs.
- Areas dress a floor: each cell's floor, ceiling and soffit, and the look
  of plain walls facing into it; doorways' side walls are linings.
- Doors: flush with the room they serve, the doorway a recess on the
  corridor side; hinged ones swing out into the recess (never into the
  corridor); glass and lift doors face their room and park leaving a strip
  of each leaf. Lifts are one cell off the lobby, their doors ~3 cm behind
  the lobby wall's face (`LIFT_SET`), flush in a steel architrave. Corridors 2 cells wide;
  recesses are cover. See LEVELS.md, "Doors and corridors".

## Open work

Noted at the end of a session, to pick up next:

- **The game on the boss's PC** (parked 28 Dec 2026, till after the floor
  generator; the pretend DOS stays as it is). Typing its name in
  `C:\GAMES` plays a tiny Doom-like level of our own, in our own engine,
  on the monitor: green (the PC's phosphor) and low resolution. Finishing
  it gives you a shotgun (all the user's decisions).
  - *Why not real Doom.* It was tried and worked: doomgeneric compiled as
    a windowless program, on Linux, Windows and macOS, ~0.5 MB, under
    1 ms a frame. Dropped for what it would add (C to build on three
    systems, files to ship and fetch, licences, no sound). It's in git's
    history: `packaging/doom/` at commit 73f67bb.
  - *Ours, not a copy.* The style is anyone's (a gun at the bottom
    middle, a face in the status bar, techbase rooms, imps' sort of
    monster); id's things aren't, credited or not: no E1M1 layout, no
    sprites, textures, sounds, music, logo or monsters of theirs. Credit
    id for the inspiration in ABOUT. Name: DOOMER.EXE proposed, so
    `dos.DISK`'s DOOM.EXE, its README and `DOOM_REFUSES` change with it.
  - *How* (not tried yet): a second session (`LocalSession`, a server in
    the process) on a small map of its own, with a small `Renderer`
    (160 x 100), its picture's brightness put on the GREEN ramp, drawn
    in `deskpc.GLASS`. While you're at the screen the office needn't be
    rendered, only simulated. Make the map's bakes at the loading
    screen, not on sitting down. Being hurt in the office still has you
    out of it. Esc: up from the desk, as now.
  - *The prize* touches the server: a message ("finished it": the
    protocol version bumps), checked only for sense (you're beside a lit
    PC, long enough, once a run each); fine among friends, not for a
    public server.
  - *The shotgun*: a proper Doom-style pump-action (the user, 28 Dec
    2026; not a hole punch), our own art and sound. It can be built and
    tested first. Everyone's, and one player's finishing gives it to the
    whole team (the user, 31 Dec 2026; the rest: GAME.md, "The whole set
    of weapons"). [Open: deathmatch or not.]

- **First sounds, to judge by ear** (`claude/audio`, 13 Dec 2026; made
  without being heard: the VM has no speakers). Most at risk: the
  Drones' moans (a voice made in code can come out a kazoo: if so,
  record one and drop it in by name); the balance of loudness between
  sounds (`@sound(loudness=)` in client/sounds.py; the hum's
  `HUM_LOUDNESS`); the footsteps' rate (one a cell walked: 3.5 a second
  at full speed, a jog's). Listen first with `python -m
  ok_doomer.client.sounds`, then in play.

- **Left over from `claude/feel` (0.1.1), to judge in play** (parked
  13 Dec 2026, merged before they were played):
  - The fists' shove (0.6 cells a punch, 5 damage): a Drone is pushed
    just out of its own reach and back in about one cooldown, so
    punching may hold one off for good. If it's too safe: `FISTS.shove`
    6 -> 4 (0.4 cells).
  - Dark skin's fist in a dim room: its shaded sides (the look's shade
    less 3) may go near black. If so, lift the held view's skin shades a
    little for dark looks (`viewmodel._kit`).
  - The view bob's size and the mop's low carry (`bob = 1.0` in the
    client config scales the bob; 0 turns it off).
  - Shoving players (fists in deathmatch): nothing shoves a player yet;
    it needs knockback in the predicted movement, better done with or
    after netcode.
- **Enemy tuning by play** (milestone 4, still open): wind-up fairness
  (0.25-0.45 s), Drones bunching in doorways, whether the swerve reads
  as menacing (GAME.md, NPC design).
- **Option, if held fire feels uneven** (most likely with the staple
  gun's 0.25 s cooldown): fold weapon timing into the movement
  prediction, as Quake III did (`PM_Weapon` in its shared `bg_pmove`).
  Today firing is predicted on its own (`client/firing.py`: a local
  cooldown never ahead of the server's), and held fire hands over to the
  server's timing every other swing (the server paces it from its first
  swing, a round trip after the click): a frame or so off, unnoticeable
  with the mop. The fix: `ready_at` and the switch delay advanced in
  `predict_move`, a predicted shot when a replayed input fires (with
  bookkeeping so a replay never shows one twice), `FirePrediction`
  dropped: one mechanism, held fire paced exactly as the server paces it.
- **The single-player loop is closed**: the ground floor, the lift ride,
  floor 1 (GAME.md, Game loop). Next: more floors; sound (lift music, the
  ding). Networking and the start screen are built (milestone 3); combat
  (3b) is under way (Combat above), enemies (4) after it.
- **Health and coffee** (GAME.md, Pickups; Networking above): two meters
  per player, coffee as armour (soaks a third of each hit). Built: the
  meters, coffee cups, the water cooler, the vending machine (a dispenser
  that needs power: `DispenserType.needs_power`), damage with coffee's
  absorption and the HUD meters (Combat, 1). To do: snack pickups.
- **Office objects to make** (GAME.md, Office furniture, the `planned`
  rows): a kitchen area (counter, sink, kettle, microwave, fridge, mugs);
  a photocopier, a fax
  on a stand, a coat stand, an ashtray bin, a flip chart, an overhead
  projector on a trolley, a fire extinguisher.
- **Visual fixes** (seen in play):
  - Darkness in the plant room: in emergency lighting it's nearly black,
    and the breaker has to be found in it. Measured (8 Dec 2026): the
    breaker's corner is at the unpowered ambient alone (0.1, lifted to
    0.22); the room's two exit signs light their doorways (0.5-0.67) and
    reach nowhere near it. Options: an emergency light of its own by the
    breaker (plant rooms must have one: a wall-mounted twin-spot battery
    unit, period-right, as a thing that adds an emergency light patch),
    the flashing beacon over the door (Cosmetic), or a higher unpowered
    ambient (every power cut lighter, not just here).
    Tried and rejected (8 Dec 2026): a prototype of the twin-spot unit,
    the beacon and a faked red glow (see-through boxes against the wall
    wearing a red copy of its texture, dithered at the edge). The glow
    read as a stain on lit walls and as grit up close, and coloured only
    the one wall. Parked: lighting gets its own branch
    (`claude/lighting`) after the current milestones. Real coloured
    light there is a nice-to-have, worth it only if it adds little to
    the cost of lighting. The cheap way: shading is already one lookup,
    `COLORMAP[level, texel]`. Tinted tables (one block of 32 levels per
    tint, each colour mapped to the nearest palette colour that has the
    tint) and a tint map baked beside the light map would make it
    `COLORMAP[tint * 32 + level, texel]`: one more gather and an add
    per shaded texel, the same size of table lookup. (The Build engine
    did this, with a palette lookup per sector.) Measure it with the
    benchmark before keeping it.
- **Cosmetic to-dos**, smaller polish noted along the way:
  - The lift ride's lurch: the car doesn't move (each storey is its own
    map; the ride is the panel counting, then the next map), so sell it
    with the camera: a dip of a few cm as it sets off (`LiftDeparting`),
    eased back, and a smaller bounce as it stops, as the eye height eases
    for a crouch. Client-side only. Sound (the hum, a ding, the doors)
    would do more, once there's audio.
  - A flickering fluorescent panel (one of the washrooms'): the light map
    is baked, so its pool would have to be switched on and off as a
    separate patch.
  - A flashing amber beacon over the plant room door (an indicator lamp,
    `blink`), drawing players to the power.
  - Wall clocks, stopped at the moment the power failed; ticking again
    once it's back (a powered box, its hands by the clock).
  - Lamps that cast light: the breaker's red lamp pulsing on its wall in
    the dark (needs light patches added and removed at run time, and
    colour, which the light map lacks).
  - More face parts: a quiff (the one asymmetric hairstyle), a ponytail,
    a hard hat (facilities); then desk photo frames and a staff photo
    wall, with the face generator.
  - Big glasses at poster distance can merge into a dark band: drop the
    top rim if it bothers.
  - The view from higher floors: lower the panorama's ground line per
    floor (more city), the moon in view from the offices too.
  - Lift doors on the emergency circuit (a firefighting lift): doors
    don't take `circuit=` yet.
- **A face generator, when something needs many faces** (a wall of staff
  photos, a photo frame on each desk, NPC portraits): a seeded
  `random_face(rng)` in `client/faces.py` picking each part of a `Face`
  (seed it from where it's used, so faces are the same every load). Add a
  few combination rules or weights then, once its use is known (no beard
  with a perm, a tie with a collar already holds, variety across a row);
  the cast (`CAST`) stays hand-picked. Until then the templates are the
  bank: every new template multiplies the faces possible.
- **Enemies: what they cost** (milestone 4, step 5, 11 Dec 2026).
  `python -m ok_doomer.server.bench` runs the server's tick on the ground
  floor in co-op with the power on, more and more Drones (the map's 12,
  then 24, 48, 96, the extra in open cells chosen with a fixed seed), and
  a worst case: two players running the corridor firing staples
  nonstop, nobody dying, so every Drone in earshot comes and swings.
  It prints ms a tick (median, p90, worst), split into the simulation,
  the enemies thinking and the snapshot (captured and encoded), and the
  snapshot's size; `--profile N` says where N Drones' time goes. On the
  cloud VM, after the two fixes below (before them in brackets):

  | Drones | tick ms | p90 | think | snapshot |
  |---|---|---|---|---|
  | 12 | 1.5 (1.7) | 2.2 | 0.9 (1.1) | 1.9 KB |
  | 24 | 2.2 (2.9) | 3.1 | 1.6 (2.1) | 2.5 KB |
  | 48 | 3.6 (5.1) | 5.0 | 2.9 (4.2) | 3.9 KB |
  | 96 | 9.6 (10.4) | 11.5 | 8.3 (9.5) | 6.6 KB |

  Thinking is ~0.06 ms a Drone up to 48, then the parts that look at
  every other Drone (keeping apart, bodies in the way) start to show.
  The server is meant for a Raspberry Pi, where CPython runs several
  times slower than here (not measured: an estimate): the ground
  floor's 12 have room, 48 at once in this worst case would not. The
  fixes: furniture looked up by cell (`sim.obstacles_near`, a grid
  built once a floor, `World.obstacle_cells`), not every desk checked
  for each body's move (players and shots use it too); `Routes`
  keeps its answers on which cells join and which are doorways (the
  map doesn't change), asked over and over by the straight-line checks;
  and a quick distance test before the exact one against other Drones.
  What's left is mostly `Routes.toward`'s straight-line checks, every
  Drone every tick. **Next lever, if a floor needs more**: re-plan less
  often (the waypoint kept for a few ticks, staggered by id: GAME.md
  plans thinking at ~10 Hz), then other Drones bucketed by cell. The
  snapshot grows ~56 bytes a Drone, sent 60 times a second to each
  client: 114 KB/s with 12, 400 KB/s with 96: nothing on a LAN, worth
  sending only what changed (built 18 Dec 2026: Networking, "Sending
  less"; now a standing Drone costs nothing, a moving one ~20 bytes). Frame
  time: the client benchmark's `corridor-drones` view, ten Drones down
  the corridor, two flushed from a hit: ~1.2 ms more than the corridor
  without them.
- **Rendering speed** (a laptop ran 45 fps where the desktop ran 90;
  networking costs the client ~0.1 ms a frame, measured: it's the
  renderer). A lobby frame on the cloud VM: 17 ms, spread over a dozen
  stages of 1-2 ms each (box models 2.2, light lookups 1.6, what's in
  view 1.3, wall texels, floors and ceilings, low blocks...): numpy's
  overhead per call and its temporary arrays, not one hot spot, and all
  of it on the CPU. Target: 60 fps on the laptop. In order:
  0. **The benchmark and golden frames** [built, `claude/optimisation`,
     5 Dec 2026]. `python -m ok_doomer.client.bench` renders twelve
     fixed views (`bench.VIEWS`: the lobby, its stairs, looking up, in
     a power cut, from the balcony; the open plan, crouched; the
     corridor with two players, one armed; the executive suite; the
     gents; two of the arena; since 11 Dec 2026 a thirteenth, the
     corridor with ten Drones), as the game draws them, and prints ms a
     frame (median, p90) and fps; `--stages` splits each by the
     renderer's stages (with the profiler on: slower, in proportion).
     Run it on the laptop too: the same views, so the numbers compare.
     `tests/test_golden_frames.py` draws the same views and checks
     every pixel against `tests/golden/frames.npz` (147 KB): a change
     meant to be faster must change nothing. One that's meant to change
     the picture fails it as well: look at the PNGs it saves in
     `out/golden/` (expected, drawn, the differences in magenta), then
     keep the new frames with `OK_DOOMER_UPDATE_GOLDEN=1 .venv/bin/pytest
     tests/test_golden_frames.py`. The frames are the same run to run
     and with the bake cache on or off. Two of the views the ad hoc
     benchmarks used before were wrong: "lobby stairs" had its camera
     inside the lift wall (a mostly black frame), "corridor" was the
     secretary's office. Baseline, the cloud VM (ms a frame, median):

     | View | ms | | View | ms |
     |---|---|---|---|---|
     | lobby | 15.7 | | open-plan | 9.7 |
     | lobby-stairs | 18.2 | | open-plan-crouched | 14.2 |
     | lobby-up | 17.9 | | corridor | 8.4 |
     | lobby-power-cut | 15.9 | | executive | 8.5 |
     | balcony | 13.6 | | gents | 10.3 |
     | | | | arena | 14.6 |
     | | | | arena-far | 9.9 |

     The worst is the lobby from in front of reception, towards the
     stairs (the broken view had hidden it).

     The stages: box models are the office's biggest (5-8 ms; the
     gents and crouched among desks the most), changes of space the
     lobby's and the arena's (8-11 ms), light lookups 1-3 ms inside the
     rest, ray casting 0.3 ms, sprites under 0.3 ms (two players).
  1. **Box models first** (measured, a lobby view: building the list of
     ~590 boxes 0.75 ms, under 4% of a 20 ms frame, so caching the ones
     that don't move would save ~0.5 ms at most: an early guess said
     more; drawing them 5.6 ms, 28%: the biggest stage). Compile
     `_draw_boxes` with numba; cache static placements along the way.
     **Done instead without numba** (5 Dec 2026; numba waits on the GPU
     question, Packaging): boxes as rows of arrays (`client/boxrows.py`).
     Every frame had gathered ~1,200 boxes into a list (each thing's
     model placed again), filtered them for power a box at a time, culled
     them in a Python loop (`_in_view`) and read each one's fields back
     out into arrays. Now each thing's boxes are made into rows the first
     time it's seen and kept (a taken pickup isn't in the next frame's
     sprites, so its rows go too; a spinning one's height and turn are
     put right each frame by `_placed`'s own sums), the map's once a map,
     the doors' each frame; then the distance cut, the power (lamps by
     the clock, blank screens) and the culling are numpy over all rows at
     once, in the order the list had (first drawn wins a tied pixel).
     Every golden frame is unchanged; `tests/test_boxrows.py` holds the
     rows to `_placed` and `_powered` (kept as the reference) at five
     times, power on and off, and the culling to the old loop, column for
     column, from 19 cameras. Saved, the old and new alternated three
     times on the cloud VM: 0.7-3.1 ms a frame, mostly 1.5-2 (balcony
     15.9 -> 13.0, open plan crouched 16.4 -> 13.3, the worst view, the
     lobby towards the stairs, 19.2 -> 17.7). **Measuring, learnt here**:
     the profiler (`bench --stages`) halves this stage, but it charges
     every Python call it traces, so it overstates loops of Python calls
     and understates numpy; the VM's speed also drifts by 10-20% over a
     day. A change's gain is the old and new benchmarked side by side,
     alternating; the stages only say where to look.
  1b. **The upper pass, sparse** (5 Dec 2026). `_draw_upper` (bulkheads
     where a ceiling steps down, ceilings not at the default height:
     the atrium, soffits over doorways) worked out the texel, the light
     and the dither for every pixel of its band, then kept the few that
     passed; the lower pass already worked only on those (`np.nonzero`
     of the masks). Now the upper does the same: masks by comparisons over
     the band, the rest per pixel drawn (`_ceiling_light` takes pixels,
     `_dithered` went: `_dithered_at` serves both passes). Every golden
     frame unchanged, and the twelve views drawn flat-coloured, unlit and
     both match the commit before too. **Measured** (the fastest of 200
     frames, the old and new alternated: the median was too noisy on the
     VM to see 2 ms; a view without the pass read 1.9 ms "slower"): the
     pass itself, lobby 3.9 -> 2.3 ms, towards the stairs 4.2 -> 2.1,
     looking up 6.4 -> 4.5; the open plan and corridor 0.3-0.6 ms less;
     the arena 0.2 ms more (its two-storey ceiling fills much of the
     band, so most pixels pass and gathering them costs a little more
     than doing them all; not worth a second way for 0.2 ms). The worst
     view's whole frame, 17.3 -> 14.8 ms.
  1c. **Light lookups, fewer and cheaper** (5 Dec 2026). A frame asked
     the light map 12-31 times (counted per view; ~2 ms in the lobby and
     the arena). Each layer of changes of space worked out two light
     levels for its faces up front, a riser's and a bulkhead's, and most
     layers draw neither: now each is made the first time a pixel wants
     it (`Renderer._face_level`), 2-7 fewer lookups a frame. And
     `LightMap.at` reads its four samples from a copy of the map padded
     by its last row and column and flattened, made once (a map's values
     never change): flat indices, no clamping at the edges (the copies
     are what clamping read). The same to the last bit as before, at
     20,000 points and on and off the edges (tested against the old
     lookup); 1.24-1.48x faster at the sizes the game asks for (115 to
     18,376 points, timed alternately in one process). Every golden frame
     unchanged, and flat, unlit and both match the commit before. The
     frame: 0.5-1 ms less in most views (the fastest of 200, alternated;
     the VM was busy, so a few tenths either way is noise).
  1d. **Changes of space: measured, and a numpy fix tried and dropped**
     (5 Dec 2026). With 1-1c done, changes of space (the lower and upper
     passes) are the dearest stage, the arena's most of all. Timed part
     by part, with pixels tested against pixels drawn (a probe in a
     scratch copy; ms a frame, the arena):

     | Part | ms | Tested per drawn |
     |---|---|---|
     | desk fronts (risers) | 1.35 | 4 |
     | see-through desk backs | 0.95 | 25 |
     | raised tops: seams, texels, light, dither | 1.48 | per pixel drawn |
     | railings | 0.43 | 14 |
     | contact shadows | 0.33 | 37 (over 10,000 in the lobby) |
     | bulkheads (upper) | 0.65 | 45 |
     | ceilings not at the default height (upper) | 1.96 | 3 |

     The ceilings (3.4 ms looking up in the lobby, 22,000-40,000 pixels)
     and the raised tops are work on pixels actually drawn, at about 30
     ns a pixel each for texels and light, where the compiled default
     floor and ceiling do a whole screen for about 20 ns a pixel all in:
     the case for compiling them, or for the GPU. The parts testing far
     more than they draw looked like a numpy fix: test each column's
     strip of rows, not the band (candidates widened by a row each end,
     then the part's own exact test, so the same pixels: 600 random
     frames on every map, game and flat-unlit settings, all identical to
     the commit before). **It didn't pay**: 0.2-0.5 ms less in the lobby
     and balcony, 0.4 ms more in arena-far, nothing in the arena (the
     fastest of 200 frames, alternated); strips only for the three
     wasteful parts, ±0.1 ms and arena-far still 0.35 ms worse. Comparing
     a band of booleans is cheap in numpy (microseconds for 50,000);
     gathering candidates pixel by pixel isn't, so strips win only where
     waste is extreme, and lose it back where desks are dense. The probe's
     times per part included their drawing, read at first as mask
     building: the estimate (1.5-2 ms) was wrong. Reverted; numpy has
     little left to give here. What's left is per-pixel work (compiling,
     or the GPU: a future version), weighed against the frame being
     within budget already: the laptop's worst view 15.4 -> 12.0 ms over
     1-1c.
  2. **Then the other hot stages with numba**, as the ray casting was
     (`client/fastcast.py`, now 0.25 ms): light lookups, what's in view,
     sprites, floors and ceilings, a stage at a time, the dearest first,
     measured each time. Plain loops compiled to machine code: no Python
     per call, no temporary arrays. Guard: fixed views rendered by the
     old code and the new must match pixel for pixel. Guess, to be
     measured: 2-5x a stage, the frame 17 -> 8-10 ms.
  3. **Later, the graphics card.** First the cheap part: let it do the
     final nearest-neighbour scale to the window (a CPU cost every frame,
     worst full screen on a big monitor). Then, maybe, a GPU renderer
     (OpenGL, e.g. `moderngl`): the world as real 3D triangles drawn at
     320x200 and scaled up, the palette look kept by a shader, as GZDoom
     draws Doom's maps; it would lift the ray caster's limits (sloped
     floors, milestone 6, come free) but is a rewrite of the renderer.
     The server never draws: the Pi isn't affected either way.
- **Networking (milestone 3)**: built (Networking above, in build
  order: spawning in `shared`, snapshots, the protocol, the server core,
  TCP, bots, the networked client, lag measured and prediction, then
  single-player on the in-process server, the CPU cut, the lag proxy and
  F3 stats, who's here and names). To do, in this order:
  1. **Host from the game, find games on the LAN, a start screen.**
     [built: finding games, the start screen, hosting (Networking above)].
     Built differently from the first plan: hosting runs the dedicated
     server as a child process (not `LocalSession`'s in-process server,
     which ticks in lockstep, nor a thread, which slowed frames), and
     clients ask by UDP broadcast rather than servers announcing
     (Fedora's firewall needs the discovery port, 5028, opened). A start
     screen in the green terminal style: SINGLE PLAYER / HOST GAME / JOIN
     GAME (games found, and an address to type as a fallback).
  2. **Rejoin after a dropout** [built]: back within 30 s
     (`ServerConfig.rejoin_seconds`) with the same name (any case), you
     get your player back (where you were, health, coffee; beside it if
     someone's there now), under a new id (ids aren't reused, so a late
     message from the old connection can't reach the new one); HUD: "ANN
     REJOINED". The server keeps who left (`GameServer.departed`, by name)
     until then, or for the whole of a run (28 Dec 2026: Runs). Back before the old connection's timed
     out (a Wi-Fi blip: it's only gone quiet): a join with the name of
     someone silent for 1 s replaces them (`PlayerLeft` "reconnected", not
     news). The start screen offers REJOIN for the 30 s after a game
     joined (from a run, for good, with no countdown), in a block of its own at the top ("LAST GAME: address - 26
     S", counting down; selected, with why, if you dropped; not after the
     server shut down). The name is the key: fine on a LAN; over the internet, with
     the password and TLS (5 below), a token from the server instead.
     **Same names**: a name already in the game (whatever its case: it's
     shown in capitals) is numbered, the first keeping it: BOB, BOB002,
     BOB003 (cut to fit 16), a number freed used again; the client says
     "THERE'S A BOB HERE ALREADY: YOU'RE BOB002". A numbered player who
     drops and joins again asking for BOB gets BOB002 back, state and all;
     reconnecting replaces a silent BOB002 as it does a silent BOB.
  - **The pause menu** [built] (`client/pause.py`): Esc in a game, or
    the window losing focus. Over the game, darkened: RESUME first (Esc
    twice, or Esc then Enter, and you're back), then leaving, worded for
    what it does: QUIT TO MENU (single-player), LEAVE GAME (joined: can be
    rejoined), END GAME / END GAME FOR 2 OTHERS (hosting). Single-player
    truly pauses (no inputs sent, so its lockstep server doesn't tick); on
    a server it can't, so it says "THE GAME GOES ON - YOU STAND STILL".
    The start screen is for what's out of a game: REJOIN, not resume.
  3. **Text chat** [built]: T, type, Enter (Esc drops it); `Say` to the
     server, a `Chat` event to everyone, in the HUD's stacked messages
     as "NAME: text" for 8 s. Keys typed aren't controls meanwhile.
  4. **Close the milestone** [merged: `claude/networking` into `main`,
     PRs #2-#6]: the Pi over Wi-Fi still to test (the lag proxy stands
     in until then); milestone 3b on `claude/combat` (the crouch sprite's head above the
     body's height: done there, `sim.hit_span`).
  5. **Playing over the internet, safely.** Recommended: no open port
     at all, but a private encrypted network between the players
     (Tailscale, or WireGuard / ZeroTier): install it on the Pi and each
     player's machine, share the Pi, join its address (`--connect
     100.x.y.z:5029`) as on the LAN. Nothing to scan or flood, only those
     invited, encrypted, no router setup, and it works behind an ISP's
     CGNAT (where forwarding a port is impossible). Where the server
     stands today (reviewed): it never runs or loads anything a client
     sends (messages only steer a player; maps are the server's own
     files) and refuses malformed data, but anyone who finds the port
     can join, traffic isn't encrypted, and floods aren't limited. If a
     port is ever opened instead, build first: (a) a server password in
     the hello; (b) TLS (`ssl`, asyncio has it), so the password isn't
     sent in the clear; (c) flood limits: clients' lines capped at a few
     KB (only the server sends big ones: maps), connections per address,
     handshakes pending at once; (d) the server as a systemd service, an
     unprivileged user, sandboxed (`NoNewPrivileges`, `ProtectSystem`);
     (e) the router forwards TCP 5029 to the Pi and nothing else (never
     SSH), the Pi kept updated. (a) and (c) are worth having on a LAN
     too. Over the internet, prediction keeps your own movement prompt;
     a lossy link stalls everything behind a lost packet (TCP): the lag
     proxy's `--loss` shows what that's like.
  Also, the host leaving (today: the game ends for everyone, as a "listen
  server" does; fine for now): (a) a warning first, if others are in
  [built: the pause menu's leaving item says "END GAME FOR 2 OTHERS";
  closing the window doesn't warn]; (b) or keep
  hosting when the host leaves: the server runs on for the others and
  stops when the last has gone (still ends if the host's machine
  crashes or loses power: a dedicated server, the Pi, is the answer for
  games that mustn't depend on one player; host migration isn't worth
  its complexity here).
  Also: `play.bat` for Windows [built] (Setup below), and its Linux twin
  `play.sh` [built] (adds an applications-menu entry, `.desktop`, once). LAN discovery on
  Windows: a broadcast to 255.255.255.255 can leave by a virtual adapter
  (WSL, Hyper-V, a VPN), so send to each local network's own broadcast
  address too (e.g. 192.168.1.255); keep typing an address as the
  fallback (Wi-Fi with AP isolation blocks broadcasts altogether).
  Later: server admin (kick, change map); joining mid-ride (you'd arrive
  on the floor the others are leaving). Debug text (fps, F3 stats) may go
  back to the system font if the pixel font gets in the way: fine either
  way.

## Setup

- Linux: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`,
  then `.venv/bin/python -m ok_doomer.client` (single-player: the ground floor,
  `maps/office.map`; or name a map, e.g. `maps/floor1.map`).
- Client settings: copy `client.example.toml` to `client.toml` and pass
  `--config client.toml`.
- Windows: native Python 3.11+ (not WSL) and a venv: `py -m venv .venv;
  .venv\Scripts\pip install -r requirements.txt`, then `.venv\Scripts\python
  -m ok_doomer.client` (`--connect HOST:PORT` to join). Hosting: allow
  Python through Windows Defender Firewall on Private networks when it
  asks, and the Wi-Fi must be a Private network, not Public. `play.bat`
  [built]: double-click to play (or a desktop shortcut to it): cds to its
  own folder, makes the venv on the first run, `git pull --ff-only` (so
  everyone's on the same version: different ones refuse each other;
  offline, it plays what it has), `pip install -r requirements.txt`,
  runs the client, and pauses if anything fails, so the error stays on
  screen. Windows line endings kept by `.gitattributes`.
- Use the Pi's IP rather than `.local` names (Windows mDNS is unreliable).
- Server on the Pi: standard library only, no install step:
  `python3 -m ok_doomer.server` from the checkout (port 5029). Bots:
  `python3 -m ok_doomer.bot --connect HOST:5029 --count 3`.
- Installed builds (no Python needed): `packaging/`, below.
- The game's own files (settings.json: your name and look; cache/: baked
  pictures and numba's compiled ray caster; hang.log, host.log) live in
  one data folder per platform (`client/paths.py`): `%APPDATA%\OK Doomer`,
  `~/Library/Application Support/OK Doomer`, `~/.local/share/ok-doomer`
  (or `$XDG_DATA_HOME`). A machine with the old `~/.ok-doomer` and no new
  folder keeps using the old one. `OK_DOOMER_HOME` names another.

## Packaging [spike, built]

The aim (decided 1 Dec 2026): a game anyone can install on Windows, Mac
and Linux and get updates for, open source, donations welcome; this build
is a proof of concept, but a good one. A packaging spike measured what
that takes and built the first pieces.

- **Build**: PyInstaller, one folder (`pyinstaller packaging/ok-doomer.spec`
  after `pip install -r requirements-build.txt`): `dist/ok-doomer/` with
  the game, Python and the maps inside it (`OK Doomer.app` on a Mac).
  `packaging/launcher.py` runs `ok_doomer/__main__.py`, one door in:
  `ok-doomer` is the game, `ok-doomer server ...` the dedicated server,
  `ok-doomer bot ...` a bot (from a checkout `python -m ok_doomer client
  ...` is the same; the old `python -m ok_doomer.client` still works).
  HOST GAME starts the server that way when installed
  (`hosting.server_command`; `python -m ok_doomer.server` has no meaning
  there). pygame-ce, numpy and numba all freeze with their own hooks; the
  frozen game ran headless on Linux, reached the game loop, and hosted.
- **The cost of numba**: 273 MB on disk, 103 MB compressed, of which
  llvmlite (LLVM) is 171 MB; without it the game would be ~100 MB / ~35 MB.
  numba compiles the ray caster on first launch (~3 s) and must cache it
  somewhere writable: inside an install it can't (a Mac app bundle,
  Program Files), so `client/__init__.py` points `NUMBA_CACHE_DIR` at the
  data folder's cache/ when frozen (numba's own fallback, ~/.cache/numba,
  works but leaves files behind an uninstall). Every stage compiled with
  numba deepens this dependency; weigh it against the GPU renderer (a
  future version) before compiling more of the renderer.
- **Start-up, measured** (the frozen game on the cloud VM, with the
  loading screen): the window at once; a first ever launch 5.9 s to the
  start screen (the sprites 1.2 s, numba compiling the renderer ~3.5 s,
  the rest), every later one 1.3 s. (Before the loading screen: 3.8 s of
  nothing, then the compile inside the first frame.)
- **The loading screen** [built] (`client/loading.py`): the window first,
  then everything slow, a line for each. Before it, the bakes ran as
  modules were imported (before any window) and numba compiled inside
  the first frame: a first launch showed nothing, then froze. Now the
  way in (`client/__main__.py`) imports only what draws letters
  (`client/display.py`: the window and the 8-bit frame, moved out of
  app.py and render.py; `client/text.py`: the plain text drawing, out of
  hud.py; a test checks nothing that bakes or compiles is imported
  before the window), opens the window, and does four steps, the screen
  saying which over a bar: DRAWING THE STAFF (the sprites), BUILDING THE
  FURNITURE (the box models' textures), WARMING UP THE RENDERER (a frame
  of the lobby thrown away: every compiled part used once, tested),
  POLISHING THE WEAPONS (the held frames). Nothing is done that wouldn't
  be done anyway: each step only makes it happen now. On a first run
  (nothing of this version in the bake cache: `bakecache.kept`), or once
  2 s have passed, it adds THE FIRST RUN TAKES A LITTLE LONGER. The hang
  watchdog is rested while a step runs (`Watchdog.rest`: slow isn't
  stuck) and armed again by the next frame shown. Closing the window
  while it loads quits. A map or `--connect` on the command line (for
  testing) goes straight in, as before.
- **The bake cache's key**: a hash of every source file; an installed build
  has none, so it hashes the version instead (`ok_doomer/version.py`,
  `VERSION`, which `pyproject.toml` must match: tested). Bump the version
  for a release, or installed players keep stale pictures.
- **Baking stays in the game** (decided 2 Dec 2026): no separate asset
  pipeline. The art is code, so the baker and the game are one program;
  a build step making asset files would be a second path that could
  disagree with the first (the stale picture the cache key prevents).
  And the two costs that matter can't be shipped anyway: players' looks
  are too many to bake ahead, numba's compiled code is the player's
  CPU's. So: bake on demand, keep it (`bakecache.py`), and say so on the
  first launch (the loading screen, to do). To do with it: keep the box
  models' textures in the cache too (0.5 s of every launch). Optional:
  the release build arrives warm, the workflow running the game's own
  bake once and shipping the files where the same lookup finds them
  (default resolution only: the held weapons' frames depend on it).
- **CI**: `.github/workflows/release.yml` builds all three on a `v*` tag
  (or by hand) and attaches the archives to a draft GitHub release
  (Releasing, above). Proven on
  the branch (1 Dec 2026): Windows 76 MB, macOS 63 MB, Linux 112 MB, each
  started headless on its runner: `ok-doomer --check` loads everything
  the loading screen loads (so numba compiles there) and stops where the
  start screen would open. macOS is
  `macos-latest` (Apple silicon); an Intel Mac build needs a second
  runner. Builds are unsigned: Gatekeeper and SmartScreen warn until
  there's a developer certificate (Apple ~£80 a year; Windows a
  code-signing certificate). Players right-click, Open (Mac) or "More
  info, Run anyway" (Windows) until then.
- **Updates**: `play.bat` and `play.sh` pull from git, right for a few
  friends, wrong for an installed game. **A newer version is said on the
  start screen** [built] (`client/updates.py`): an installed build asks
  GitHub once as it starts, on a thread (3 s at most), what the latest
  release is; newer than `VERSION`, the start screen says "VERSION 0.2.0
  IS OUT - SEE ABOUT" over its hint, and its ABOUT page has a button,
  GET VERSION 0.2.0 - OPENS YOUR BROWSER (`updates.open_page`: the
  releases page, a fixed address), where the player downloads it as the
  first time; settings carry over, being in the data folder, not the
  game's. (An installed Linux build hands the browser the library path
  from before PyInstaller changed it, `LD_LIBRARY_PATH_ORIG`: given the
  bundle's, a browser can crash.) Every start screen shows this version,
  top right. Only that: nothing is
  downloaded or installed, and what's written is built from the
  version's numbers, never GitHub's text. No network, no releases yet,
  an odd answer: no notice and no complaint (LAN games are often
  offline). `[updates] check = false` turns it off; a checkout never
  asks. Tags must be `v1.2.3`. **The game updating itself** from that
  button (download, check, swap the folder, restart) was weighed (3 Dec
  2026) and not built: a running program can't replace itself on
  Windows (a helper would), an unsigned Mac app can be refused again
  after a swap, and running downloaded code is trusted only as far as
  the GitHub account is secure. itch.io's app updates and patches games
  for us when the game's there; build our own only if not. To do: itch.io (free to list,
  pay-what-you-want and donations, `butler` pushes patches) as the shop
  front; Steam later, if ever. The protocol version already keeps
  mismatched versions from half-playing together.
- **Size, looked at again**: stripping LLVM's library saves 19 of its 179 MB
  (10%), and stripping bundled libraries is a known way to break them:
  not done.
- **Versions** (decided 11 Dec 2026, with the user: "we need to bump the
  v as we add"). `0.MINOR.PATCH` until 1.0, in `ok_doomer/version.py`
  (`VERSION`) and `pyproject.toml`:
  - **A milestone merged into `main` bumps MINOR** (0.1.0 -> 0.2.0).
    While its branch is in work it says the next number with `.dev0`
    (`0.2.0.dev0`, PEP 440's form, which pyproject.toml accepts): set by
    the branch's first commit, dropped by its pull request's last. A
    checkout of the branch says it's unfinished (the start screen shows
    V0.2.0.DEV0: the menus' font is capitals), and `main` only ever holds
    plain numbers.
  - **Anything merged between milestones bumps PATCH** (0.2.0 -> 0.2.1):
    a fix, tuning (the Drones' numbers after play), a level tweak, in its
    own small pull request with the bump in it.
  - **0.1.0** is everything up to and including milestone 4 (enemies): it
    was never released, and isn't renumbered. The first under this rule:
    `claude/feel` (between milestones: the view's bob, the mop held low,
    fists), 0.1.1; then audio's first sounds, 0.2.0 (taken ahead of
    netcode on 13 Dec 2026, which moved to 0.3.0.dev0).
  - **1.0.0: the full game loop** (the user, 11 Dec 2026: "procedural
    levels leading to boss fight", with the network improvements, the
    AI's development, classes and gameplay tweaks on the way there).
    What exactly counts is decided nearer the time.
  - **Releasing is separate**: a release tags whatever `main` says (below),
    and most versions are never released (releases are parked). A version
    in work is never released: `packaging/check_version.py` refuses one.
  - **The protocol version** (`shared/protocol.py`) stays its own
    integer, bumped whenever the wire format changes, whatever the game's
    version: it decides who can play with whom, the game's version says
    what's in it. Tying them would lock players apart over a fix that
    sends nothing different.
  - In code: `client/updates.py` reads `0.2.0.dev0` as older than the
    0.2.0 release; the bake cache keys on the whole string.
- **Releasing** (the steps; the first hasn't been done: Parked, below).
  The version is in two places, `ok_doomer/version.py` (`VERSION`) and
  `pyproject.toml`, and a test fails if they differ. For a release:
  bump both on a branch and merge it as any change; then tag `main`
  with the same number and push the tag (`git tag v0.2.0 && git push
  origin v0.2.0`). The workflow builds the three and makes a **draft**
  release with them attached, its notes the pull requests merged since
  the last release (decided 3 Dec 2026: drafts, so the owner publishes).
  A draft is seen only by the repository's people, and installed games
  can't see it (GitHub's "latest" skips drafts), so nothing is
  announced yet: download the builds from it and try them (Windows and
  Mac on a real screen, each release), give it a title and notes in
  place of the generated ones, then Publish release. Only then is it
  public, and the start screens of older versions say it's out. A draft
  left unpublished is a release nobody hears of. Its first
  step, `packaging/check_version.py`, fails the build, before anything's
  published, if the tag isn't `v` + `VERSION` (or pyproject.toml
  disagrees): a build whose number is wrong would tell its own players
  that their version is out. Then delete the tag (`git push origin
  --delete v0.2.0 && git tag -d v0.2.0`), fix it and tag again; if a
  build was bad after the check passed, delete its draft too (Releases
  page, the bin), or the next push of the tag makes a second. Bump the
  version for anything shipped: installed builds key their baked
  pictures on it. Leave releases ordinary (not drafts or pre-releases):
  GitHub's "latest", which the notice reads, skips those.
- **Who made it, on the menus** [built] (`client/about.py`: the names
  and addresses in one place). The start screen's ABOUT page: the
  version (and a newer one, if it's out), BUILT BY UMWELT STUDIO, the
  licence in two lines (the GNU GPL, 3 or later; share it and change
  it; no warranty), where the source, the licence and new versions are
  (the repository), and donations: "not open yet", until `about.DONATE`
  is given an address (none was made up: a guessed one could be
  someone else's). The pause menu carries one dim line along the
  bottom: OK DOOMER V0.1.0 - UMWELT STUDIO. To fit ABOUT in, the start
  screen's NAME and LOOK became one item, YOU: NICK, a page with your
  name first (Enter to type it) and your look under it; the main list
  stays six items, which is what fits at twice size with REJOIN's block
  above them. A SETTINGS page, when it comes, is a seventh: the list
  will need its lower items at normal size, or the three ways to play
  kept big and the rest small.
- **Parked** (2 Dec 2026: releases wait; the optimisation branch is
  next). Nothing here is broken; each is a decision or a job for later:
  - *The first release.* No tag has been pushed, so the workflow's
    `release` job (one archive per platform, attached to a GitHub
    release) has never run: the first `v*` tag is its test. To test the
    newer-version notice end to end: tag `v0.1.0` and install that
    build (no notice); bump `VERSION` and `pyproject.toml` to 0.1.1, tag
    `v0.1.1`; the 0.1.0 build then says "VERSION 0.1.1 IS OUT - SEE
    ABOUT". Only ordinary releases count (GitHub's "latest" skips
    drafts and pre-releases), and only installed builds ask.
  - *Two routes, named, at the first release* (decided 4 Dec 2026):
    **stable** is the released downloads, the players' route, and the
    README leads with it; **latest** is the git route (`play.sh`,
    `play.bat`: `main` on every launch, Python and git needed), for the
    owner and testers, in a section lower down framed that way. Most
    open-source games do the same: built downloads for players, the
    source for those who want today's. Why name them: a git player runs
    unreleased code under the last release's number (`main` says 0.1.0
    until the next bump), so "same version" means something only for
    downloads (the protocol version still refuses a mismatch cleanly),
    and two routes drift apart unless each has its job (the `play.sh`
    data-folder bug was that). Later, maybe: nightly builds (the
    workflow builds `main` on each merge, a pre-release called
    "nightly") so testers need no Python either; pre-releases don't set
    off the update notice.
  - *Windows and Mac on a real screen.* Proven headless on their
    runners (`--check`); nobody has looked at them. Linux has been.
  - *Signing* (Windows, Mac): when there's income.
  - *Donations*: no address yet (`about.DONATE`; the ABOUT page says
    "not open yet"). itch.io as the shop front, pay-what-you-want.
  - *Whose name*: "Umwelt Studio" is the credit; the copyright line
    names Nick Harding (right unless the studio is a company). A
    contributor agreement, before anyone else's code is merged
    (relicensing, or a shop's closed SDK, needs the code all yours).
    For a lawyer, if the money ever matters: "Doom" in the name is id
    Software's trademark; how copyright stands for code written with
    AI help is unsettled.
  - *A SETTINGS page*: a seventh item on the start screen, which fits
    six at twice size (see "Who made it", above).
  - *Start-up, smaller things*: the box models' textures in the bake
    cache (0.5 s of every start); a release build that arrives with its
    cache already made. Known wart: a checkout and an installed build
    on one machine share the cache folder under different keys, and
    each clears the other's bakes as old, so alternating between them
    bakes every time (a few seconds; its own subfolder for installed
    builds would fix it). Left as it is: only a developer runs both.
  - *An Intel Mac build*: a second macOS runner, if anyone wants one.
  - *numba*: nothing more of the renderer compiled until the GPU
    question (a future version) is talked through: it's 170 MB of every
    download already.
- **Still to do** before a first release, in order (2 Dec 2026). A tag
  today gives a working release for people who'll put up with a warning
  and a pause; these make it one for strangers:
  1. Run a build on a real screen: a window, full screen, the mouse
     grab, hosting from the menu. Linux: done (2 Dec 2026, the laptop:
     "works perfectly"). Windows and Mac: still only proven headless.
  2. Unsigned builds: Windows and Mac warn before running them. Done for
     friends: the README's "Play (download)" says what each warning is
     and how to get past it. A certificate once there's income.
  3. A loading screen for the first launch: done (above).
  4. "A new version is out" in the game: done (Updates, above).
  5. A licence: done. GPL 3 or later (`LICENSE`), chosen over MIT so
     that nobody can take the game, close its source and sell that:
     copies and changed versions stay open. Donations need no licence's
     leave. The owner isn't bound by it (may relicense, or link a
     shop's closed SDK) while the code is all theirs: decide on a
     contributor agreement before merging anyone else's work.
  6. Size: 63-112 MB a download, most of it numba's LLVM. Tolerable; a
     reason not to compile more of the renderer.
  Also: an Intel Mac build if anyone has one; the box models' textures
  kept in the bake cache (0.5 s of every start). What's left before
  itch.io is 1: someone trying the Windows and Mac builds.
