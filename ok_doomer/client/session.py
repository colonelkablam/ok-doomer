"""A game session: where the world lives, from the client's point of view.

NetworkSession (client/network.py) sends inputs to a server and draws its
snapshots; LocalSession (client/local.py), single-player, is the same on
a server in the game's own process. The game loop sees only this
interface.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from ok_doomer.client.boxes import PlacedBox, cubicle_door_boxes, door_boxes, switch_boxes
from ok_doomer.client.pixelart import ART_SIZE
from ok_doomer.client.render import Camera, Face, SpriteInstance, sprites_from_things
from ok_doomer.client.sprites import BLAST_FRAMES, BLAST_MIDDLE, DUST_GAP, SLAM_DUST, blast_name
from ok_doomer.shared.cubicles import CubicleDoor
from ok_doomer.shared.dispensers import Dispenser
from ok_doomer.shared.doors import Door
from ok_doomer.shared.enemies import Enemy, EnemyAttack
from ok_doomer.shared.events import Event
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.pickups import Loot
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.sim import door_panels, eye_height, obstacles_near
from ok_doomer.shared.specials import hold_ticks
from ok_doomer.shared.switches import POWER
from ok_doomer.shared.weapons import held
from ok_doomer.shared.world import World

if TYPE_CHECKING:
    from ok_doomer.client.network import NetStats
    from ok_doomer.shared.ai import EnemyView

EYE_EASE_SPEED = 2.5  # walls per second: standing <-> crouching in ~0.1 s


class GameSession(Protocol):
    @property
    def game_map(self) -> GameMap: ...

    def update(self, real_dt: float, player_input: PlayerInput) -> list[Event]:
        """Advance by real elapsed time; return events for sound/HUD."""
        ...

    def camera(self, view_angle: float, pitch: float = 0.0) -> Camera:
        """Where to draw from this frame. The client owns its view direction."""
        ...

    def sprites(self) -> list[SpriteInstance]:
        """Things to draw this frame (the renderer skips names with no art)."""
        ...

    def boxes(self) -> list[PlacedBox]:
        """Moving geometry to draw this frame: doors, as they are now."""
        ...

    def passes(self) -> frozenset[str]:
        """The ID passes the team holds, for the HUD."""
        ...

    def power(self) -> bool:
        """Is the floor's power on (lights, lifts)?"""
        ...

    def spawn_angle(self) -> float:
        """The way the player faced when they arrived on this floor. The
        session moves on to the next floor itself, when the lift gets
        there: `game_map` is then a different map."""
        ...

    def me(self) -> int:
        """Your player id."""
        ...

    def doors(self) -> list[Door]:
        """This floor's doors as they are now (for their sounds)."""
        ...

    def cubicle_doors(self) -> list[CubicleDoor]:
        """This floor's cubicle doors as they are now (for their sounds)."""
        ...

    def dispensers(self) -> list[Dispenser]:
        """This floor's dispensers, and what each has given whom (the
        charge sources' tags; how far a download's got)."""
        ...

    def boss(self) -> Enemy | None:
        """The boss you're fighting (it's after someone, or hurt), alive;
        None if none is (its health bar: client/hud.py)."""
        ...

    def boss_recharge(self) -> float | None:
        """That boss, once frozen by a floppy: how far (0..1) to when it can
        be again; None, it can be now."""
        ...

    def rummaging(self) -> tuple[str, float] | None:
        """Holding E at a charge source: what you're doing ("Downloading")
        and how far it's got (0..1); None, not (`rummage`)."""
        ...

    def enemies(self) -> list[Enemy]:
        """The enemies on this floor as last heard (dead ones too): where
        each is, for its sounds (client/soundscape.py)."""
        ...

    def enemy_views(self) -> list["EnemyView"]:
        """The enemies as the AI debug overlay draws them (shared/ai.py): their
        routes and memories only where the session has the server's world."""
        ...

    def say(self, text: str) -> None:
        """Chat to everyone in the game: it comes back, to everyone, as a
        Chat event."""
        ...

    def you(self) -> PlayerState | None:
        """Your own state as last known (health, coffee, frags, dead)."""
        ...

    def respawn_in(self) -> float | None:
        """Dead: seconds until you're back; alive: None."""
        ...

    def shoot(
        self, camera: Camera, muzzle: tuple[float, float, float], unconfirmed: int = 0
    ) -> None:
        """You fired (predicted) a weapon that shoots: its stand-in, from the
        drawn gun's `muzzle` (client/standin.py). `unconfirmed`: shots
        predicted, this one too, that the server hasn't confirmed (so your
        ammo as last sent doesn't count them)."""
        ...

    def loot(self) -> list[Loot]:
        """The weapons a boss left for you (shared/loot.py)."""
        ...

    def weapon_ready_in(self) -> float:
        """Seconds until the server says your weapon can next fire (0 if it
        can now), as of its last snapshot."""
        ...

    def alt_ready_in(self) -> float:
        """The same for right-click's shove."""
        ...

    def in_run(self) -> bool:
        """Is it a run, past the ground floor (shared/runs.py)?"""
        ...

    def solo(self) -> bool:
        """Is the game yours alone (single-player)? Then it can pause."""
        ...

    def names(self) -> dict[int, str]:
        """Every player's name by id, including those who've left."""
        ...

    def players(self) -> list[PlayerState]:
        """Everyone in the game now, you too, by id (the scoreboard's list)."""
        ...

    def frag_limit(self) -> int:
        """Deathmatch: the frags that win a round."""
        ...

    def round_over_in(self) -> float | None:
        """Between deathmatch rounds, or the campaign's runs: seconds until
        the next starts; else None."""
        ...

    def lives(self) -> int | None:
        """The team's lives left; None where they don't count (deathmatch,
        and the start floor: shared/runs.py)."""
        ...

    def mode(self) -> str:
        """The game's mode: "coop" or "deathmatch"."""
        ...

    def people(self) -> list[tuple[str, float, float]]:
        """Other players as last drawn (by `sprites`): (name, x, y), for
        names over their heads."""
        ...

    def net_stats(self) -> "NetStats":
        """How the connection's doing (F3)."""
        ...

    def ended(self) -> str | None:
        """Why the game's over (the server said goodbye, or went away), or
        None while it goes on."""
        ...

    def close(self) -> None:
        """Done with it (leave the server)."""
        ...


