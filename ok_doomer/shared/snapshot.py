"""Snapshots: the part of a World that changes during play, to send from the
server to clients (and, in single-player, from the in-process server to the
game).

A client builds its own World from the same map the server sent, so
everything the map fixes (walls, where each door is, what each pickup is)
is already there. A snapshot carries only what changes: the players, how
far open each door is, which pickups are gone, the passes and flags. It's
applied onto the client's world, overwriting those fields.

Doors, pickups and the rest are lists built from the map in the same order
on both sides, so they go positionally: each a tuple of its changing
fields' values, in the order listed in STATE below. Players come and go, so
they go whole, with their ids.

Every field of every entity type is listed below as changing (sent) or
fixed by the map (not sent); `tests/test_snapshot.py` checks that none is
left out, so a new field forces the choice.

Enemies go whole too, with their ids (they're the map's, but only in
co-op, and later floors' will come and go).
"""

import dataclasses
from dataclasses import dataclass
from typing import Any

from ok_doomer.shared.cubicles import CubicleDoor
from ok_doomer.shared.dispensers import Dispenser
from ok_doomer.shared.doors import Door
from ok_doomer.shared.enemies import ENEMY_TYPES, Enemy
from ok_doomer.shared.pickups import Loot, Pickup
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.shots import Projectile
from ok_doomer.shared.switches import Switch
from ok_doomer.shared.weapons import WEAPONS
from ok_doomer.shared.world import World, place_drops

# A field's value as sent: JSON-able scalars (a dict, a dispenser's `used`
# or a player's `ammo`, goes as sorted (key, number) pairs).
Value = int | float | bool | str | None | tuple[tuple[int | str, int], ...]
Row = tuple[Value, ...]

# Per entity type: the fields that change during play (sent), and those the
# map fixes (not sent).
STATE: dict[type, tuple[str, ...]] = {
    Door: ("open", "opening", "car_floor", "called", "arrive_in"),
    CubicleDoor: ("open", "opening"),
    Pickup: ("taken", "had"),
    Switch: ("on",),
    Dispenser: ("used",),
}
FIXED: dict[type, tuple[str, ...]] = {
    Door: ("id", "kind", "x", "y", "facing", "lock", "here"),  # here: the floor it's on
    CubicleDoor: ("id", "run_x", "run_y", "run_angle", "index", "count", "locked"),
    Pickup: ("id", "type", "x", "y", "z", "angle"),
    Switch: ("id", "type", "x", "y", "facing", "flag"),
    Dispenser: ("id", "type", "x", "y", "angle"),
}
# Players go whole: every field, `id` first. So do projectiles (they come
# and go: their ids say which is which).
PLAYER_FIELDS = tuple(f.name for f in dataclasses.fields(PlayerState))
PROJECTILE_FIELDS = tuple(f.name for f in dataclasses.fields(Projectile))
LOOT_FIELDS = tuple(f.name for f in dataclasses.fields(Loot))
ENEMY_FIELDS = tuple(f.name for f in dataclasses.fields(Enemy))

# The World's own fields: in the snapshot, or not (and why).
WORLD_SENT = (
    "players", "tick", "doors", "pickups", "passes", "switches", "dispensers",
    "cubicle_doors", "flags", "ride", "complete", "projectiles", "over_until",
    "enemies", "lives", "loot",
)  # fmt: skip
WORLD_NOT_SENT = {
    "map": "the client loads it from the map the server sent",
    "mode": "sent once, when joining",
    "config": "sent once, when joining",
    "rng": "the server's alone: clients never roll dice",
    "events": "sent alongside, in the same message",
    "obstacles": "fixed by the map",
    "screens": "fixed by the map",
    "next_id": "the server's alone: it numbers what comes and goes",
    "returns": "the server's alone: when taken pickups come back",
    "aftermath": "the server's alone: done with by the next tick",
    "tell_waiting": "the server's alone: its event is what's sent",
    "minds": "the server's alone: what enemies know (what they do about it is sent)",
    "routes": "the server's alone: where enemies' ways go (worked out from the map)",
    "obstacle_cells": "a lookup made from the map's furniture (by each end itself)",
    "drops": "fixed by the map (who carries what); where a drop lies, by its body",
}


@dataclass(frozen=True, slots=True)
class Snapshot:
    tick: int
    players: tuple[Row, ...]  # PLAYER_FIELDS values, one row per player, by id
    doors: tuple[Row, ...]  # STATE[Door] values, in World.doors order
    cubicle_doors: tuple[Row, ...]
    pickups: tuple[Row, ...]
    switches: tuple[Row, ...]
    dispensers: tuple[Row, ...]
    passes: tuple[str, ...]  # sorted
    flags: tuple[str, ...]  # sorted
    ride: float
    complete: bool
    projectiles: tuple[Row, ...] = ()  # PROJECTILE_FIELDS values, by id
    over_until: int = -1  # the next round's, or run's, tick (between them)
    lives: int = -1  # the team's (shared/runs.py)
    enemies: tuple[Row, ...] = ()  # ENEMY_FIELDS values, by id
    loot: tuple[Row, ...] = ()  # LOOT_FIELDS values, by id


