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
- Active branch: `claude/enemies` (milestone 4: enemies, on campaign
  floors; branch it from `main` if it isn't there yet). Enemies come
  before classes (decided 5 Dec 2026: the classes are a tank, a damage
  dealer and a healer, made for co-op against enemies). Then
  `claude/netcode` (decided 11 Dec 2026: delta snapshots and sending
  less, DESIGN.md Networking, "Sending less"; before classes, as it
  changes the protocol), `claude/classes` (3c), `claude/audio` (3d), then `claude/lighting` (parked
  8 Dec 2026: plant-room darkness, emergency lights, maybe coloured light;
  DESIGN.md, Visual fixes). Merged: milestone 3b
  (combat), packaging (installable builds, releases: DESIGN.md,
  Packaging; releasing is parked) and optimisation (DESIGN.md,
  "Rendering speed": the benchmark, golden frames, what was done and
  what wasn't). Work and push there, whatever branch name the session
  was started with. Update this line when a new milestone branch starts.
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

All four checks must pass before committing. CI runs them on Linux and Windows,
so also type-check as Windows sees the code (code for one platform only must
sit under `if sys.platform ...`, or mypy fails CI's Windows job):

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
