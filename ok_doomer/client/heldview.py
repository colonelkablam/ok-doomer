"""Work on the weapon in your hands without starting a game.

    python -m ok_doomer.client.heldview [staple_gun|mop]

A window with the held weapon as the game draws it (client/viewmodel.py),
over the plain room it's baked in. Save viewmodel.py or boxes.py (or
people.py, palette.py) and it bakes again, in a fresh process (so nothing
stale is left from the last import; ~1-2 s), and shows the result; an
error is printed and the last good frames stay up.

Keys: Space, use it (the swing, the shot); Tab, the other weapon; Z, zoom
on the weapon (x6) or the whole view (x3); Esc, quit.
"""

import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

WATCHED = ("viewmodel.py", "boxes.py", "people.py", "palette.py")
WEAPONS = ("staple_gun", "mop")
HERE = Path(__file__).resolve().parent


def bake_to(path: Path) -> None:
    """In a fresh process: bake every weapon's frames and the empty room
    behind them, into an .npz at `path`."""
    from ok_doomer.client.headless import use_dummy_video

    use_dummy_video()
    from ok_doomer.client.config import RenderConfig
    from ok_doomer.client.viewmodel import _Baker, bake_held

    config = RenderConfig()
    arrays: dict[str, np.ndarray] = {"room": _Baker(config).empty}
    for name, frames in bake_held(config).items():
        for k, f in enumerate(frames):
            arrays[f"{name}/{k}/index"] = f.index
            arrays[f"{name}/{k}/opaque"] = f.opaque
            arrays[f"{name}/{k}/at"] = np.array([f.left, f.top])
    np.savez(path, **arrays)  # type: ignore[arg-type]


def _stamp() -> float:
    return max((HERE / name).stat().st_mtime for name in WATCHED)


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
    from ok_doomer.client.viewmodel import USE_FRAME_SECONDS, HeldFrame, draw_held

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
        data = np.load(out)
        room = data["room"]
        frames = {}
        for name in WEAPONS:
            k = 0
            while f"{name}/{k}/index" in data:
                left, top = (int(v) for v in data[f"{name}/{k}/at"])
                frames.setdefault(name, []).append(
                    HeldFrame(data[f"{name}/{k}/index"], data[f"{name}/{k}/opaque"], left, top)
                )
                k += 1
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