def static_sprites(world: World) -> list[SpriteInstance]:
    """The map's things that never move. Pickups aren't among them: they
    come from the world (they get taken)."""
    pickup_types = {p.type for p in world.pickups}
    return [s for s in sprites_from_things(world.map) if s.name not in pickup_types]


LOOT_TURN = 4.0  # seconds for a boss's drop to turn once round


def lying_pickups(world: World, me: int, now: float = 0.0) -> list[SpriteInstance]:
    """Pickups lying about, as player `me` sees them: a weapon stays for
    the next player (shared/pickups.py), but not for one who has it (the
    user, 20 Dec 2026): it's back if they lose it (deathmatch's death).
    Nor a box of their class's ammo they've had.
    And what a boss left for them (shared/loot.py), held or not,
    turning by the clock (`now`) so they stand out."""
    you = world.players.get(me)
    have = set(held(you.weapons)) if you is not None else set()
    turn = (now / LOOT_TURN) % 1.0 * math.tau
    left = [SpriteInstance(i.weapon, i.x, i.y, i.z, turn) for i in world.loot if i.owner == me]
    return left + [
        SpriteInstance(p.type, p.x, p.y, p.z, p.angle)
        for p in world.pickups
        if not p.taken and p.weapon not in have and me not in p.had
    ]