class SnapshotMismatch(ValueError):
    """The snapshot doesn't fit this world: it's of another map."""


def capture(world: World) -> Snapshot:
    """The changing state of a world, as it is now."""
    return Snapshot(
        tick=world.tick,
        players=tuple(
            tuple(_out(getattr(p, f)) for f in PLAYER_FIELDS)
            for p in sorted(world.players.values(), key=lambda p: p.id)
        ),
        doors=_rows(world.doors, Door),
        cubicle_doors=_rows(world.cubicle_doors, CubicleDoor),
        pickups=_rows(world.pickups, Pickup),
        switches=_rows(world.switches, Switch),
        dispensers=_rows(world.dispensers, Dispenser),
        passes=tuple(sorted(world.passes)),
        flags=tuple(sorted(world.flags)),
        ride=world.ride,
        complete=world.complete,
        projectiles=tuple(
            tuple(_out(getattr(s, f)) for f in PROJECTILE_FIELDS)
            for s in sorted(world.projectiles, key=lambda s: s.id)
        ),
        over_until=world.over_until,
        lives=world.lives,
        enemies=tuple(tuple(_drawn(getattr(e, f)) for f in ENEMY_FIELDS) for e in world.enemies),
        loot=tuple(tuple(_out(getattr(i, f)) for f in LOOT_FIELDS) for i in world.loot),
    )


def apply(world: World, snap: Snapshot) -> None:
    """Overwrite a world's changing state with a snapshot's. The world must
    be of the same map (built from the same map text). Players not in the
    snapshot are removed; new ones are added."""
    _apply_rows(world.doors, Door, snap.doors)
    _apply_rows(world.cubicle_doors, CubicleDoor, snap.cubicle_doors)
    _apply_rows(world.pickups, Pickup, snap.pickups)
    _apply_rows(world.switches, Switch, snap.switches)
    _apply_rows(world.dispensers, Dispenser, snap.dispensers)
    players: dict[int, PlayerState] = {}
    for row in snap.players:
        sent = player_from_row(row)
        player = world.players.get(sent.id)
        if player is None:  # joined
            player = sent
        else:  # update in place, so anything holding it (a session) sees it move
            for name in PLAYER_FIELDS:
                setattr(player, name, getattr(sent, name))
        players[sent.id] = player
    world.players = players
    world.tick = snap.tick
    world.passes = set(snap.passes)
    world.flags = set(snap.flags)
    world.ride = snap.ride
    world.complete = snap.complete
    world.projectiles = [projectile_from_row(row) for row in snap.projectiles]
    world.over_until = snap.over_until
    world.lives = snap.lives
    world.enemies = [enemy_from_row(row) for row in snap.enemies]
    world.loot = [loot_from_row(row) for row in snap.loot]
    place_drops(world)  # (not sent: by the bodies, which are)


def player_from_row(row: Row) -> PlayerState:
    """A player as a snapshot sent them (PLAYER_FIELDS values)."""
    if len(row) != len(PLAYER_FIELDS):
        raise SnapshotMismatch(f"a player has {len(row)} fields, not {len(PLAYER_FIELDS)}")
    values: dict[str, Any] = dict(zip(PLAYER_FIELDS, row, strict=True))
    if not isinstance(values["id"], int):
        raise SnapshotMismatch(f"player id {values['id']!r}")
    for name in ("ammo", "levels"):
        pairs = values[name]
        if not isinstance(pairs, tuple):
            raise SnapshotMismatch(f"{name} {pairs!r}")
        values[name] = {str(k): int(v) for k, v in pairs}
    return PlayerState(**values)


def projectile_from_row(row: Row) -> Projectile:
    """A projectile as a snapshot sent it (PROJECTILE_FIELDS values)."""
    if len(row) != len(PROJECTILE_FIELDS):
        raise SnapshotMismatch(f"a projectile has {len(row)} fields")
    values: dict[str, Any] = dict(zip(PROJECTILE_FIELDS, row, strict=True))
    return Projectile(**values)


def loot_from_row(row: Row) -> Loot:
    """A boss's drop as a snapshot sent it (LOOT_FIELDS values)."""
    if len(row) != len(LOOT_FIELDS):
        raise SnapshotMismatch(f"a drop has {len(row)} fields")
    values: dict[str, Any] = dict(zip(LOOT_FIELDS, row, strict=True))
    if values["weapon"] not in WEAPONS:
        raise SnapshotMismatch(f"weapon {values['weapon']!r}")
    return Loot(**values)


