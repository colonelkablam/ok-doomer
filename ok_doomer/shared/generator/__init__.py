"""Generated floors (docs/LEVELS.md, "How a floor's laid out"): from a
run's seed and a floor's label to an ordinary map's text. In stages, each a
module, each with random numbers of its own (shared/seeds.py):

- `plan`: the corridors, the rooms along them, what each is for, the doors;
- `build`: that as a map's grids, its doors and lifts;
- `floor`: all of it, trying again till one comes out right.

Standard library only: the server runs it.
"""
