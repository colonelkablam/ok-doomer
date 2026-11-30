"""Your own staples, drawn from the gun: stand-ins launched on the click.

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

from ok_doomer.client.boxes import STAPLE_ON_EDGE, STAPLE_SHOT
from ok_doomer.client.render import Camera, SpriteInstance
from ok_doomer.shared.projectiles import LIFE_SECONDS, SUBSTEP, launch, player_hit, solid
from ok_doomer.shared.shots import Projectile
from ok_doomer.shared.world import World

CONVERGE = 1.5  # cells flown by which a stand-in is on the real line
TUMBLE_SPIN = 14.0  # radians a second a staple turns about the vertical as it flies
TUMBLE_ROLL = 0.06  # seconds flat, then on its edge, then flat...


def staple_in_flight(x: float, y: float, z: float, heading: float, age: float) -> SpriteInstance:
    """A staple in flight (a stand-in, or another player's), tumbling by the
    clock (cosmetic): turning about the vertical, and flat and on its edge
    in turn (box models only turn about the vertical; a quarter roll about
    its flight is an axis swap: boxes.STAPLE_ON_EDGE)."""
    name = STAPLE_ON_EDGE if int(age / TUMBLE_ROLL) % 2 else STAPLE_SHOT
    return SpriteInstance(name, x, y, z, heading + TUMBLE_SPIN * age)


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
        kind: str,
        speed: float,
    ) -> None:
        """A stand-in from the eye (`camera`) as the server fires one, drawn
        from the `muzzle` (forward, right, up from the eye, in cells and
        walls: where the drawn gun's nose is)."""
        radius = world.config.movement.radius
        x, y, z, vx, vy, vz = launch(
            camera.x, camera.y, camera.z, camera.angle, camera.pitch, speed, radius
        )
        forward, right, up = muzzle
        cos_a, sin_a = math.cos(camera.angle), math.sin(camera.angle)
        # Right of the facing (cos, sin) is (-sin, cos): y points down.
        mx = camera.x + forward * cos_a - right * sin_a
        my = camera.y + forward * sin_a + right * cos_a
        mz = camera.z + up
        shot = Projectile(0, kind, me, x, y, z, vx, vy, vz, 0)
        self.flying.append(StandIn(shot, (mx - x, my - y, mz - z)))

    def fly(self, world: World, real_dt: float) -> None:
        """On by `real_dt`, in sub-steps, stopped as the server's would be."""
        still = []
        for s in self.flying:
            s.age += real_dt
            shot = s.shot
            speed = math.sqrt(shot.vx**2 + shot.vy**2 + shot.vz**2)
            steps = max(1, math.ceil(speed * real_dt / SUBSTEP))
            stopped = s.age >= LIFE_SECONDS
            for _ in range(steps):
                if stopped:
                    break
                shot.x += shot.vx * real_dt / steps
                shot.y += shot.vy * real_dt / steps
                shot.z += shot.vz * real_dt / steps
                s.flown += speed * real_dt / steps
                stopped = player_hit(world, shot) is not None or solid(world, shot)
            if not stopped:
                still.append(s)
        self.flying = still

    def sprites(self) -> list[SpriteInstance]:
        out = []
        for s in self.flying:
            x, y, z = s.drawn_at()
            out.append(staple_in_flight(x, y, z, math.atan2(s.shot.vy, s.shot.vx), s.age))
        return out
