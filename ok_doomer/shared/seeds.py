"""A run's seed, and the random numbers made from it (DESIGN.md, "Runs").

A run has one number, short enough to read out ("run 41327"), and all
that's random about its floors comes from it. Each use has a stream of its
own, named by what it's for: `stream(41327, "1", "rooms")`. So drawing one
more number for where the ammo goes doesn't move the walls, and floor 2 is
the same however floor 1 was played.

Standard library only. Python promises the same numbers for the same text
seed on every machine (`random.Random`, seeded by a hash of it).
"""

import random

SEEDS = 100_000  # a run's seed is under this: five digits


def new_seed() -> int:
    """A run's seed, picked by chance (not repeatable: that's the point)."""
    return random.SystemRandom().randrange(SEEDS)


def stream(seed: int, *purpose: str | int) -> random.Random:
    """Run `seed`'s random numbers for one purpose, the same every time."""
    return random.Random(":".join(str(part) for part in (seed, *purpose)))


def next_seed(seed: int) -> int:
    """The seed of the run after run `seed`, on the same server: so a server
    started with a seed plays the same runs in the same order."""
    return stream(seed, "next").randrange(SEEDS)


def world_seed(seed: int, storey: str) -> int:
    """For what happens at random while a floor's played (World.rng)."""
    return stream(seed, storey, "play").randrange(2**32)