def enemy_from_row(row: Row) -> Enemy:
    """An enemy as a snapshot sent it (ENEMY_FIELDS values)."""
    if len(row) != len(ENEMY_FIELDS):
        raise SnapshotMismatch(f"an enemy has {len(row)} fields")
    values: dict[str, Any] = dict(zip(ENEMY_FIELDS, row, strict=True))
    if not isinstance(values["type"], str) or values["type"] not in ENEMY_TYPES:
        raise SnapshotMismatch(f"enemy type {values['type']!r}")
    return Enemy(**values)


def _rows(entities: list[Any], kind: type) -> tuple[Row, ...]:
    return tuple(tuple(_out(getattr(e, f)) for f in STATE[kind]) for e in entities)


def _apply_rows(entities: list[Any], kind: type, rows: tuple[Row, ...]) -> None:
    fields = STATE[kind]
    if len(rows) != len(entities):
        raise SnapshotMismatch(f"{len(rows)} {kind.__name__}s, the world has {len(entities)}")
    for entity, row in zip(entities, rows, strict=True):
        if len(row) != len(fields):
            raise SnapshotMismatch(f"a {kind.__name__} has {len(row)} fields, not {len(fields)}")
        for name, value in zip(fields, row, strict=True):
            setattr(entity, name, _in(getattr(entity, name), value))


def _out(value: Any) -> Value:
    """A field's value as sent: dicts (a dispenser's `used`) as sorted pairs."""
    if isinstance(value, dict):
        return tuple(sorted(value.items()))
    out: Value = value
    return out


DRAWN_DIGITS = 3  # an enemy's floats, as sent: to 0.001 (cells: ~3 mm; radians: 0.06 deg)


def _drawn(value: Any) -> Value:
    """An enemy's field as sent: floats rounded (clients only draw enemies,
    never simulate them; a moving one's 17-digit position and angle were
    ~40% of its row: the ground floor's dozen Drones, moving, ~2.3 KB an
    update before, ~2.1 after)."""
    return round(value, DRAWN_DIGITS) if isinstance(value, float) else _out(value)


def _in(current: Any, value: Value) -> Any:
    """Back again: pairs into a dict where the field is one."""
    if isinstance(current, dict):
        if not isinstance(value, tuple):
            raise SnapshotMismatch(f"expected (key, value) pairs, got {value!r}")
        return {int(k): int(v) for k, v in value}
    return value


# -- deltas -----------------------------------------------------------------
#
# What changed from one snapshot to another, for the wire (docs/DESIGN.md,
# Networking, "Sending less"). `delta(old, new)` and `patch(old, d)` are a
# pair: patch(old, delta(old, new)) == new, exactly, so a client that patches
# what it holds ends up with the snapshot the server took, and nothing
# drifts. A delta names the tick of the snapshot it's against (`base`): over
# TCP that's always the one before; over UDP it would be whichever the
# client last said it had, with only the server's choice of base to change.

# A changed row: its key (index in the section, or id), then (field number,
# new value) pairs, flat: (3, 2, 14.5, 3, 9.25) is "row 3: field 2 is now
# 14.5, field 3 is 9.25". A moving player's row has a handful of its 21
# fields changed; the rest (name, look, ammo...) aren't sent again.
Edit = tuple[Value, ...]

# Rows in a fixed order, fixed by the map: the same count on both sides.
POSITIONAL = ("doors", "cubicle_doors", "pickups", "switches", "dispensers")
# Rows that come and go, `id` first.
BY_ID = ("players", "projectiles", "enemies", "loot")
# The rest: sent whole when changed.
SCALARS = ("passes", "flags", "ride", "complete", "over_until", "lives")


@dataclass(frozen=True, slots=True)
class Rows:
    """One section's changes. Positional sections only ever have `changed`."""

    changed: tuple[Edit, ...] = ()
    added: tuple[Row, ...] = ()  # new ids, whole (patched in after the rest)
    gone: tuple[int, ...] = ()  # ids
    # The ids in order, only when it isn't the old order (less `gone`) then
    # `added`'s: it never is today, but the patched snapshot must be exact.
    order: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True)
class Delta:
    """A snapshot as changes to the one at tick `base`. A section or value
    that's None didn't change (a corpse, a shut door: nothing)."""

    base: int
    tick: int
    players: Rows | None = None
    doors: Rows | None = None
    cubicle_doors: Rows | None = None
    pickups: Rows | None = None
    switches: Rows | None = None
    dispensers: Rows | None = None
    projectiles: Rows | None = None
    enemies: Rows | None = None
    loot: Rows | None = None
    passes: tuple[str, ...] | None = None
    flags: tuple[str, ...] | None = None
    ride: float | None = None
    complete: bool | None = None
    over_until: int | None = None
    lives: int | None = None


