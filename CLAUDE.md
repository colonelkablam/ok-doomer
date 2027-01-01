# CLAUDE.md

OK Doomer: Doom-style LAN shooter in Python, set in a 1980s office. Engine design and
milestones: `docs/DESIGN.md`. Game content (characters, enemies, furniture): `docs/GAME.md`.
Level design rules and engine limits (for maps and the future generator): `docs/LEVELS.md`.
Read all three before starting work, and update them when a decision changes (including
the [built]/[planned] markers in GAME.md).

## Git

- One branch per milestone, named `claude/<topic>` (e.g. `claude/networking`),
  branched from `main`. Never push to `main`: it changes only by merging a pull
  request, so it always holds the last finished milestone.
- Active branch: `claude/generator` (0.9.0, started 31 Dec 2026): generated
  floors (DESIGN.md, Milestones, 7): floors 1-10 generated, 1-2 while in
  development, each ending at a boss from the template; floor 11 a made
  boss floor (milestone 8). The plan was agreed 31 Dec 2026 (LEVELS.md, "How
  a floor's laid out"; DESIGN.md, Runs). Its order: 1 the checker, a run's
  checks and seed (built); 2 corridors, rooms and doors, and a tool that
  draws floors, `python -m ok_doomer.client.floorplan --seed 1 --count 12`
  (built); 3 furniture and lights (built); 4 enemies, boss, supplies (built;
  play one: `python -m ok_doomer.client --storey 1 --seed 5`); 5 into the
  runs (built); 6 floor 2 (built); 7 scripted fights, benchmarks, the user's play. An internet
  server is wanted soon, its place not yet set (today: LAN, at home or
  over Tailscale). Parked: a mini-level to play on the boss's PC, till after
  the generator (DESIGN.md, Open work), `claude/lighting` (8 Dec
  2026: plant-room darkness, emergency lights, maybe coloured light;
  DESIGN.md, Visual fixes), internet play (likely UDP: DESIGN.md
  Networking, "Internet play"), a second audio pass (DESIGN.md, Sound,
  "Not yet"; with it spoken lines, a first speech-synth try in
  `docs/prototypes/speech.py`). Merged: milestone 3b (combat), packaging (installable
  builds, releases: DESIGN.md, Packaging; releasing is parked),
  optimisation (DESIGN.md, "Rendering speed": the benchmark, golden
  frames, what was done and what wasn't), milestone 4 (enemies, 11 Dec
  2026: the Office Drone; tuning it by play is still open, GAME.md NPC
  design), `claude/feel` (0.1.1, 13 Dec 2026: the view bob, the mop held
  low, fists; what's left to judge in play: DESIGN.md, Open work),
  milestone 3d (`claude/audio`, 0.2.0, 18 Dec 2026: sounds made in code;
  DESIGN.md, Sound), `claude/netcode` (0.3.0, 20 Dec 2026: deltas,
  zlib, rounding in the simulation, a server password and flood limits;
  DESIGN.md Networking, "Sending less" and "Password and flood limits"),
  `claude/ranged` (0.4.0, 21 Dec 2026: enemy projectiles, the
  Middle Manager, the ground floor as a build-up with a chain of passes;
  DESIGN.md, Milestones, 4b), `claude/classes` (0.5.0, 22 Dec 2026:
  the Caretaker and the IT Guy, chosen in the store cupboard; class
  stats, specials and their charge, tips; GAME.md, "Building the two classes", "Specials"),
  `claude/floor-boss` (4c, 0.6.0, 24 Dec 2026: the boss template, the
  Sales Manager in his own room on floor 1, right-click's block and
  shove, `--loadout`),
  `claude/heavy-weapons` (4d, 0.7.0, 25 Dec 2026: the nail gun and the
  disk drive, whose floppies freeze enemies; the classes balanced by
  scripted fights; the rule for a boss's floor's ammo and charge,
  LEVELS.md, "Supplies"),
  and `claude/run-rules` (0.8.0, 31 Dec 2026: shared lives, solo as the
  Newb, weapon levels and upgrade tokens, the team fixed at the ground
  floor, enemies by team size, quick swap; DESIGN.md, "Runs").
  Work and push on the active branch, whatever branch name the session
  was started with. Update this line when a new milestone branch starts.
- Versions (decided 11 Dec 2026; DESIGN.md, Packaging, "Versions"):
  `0.MINOR.PATCH` until 1.0, in `ok_doomer/version.py` and
  `pyproject.toml` (a test keeps them equal). A milestone branch's first
  commit sets the next minor with `.dev0` (`0.3.0.dev0`); its pull
  request's last commit drops the `.dev0`. A fix or tweak merged between
  milestones bumps the patch (`0.2.1`) in its own pull request. So every
  version on `main` is a plain number. Releasing (tagging) is separate,
  and parked. The protocol version is its own integer, bumped only when
  the wire format changes. 1.0.0: the full game loop.
- Frame time: `python -m ok_doomer.client.bench` before and after
  anything that touches the renderer; `tests/test_golden_frames.py`
  must pass unchanged unless the picture is meant to change (then look
  at `out/golden/` and keep the new frames). Gameplay speed before
  launch speed, always.

## Layout

- `ok_doomer/shared/`: world model (maps, player state, collision). Standard library
  only, no pygame or numpy. The server imports it unchanged.
- `ok_doomer/client/`: pygame-ce rendering and input. numpy allowed.
- `ok_doomer/server/`: asyncio server. Standard library + `ok_doomer.shared` only.
  The client may import `server/game.py` (single-player runs it in-process);
  the server never imports the client (`tests/test_architecture.py`).
- `ok_doomer/bot/`: headless bot clients. Standard library + `ok_doomer.shared` only.
- `ok_doomer/editor/`: level editor (pygame-ce). Empty until milestone 5.
- `maps/`: `*.map` files (format in `docs/DESIGN.md`).
- `tests/`: pytest.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy && .venv/bin/pytest -q
```

All four checks must pass before committing. CI runs them on Linux and Windows
(Python 3.13), and on Linux with Python 3.15 too, so also type-check as
Windows sees the code (code for one platform only must sit under
`if sys.platform ...`, or mypy fails CI's Windows job):

```bash
.venv/bin/mypy --platform win32
```

After pushing, check CI's result (GitHub Actions) before building on it.

## Conventions

- Follow the "Code design rules" section of `docs/DESIGN.md`: one-way
  dependencies, dataclass state + functions, deterministic simulation that
  emits events, registries for thing types/weapons/modes, `Protocol`
  interfaces, one protocol module, config as data, `logging` not `print`.
- Don't add frameworks or abstraction layers the design rules don't call for.

- The cloud VM is headless: tests set `SDL_VIDEODRIVER=dummy` (see
  `tests/conftest.py`). To check rendering visually, render a frame and save it
  with `ok_doomer.client.headless.save_png`, then look at the PNG.
- Angles: radians in code, degrees in map files. `y` increases downward.
- Pin dependency versions in `requirements*.txt`.
- British English in docs and user-facing text.