# Tags over charge sources (GAME.md, "Specials"): seen within TAG_RANGE
# cells (walls hide them: they're sprites), floating TAG_HEIGHT walls over
# the floor (over the PC on its desk, a server's top, a bin's lid).
# Brought out in front of its source by TAG_OUT cells (a server's against
# a wall: a tag over its middle was half in the wall), and spun by the
# clock, a turn each TAG_TURN seconds (the user, 22 Dec 2026).
TAG_RANGE = 10.0
TAG_HEIGHT = {"pc": 0.68, "server": 0.77, "bin_clinical": 0.4}
TAG_TALL = 0.25  # walls: the tallest tag (16 of the sprite's 64 rows), and a gap
# (a server's at 0.9 went into the plant room's ceiling: the user, 22 Dec
# 2026; now just over the cabinet, and never above a ceiling less TAG_TALL)
TAG_OUT = {"server": 0.3, "bin_clinical": 0.1}
TAG_TURN = 2.0


def charge_tags(
    world: World, me: int, sprites: Callable[[str, int], str], poses: int, now: float
) -> list[SpriteInstance]:
    """A tag over each of your class's charge sources that has charge left
    for you and is working (a server: with the power on), near you: the
    sprite `sprites(role, pose)` names (client/sprites.py, tag_name), its
    pose (one of `poses`) turning with the clock (`now`, seconds). The
    Newb sees none (nor anyone where classes aren't played: no role)."""
    you = world.players.get(me)
    if you is None or you.dead or you.role not in ROLES:
        return []
    power = POWER in world.flags
    out = []
    for d in world.dispensers:
        kind = d.kind
        if kind.role != you.role or d.left_for(me) <= 0 or (kind.needs_power and not power):
            continue
        if math.hypot(d.x - you.x, d.y - you.y) > TAG_RANGE:
            continue
        floor = world.map.floor_at(d.x, d.y)
        ceiling = world.map.ceiling_height(math.floor(d.x), math.floor(d.y))
        z = min(floor + TAG_HEIGHT.get(d.type, 0.5), ceiling - TAG_TALL)
        out_by = TAG_OUT.get(d.type, 0.0)
        x, y = d.x + out_by * math.cos(d.angle), d.y + out_by * math.sin(d.angle)
        pose = int(now / TAG_TURN * poses) % poses
        out.append(SpriteInstance(sprites(you.role, pose), x, y, z))
    return out


def rummage(world: World, me: int) -> tuple[str, float] | None:
    """Holding E at a charge source: what you're doing ("Downloading") and
    how far it's got (0..1); None, not."""
    you = world.players.get(me)
    if you is None or you.rummaging < 0 or you.rummaging >= len(world.dispensers):
        return None
    kind = world.dispensers[you.rummaging].kind
    done = (world.tick - you.rummage_at) / hold_ticks(world, kind.hold)
    return kind.doing, max(0.0, min(1.0, done))


def world_boxes(world: World) -> list[PlacedBox]:
    """Moving geometry as it is now: doors, switches, cubicle doors."""
    doors = door_boxes(world.doors, world.passes)
    return doors + switch_boxes(world.switches) + cubicle_door_boxes(world.cubicle_doors)


def ease_eye(eye: float, player: PlayerState, world: World, real_dt: float) -> float:
    """Eye height eases towards standing/crouching height rather than
    snapping, so crouching dips the view over ~0.1 s."""
    target = eye_height(player, world.config.movement)
    change = EYE_EASE_SPEED * real_dt
    return eye + max(-change, min(change, target - eye))


# -- bosses -----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Wave:
    """A boss's slam ring going out (from its BossSlammed): where, since
    when (the client's clock), and its slam (how fast, how far)."""

    x: float
    y: float
    began: float
    slam: EnemyAttack

    def radius(self, now: float) -> float:
        return self.slam.wave_speed * (now - self.began)

    def gone(self, now: float) -> bool:
        return self.radius(now) > self.slam.reach