def delta(old: Snapshot, new: Snapshot) -> Delta:
    """What changed from `old` to `new` (both of the same map)."""
    changes: dict[str, Any] = {}
    for name in POSITIONAL:
        a, b = getattr(old, name), getattr(new, name)
        if len(a) != len(b):
            raise SnapshotMismatch(f"{len(a)} {name}, then {len(b)}: not the same map")
        pairs = enumerate(zip(a, b, strict=True))
        edits = tuple(_edit(i, ra, rb) for i, (ra, rb) in pairs if ra != rb)
        if edits:
            changes[name] = Rows(edits)
    for name in BY_ID:
        rows = _by_id(getattr(old, name), getattr(new, name))
        if rows is not None:
            changes[name] = rows
    for name in SCALARS:
        value = getattr(new, name)
        if value != getattr(old, name):
            changes[name] = value
    return Delta(old.tick, new.tick, **changes)


def patch(old: Snapshot, d: Delta) -> Snapshot:
    """`old` with a delta's changes made: the snapshot the delta was taken
    from. SnapshotMismatch if it doesn't fit (another base, a row that
    isn't there)."""
    if d.base != old.tick:
        raise SnapshotMismatch(f"a delta against tick {d.base}, but this is tick {old.tick}")
    values: dict[str, Any] = {"tick": d.tick}
    for name in POSITIONAL:
        rows: tuple[Row, ...] = getattr(old, name)
        change: Rows | None = getattr(d, name)
        if change is not None:
            if change.added or change.gone or change.order is not None:
                raise SnapshotMismatch(f"{name} don't come and go")
            edited = list(rows)
            for e in change.changed:
                i = e[0]
                if not isinstance(i, int) or not 0 <= i < len(edited):
                    raise SnapshotMismatch(f"no {name} row {i!r}")
                edited[i] = _edited(edited[i], e)
            rows = tuple(edited)
        values[name] = rows
    for name in BY_ID:
        rows = getattr(old, name)
        change = getattr(d, name)
        if change is not None:
            rows = _patch_by_id(name, rows, change)
        values[name] = rows
    for name in SCALARS:
        value = getattr(d, name)
        values[name] = getattr(old, name) if value is None else value
    return Snapshot(**values)


def _edit(key: int, old: Row, new: Row) -> Edit:
    if len(old) != len(new):
        raise SnapshotMismatch(f"row {key} has {len(old)} fields, then {len(new)}")
    edit: list[Value] = [key]
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        if a != b:
            edit += (i, b)
    return tuple(edit)


def _edited(row: Row, edit: Edit) -> Row:
    pairs = edit[1:]
    if len(pairs) % 2:
        raise SnapshotMismatch(f"an edit of row {edit[0]!r} has an odd number of values")
    out = list(row)
    for i, value in zip(pairs[::2], pairs[1::2], strict=True):
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(out):
            raise SnapshotMismatch(f"no field {i!r} in a row of {len(out)}")
        out[i] = value
    return tuple(out)


def _by_id(old: tuple[Row, ...], new: tuple[Row, ...]) -> Rows | None:
    before = {row[0]: row for row in old}
    changed: list[Edit] = []
    added: list[Row] = []
    for row in new:
        was = before.get(row[0])
        if was is None:
            added.append(row)
        elif was != row:
            key = row[0]
            assert isinstance(key, int)
            changed.append(_edit(key, was, row))
    ids = [row[0] for row in new]
    kept = set(ids)
    gone = tuple(k for k in before if k not in kept)
    natural = [k for k in before if k in kept] + [row[0] for row in added]
    order = None if natural == ids else tuple(ids)
    if not (changed or added or gone or order):
        return None
    return Rows(tuple(changed), tuple(added), gone, order)  # type: ignore[arg-type]


def _patch_by_id(name: str, rows: tuple[Row, ...], change: Rows) -> tuple[Row, ...]:
    by_id = {row[0]: row for row in rows}  # (dicts keep their order)
    for key in change.gone:
        if by_id.pop(key, None) is None:
            raise SnapshotMismatch(f"no {name} {key} to go")
    for e in change.changed:
        if e[0] not in by_id:
            raise SnapshotMismatch(f"no {name} {e[0]!r} to change")
        by_id[e[0]] = _edited(by_id[e[0]], e)
    for row in change.added:
        if not row or row[0] in by_id:
            raise SnapshotMismatch(f"{name} {row[:1]!r} added twice")
        by_id[row[0]] = row
    if change.order is None:
        return tuple(by_id.values())
    if len(change.order) != len(by_id) or set(change.order) != set(by_id):
        raise SnapshotMismatch(f"{name}' order isn't of the ids there")
    return tuple(by_id[k] for k in change.order)
