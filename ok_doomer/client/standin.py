"""Your own shots, drawn from the gun: stand-ins launched on the click.
(Staples first; nails and floppies fly the same way.)

The real staple is the server's: fired from your eye along the crosshair,
so it hits what the crosshair is on. But the gun's drawn low on the right,
and a staple appearing in the middle of the view doesn't come out of it;
and the server's only arrives a round trip after the click, already out
past the gun. So, as shooters have long drawn tracers: a stand-in, launched
here the moment the click fires (with the predicted shot, client/firing.py),
starting at the gun's muzzle and bending onto the real line within
CONVERGE cells (eased), then flying exactly that line, by the server's own
rules (shared/projectiles.py: the same start, the same speed, stopped by the
same walls, furniture and players, the players as last sent). Your own
staples from the server aren't drawn (client/network.py): no second copy,
no jump when it arrives. What a staple hit is still the server's alone.
"""

import math
from dataclasses import dataclass

from ok_doomer.client.pixelart import ART_SIZE
from ok_doomer.client.render import Camera, SpriteInstance
from ok_doomer.client.sprites import (
    FLOPPY_SPRITE,
    NAIL_MIDDLE,
    NAIL_SPRITE,
    STAPLE_MIDDLE,
    staple_name,
)
from ok_doomer.shared.projectiles import LIFE_SECONDS, abreast, launch, scatter, travel
from ok_doomer.shared.shots import Projectile
from ok_doomer.shared.sim import door_panels
from ok_doomer.shared.weapons import WeaponType
from ok_doomer.shared.world import World

CONVERGE = 1.5  # cells flown by which a stand-in is on the real line
SHOW_AFTER = 0.5  # cells flown before a stand-in's drawn (a frame or two at 20 cells/s)
TUMBLE_FRAME = 0.04  # seconds a tumble pose shows (8 poses: about three turns a second)


def staple_in_flight(x: float, y: float, z: float, heading: float, age: float) -> SpriteInstance:
    """A staple in flight (a stand-in, or another player's) at (x, y, z),
    tumbling end over end by the clock (cosmetic): its voxel poses in turn
    (sprites.staple_pose), facing the way it flies."""
    name = staple_name(int(age / TUMBLE_FRAME))
    return SpriteInstance(name, x, y, z - STAPLE_MIDDLE / ART_SIZE, heading)


FLOPPY_SPIN = 14.0  # radians a second it spins, flat, like a frisbee


def in_flight(
    kind: str, x: float, y: float, z: float, heading: float, age: float
) -> SpriteInstance:
    """A player's shot in flight, by the weapon that fired it: a nail, a
    floppy spinning, else a staple tumbling."""
    if kind == "nail_gun":
        return SpriteInstance(NAIL_SPRITE, x, y, z - NAIL_MIDDLE / ART_SIZE, heading)
    if kind == "disk_drive":
        return SpriteInstance(FLOPPY_SPRITE, x, y, z, (heading + age * FLOPPY_SPIN) % math.tau)
    return staple_in_flight(x, y, z, heading, age)


@dataclass(slots=True)
class StandIn:
    shot: Projectile  # where the real one would be: on the line from the eye
    offset: tuple[float, float, float]  # the muzzle, from the line's start
    flown: float = 0.0  # cells
    age: float = 0.0  # seconds

    def drawn_at(self) -> tuple[float, float, float]:
        """Where it's drawn: on its line, less the muzzle's offset fading as
        it flies (smoothstep: leaves the gun, eases onto the line)."""
        t = min(1.0, self.flown / CONVERGE)
        left = 1.0 - t * t * (3 - 2 * t)
        ox, oy, oz = self.offset
        return self.shot.x + ox * left, self.shot.y + oy * left, self.shot.z + oz * left


class StandIns:
    def __init__(self) -> None:
        self.flying: list[StandIn] = []

    def launch(
        self,
        world: World,
        me: int,
        camera: Camera,
        muzzle: tuple[float, float, float],
        weapon: WeaponType,
        left: int,
    ) -> None:
        """A stand-in from the eye (`camera`) as the server fires one, drawn
        from the `muzzle` (forward, right, up from the eye, in cells and
        walls: where the drawn gun's nose is); `left`, the ammo you'll have
        after it, says how it scatters, as the server's will (`scatter`)."""
        radius = world.config.movement.radius
        angle = scatter(weapon, me, left, camera.angle)
        start = launch(camera.x, camera.y, camera.z, angle, camera.pitch, weapon.speed, radius)
        x, y, z = start[:3]
        forward, right, up = muzzle
        cos_a, sin_a = math.cos(camera.angle), math.sin(camera.angle)
        # Right of the facing (cos, sin) is (-sin, cos): y points down.
        mx = camera.x + forward * cos_a - right * sin_a
        my = camera.y + forward * sin_a + right * cos_a
        mz = camera.z + up
        for dx, dy in abreast(weapon.count, angle):
            shot = Projectile(
                0, weapon.name, me, x + dx, y + dy, z, *start[3:], 0, level=weapon.level
            )
            self.flying.append(StandIn(shot, (mx - x, my - y, mz - z)))

    def fly(self, world: World, real_dt: float) -> None:
        """On by `real_dt`, as the server's would fly (`travel`)."""
        doors = door_panels(world) if self.flying else []
        still = []
        for s in self.flying:
            s.age += real_dt
            if s.age >= LIFE_SECONDS:
                continue
            shot = s.shot
            s.flown += math.sqrt(shot.vx**2 + shot.vy**2 + shot.vz**2) * real_dt
            if not travel(world, doors, shot, real_dt)[1]:
                still.append(s)
        self.flying = still

    def sprites(self) -> list[SpriteInstance]:
        out = []
        for s in self.flying:
            if s.flown < SHOW_AFTER:
                continue  # still in the gun's kick: close up, a staple's huge
            x, y, z = s.drawn_at()
            heading = math.atan2(s.shot.vy, s.shot.vx)
            out.append(in_flight(s.shot.kind, x, y, z, heading, s.age))
        return out
