"""Work on the weapon in your hands without starting a game.

    python -m ok_doomer.client.heldview [staple_gun|nail_gun|disk_drive|mop|keyboard|fists]

A window with the held weapon as the game draws it (client/viewmodel.py),
over the plain room it's baked in. Save viewmodel.py or a file of boxes/ (or
people.py, palette.py) and it bakes again, in a fresh process (so nothing
stale is left from the last import; ~1-2 s), and shows the result; an
error is printed and the last good frames stay up.

Keys: Space, use it (the swing, the shot); Tab, the next weapon; Z, zoom
on the weapon (x6) or the whole view (x3); Esc, quit.
"""

import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

WATCHED = ("viewmodel.py", "boxes", "people.py", "palette.py")  # "boxes": its every file
WEAPONS = ("staple_gun", "nail_gun", "disk_drive", "mop", "keyboard", "fists")
HERE = Path(__file__).resolve().parent


def bake_to(path: Path) -> None:
    """In a fresh process: bake every weapon's frames and the empty room
    behind them, into an .npz at `path`."""
    from ok_doomer.client.headless import use_dummy_video

    use_dummy_video()
    from ok_doomer.client.config import RenderConfig
    from ok_doomer.client.viewmodel import _Baker, bake_held, frames_to_arrays

    config = RenderConfig()
    arrays = frames_to_arrays(bake_held(config))  # baked afresh: no cache here
    np.savez(path, room=_Baker(config).empty, **arrays)  # type: ignore[arg-type]


def _stamp() -> float:
    """When a watched file last changed (a folder: any of its files)."""
    files = []
    for name in WATCHED:
        path = HERE / name
        files += sorted(path.rglob("*.py")) if path.is_dir() else [path]
    return max(f.stat().st_mtime for f in files)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m ok_doomer.client.heldview")
    parser.add_argument("weapon", nargs="?", default="staple_gun", choices=WEAPONS)
    parser.add_argument("--bake", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.bake:
        bake_to(args.bake)
        return

    import pygame

    from ok_doomer.client.palette import PALETTE
    from ok_doomer.client.viewmodel import (
        USE_FRAME_SECONDS,
        HeldFrame,
        draw_held,
        frames_from_arrays,
    )

    pygame.init()
    screen = pygame.display.set_mode((960, 600))
    out = Path(tempfile.gettempdir()) / "ok_doomer_heldview.npz"
    weapon, zoom, used_at = args.weapon, False, -1e9
    frames: dict[str, list[HeldFrame]] = {}
    room = np.zeros((320, 200), np.uint8)
    baked_stamp = -1.0
    clock = pygame.time.Clock()

    def bake() -> None:
        nonlocal room, frames
        pygame.display.set_caption("held view: baking...")
        started = time.monotonic()
        run = [sys.executable, "-m", "ok_doomer.client.heldview", "--bake", str(out)]
        result = subprocess.run(run, capture_output=True, text=True)
        if result.returncode != 0:
            print(result.stderr, file=sys.stderr)
            pygame.display.set_caption("held view: ERROR (see the terminal); the last good frames")
            return
        with np.load(out) as data:
            arrays = {k: data[k] for k in data.files}
        room = arrays.pop("room")
        frames = {name: list(fs) for name, fs in frames_from_arrays(arrays).items()}
        took = time.monotonic() - started
        pygame.display.set_caption(f"held view: {weapon} (baked in {took:.1f} s)")

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            ):
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                used_at = time.monotonic()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
                weapon = WEAPONS[(WEAPONS.index(weapon) + 1) % len(WEAPONS)]
                pygame.display.set_caption(f"held view: {weapon}")
            if event.type == pygame.KEYDOWN and event.key == pygame.K_z:
                zoom = not zoom
        if (stamp := _stamp()) != baked_stamp:
            baked_stamp = stamp
            bake()
        pixels = room.copy()
        shown = frames.get(weapon)
        if shown:
            k = int((time.monotonic() - used_at) / USE_FRAME_SECONDS.get(weapon, 0.1))
            draw_held(pixels, shown[1 + k] if 0 <= k < len(shown) - 1 else shown[0])
        view = pixels[160:, 100:] if zoom else pixels  # the bottom right: where it's held
        image = pygame.surfarray.make_surface(PALETTE[view])
        screen.blit(pygame.transform.scale(image, screen.get_size()), (0, 0))
        pygame.display.flip()
        clock.tick(30)


if __name__ == "__main__":
    main()