def slam_rings(world: World, waves: list[Wave], now: float) -> list[SpriteInstance]:
    """Each ring as puffs of dust round it, DUST_GAP apart, on the floor
    (none in a wall)."""
    out = []
    for w in waves:
        r = w.radius(now)
        if r <= 0.0:
            continue
        n = max(6, round(math.tau * r / DUST_GAP))
        for i in range(n):
            a = math.tau * i / n
            x, y = w.x + math.cos(a) * r, w.y + math.sin(a) * r
            if world.map.wall_at(math.floor(x), math.floor(y)):
                continue
            out.append(SpriteInstance(SLAM_DUST, x, y, world.map.floor_at(x, y), a))
    return out


BLAST_SECONDS = 0.45  # a blast, from flash to its last pixels


@dataclass(frozen=True, slots=True)
class Blast:
    """A floppy going off (from its Exploded): where, since when (the
    client's clock)."""

    x: float
    y: float
    z: float
    began: float

    def gone(self, now: float) -> bool:
        return now - self.began >= BLAST_SECONDS


def blast_sprites(world: World, blasts: list[Blast], now: float) -> list[SpriteInstance]:
    """Each burst's picture now, its middle where the floppy went off (on the
    floor, half of it spills over the floor), whole beside a wall."""
    out = []
    for b in blasts:
        k = min(BLAST_FRAMES - 1, int((now - b.began) / BLAST_SECONDS * BLAST_FRAMES))
        z = b.z - BLAST_MIDDLE / ART_SIZE
        out.append(SpriteInstance(blast_name(k), b.x, b.y, z, against=faces_by(world, b)))
    return out


BLAST_WIDE = 0.5  # cells from a burst's middle to its picture's edge
BODY_SLACK = 0.08  # furniture's drawn within its box, not to its very edge


def faces_by(world: World, b: Blast) -> tuple[Face, ...]:
    """The surfaces a burst's picture could reach, that it's on the open side
    of: walls and blocks, the floor and ceiling, shut doors, furniture."""
    game_map = world.map
    cx, cy = math.floor(b.x), math.floor(b.y)
    faces = [Face(2, game_map.floor_at(b.x, b.y)), Face(2, game_map.ceiling_height(cx, cy))]

    def box(x0: float, y0: float, x1: float, y1: float, slack: float) -> None:
        for axis, at, out in (
            (0, x0, x0 - b.x),
            (0, x1, b.x - x1),
            (1, y0, y0 - b.y),
            (1, y1, b.y - y1),
        ):
            if 0.0 <= out < BLAST_WIDE:
                faces.append(Face(axis, at, slack))

    for y in range(cy - 1, cy + 2):
        for x in range(cx - 1, cx + 2):
            if game_map.floor_height(x, y) > b.z:
                box(x, y, x + 1, y + 1, 0.02)
    for d in door_panels(world):
        near, far = d.at - d.half, d.at + d.half
        if d.axis == 0:
            box(near, d.lo, far, d.hi, 0.02)
        else:
            box(d.lo, near, d.hi, far, 0.02)
    for ob in obstacles_near(world, b.x, b.y, BLAST_WIDE):
        if ob.top <= b.z:
            faces.append(Face(2, ob.top, BODY_SLACK))
        else:
            box(ob.x - ob.half_x, ob.y - ob.half_y, ob.x + ob.half_x, ob.y + ob.half_y, BODY_SLACK)
    return tuple(dict.fromkeys(faces))


BOSS_CALM = ("idle", "return")  # its goals before the fight


def fighting_boss(world: World) -> Enemy | None:
    """The living boss that's after someone (or has been hit): the
    nearest-to-dead first, if there's more than one."""
    on = [
        e
        for e in world.enemies
        if e.kind.boss and not e.dead and (e.goal not in BOSS_CALM or e.health < e.max_health)
    ]
    return min(on, key=lambda e: e.health / max(1, e.max_health)) if on else None
