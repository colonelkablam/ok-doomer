"""The loading screen (client/loading.py): the window before anything slow,
each slow thing a step with a line saying what."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pygame
import pytest

from ok_doomer.client import loading
from ok_doomer.client.config import ClientConfig
from ok_doomer.client.display import Display
from ok_doomer.client.loading import BACKGROUND, BRIGHT, FIRST_RUN, STEPS, TITLE, draw_screen

ROOT = Path(__file__).resolve().parent.parent
HEAVY = ("numba", "ok_doomer.client.render", "ok_doomer.client.boxes", "ok_doomer.client.sprites")


@pytest.mark.parametrize("module", ["ok_doomer.client.__main__", "ok_doomer.client.loading"])
def test_nothing_slow_is_imported_before_the_window(module: str) -> None:
    """The point of it: the way in and the loading screen bring in none of
    what bakes or compiles, so the window's up first."""
    code = (
        f"import sys, {module}\n"
        f"print([m for m in {HEAVY!r} if m in sys.modules or m.split('.')[0] == 'numba' "
        "and 'numba' in sys.modules])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip().splitlines()[-1] == "[]", out.stdout


def test_the_screen_says_what_and_how_far() -> None:
    empty = np.zeros((320, 200), dtype=np.uint8)
    half = np.zeros((320, 200), dtype=np.uint8)
    draw_screen(empty, STEPS[0][0], 0.0, first_run=False)
    draw_screen(half, STEPS[0][0], 0.5, first_run=False)
    assert (empty == BRIGHT).any() and (empty == BACKGROUND).any()  # words on navy
    bar = slice(106, 111)  # the bar's rows: under the label
    assert (half[:, bar] == BRIGHT).sum() > (empty[:, bar] == BRIGHT).sum()  # it fills
    assert not (half[:, :100] != empty[:, :100]).any()  # and only the bar changed
    slow = np.zeros((320, 200), dtype=np.uint8)
    draw_screen(slow, STEPS[0][0], 0.0, first_run=True)
    assert (slow != empty)[:, 120:].any()  # a slow start says why, lower down


def test_everything_it_writes_is_in_the_font() -> None:
    from ok_doomer.client.pixelart import FONT_5X7

    words = [TITLE, FIRST_RUN, *(label for label, _ in STEPS)]
    missing = {c for w in words for c in w} - set(FONT_5X7)
    assert not missing, missing


@pytest.fixture
def display() -> Display:
    pygame.init()
    return Display(ClientConfig().render)


def test_steps_run_in_order_each_after_its_line_is_shown(display: Display) -> None:
    done: list[str] = []
    flips: list[int] = []
    real_flip = pygame.display.flip

    def flip() -> None:
        flips.append(len(done))
        real_flip()

    pygame.display.flip = flip
    try:
        steps = [(name, lambda config, name=name: done.append(name)) for name in ("A", "B", "C")]
        assert loading.load(display, ClientConfig(), steps)
    finally:
        pygame.display.flip = real_flip
        display.close()
    assert done == ["A", "B", "C"]
    assert flips == [0, 1, 2]  # each step's line was on screen before it ran


def test_closing_the_window_stops_the_loading(display: Display) -> None:
    done: list[str] = []

    def first(config: ClientConfig) -> None:
        done.append("first")
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    try:
        steps = [("A", first), ("B", lambda config: done.append("second"))]
        assert not loading.load(display, ClientConfig(), steps)
    finally:
        display.close()
    assert done == ["first"]


def test_a_slow_step_is_not_a_hang(display: Display) -> None:
    """The watchdog's deadline is off while a step runs, and back on the
    next frame shown."""
    rests: list[str] = []
    display.watchdog.rest = lambda: rests.append("rest")  # type: ignore[method-assign]
    try:
        loading.load(display, ClientConfig(), [("A", lambda config: rests.append("step"))])
    finally:
        display.close()
    assert rests == ["rest", "step"]


def test_the_real_steps_load_the_game_and_compile_the_renderer(display: Display) -> None:
    """Every step for real (the bakes: a few seconds): afterwards each
    compiled part of the renderer has been compiled, so no frame in the
    game is the first to pay for it."""
    try:
        assert loading.load(display, ClientConfig())
    finally:
        display.close()
    from ok_doomer.client import fastcast as fc

    compiled = (fc._cast_columns, fc.textured_background, fc.surface_texels)
    signatures = [getattr(f, "signatures", None) for f in compiled]
    if None not in signatures:  # None: not compiled at all (NUMBA_DISABLE_JIT)
        assert all(signatures)


def test_a_first_run_is_one_with_nothing_kept(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from ok_doomer.client import bakecache

    monkeypatch.setenv(bakecache.ENV, str(tmp_path))
    assert loading.first_run()
    bakecache.load_or_bake("sprites", lambda: {"a": np.zeros(1)})
    assert not loading.first_run()
    monkeypatch.setenv(bakecache.ENV, "off")
    assert loading.first_run()  # nothing's kept without a cache


def test_check_loads_everything_then_stops_before_the_start_screen(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """`--check` (how a build is tested: packaging/): the loading, then out."""
    from ok_doomer.client.__main__ import main

    closed: list[str] = []

    class Loaded:
        def close(self) -> None:
            closed.append("closed")

    def no_start_screen(*args: object) -> None:
        raise AssertionError("--check went on to the start screen")

    monkeypatch.setattr(loading, "boot", lambda config: Loaded())
    monkeypatch.setattr("ok_doomer.client.menu.start", no_start_screen)
    assert main(["--check"]) == 0 and closed == ["closed"]
