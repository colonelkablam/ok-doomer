"""Golden frames: the fixed views of client/bench.py, drawn and checked
against the frames kept in tests/golden/frames.npz, every pixel.

It's the guard for making the renderer faster (docs/DESIGN.md, "Rendering
speed"): a change meant to change nothing has to leave every frame as it
was. A change that's meant to change the picture (a texture, a model, the
light) fails here too; look at what it changed, then keep the new frames:

    OK_DOOMER_UPDATE_GOLDEN=1 .venv/bin/pytest tests/test_golden_frames.py

On a failure the expected frame, the one drawn and the pixels that differ
(magenta) are saved as PNGs in out/golden/, to look at.
"""

import os
from pathlib import Path

import numpy as np
import pygame
import pytest

from ok_doomer.client.bench import VIEWS, Scene, renderer
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.display import make_frame_surface
from ok_doomer.client.headless import save_png
from ok_doomer.client.palette import COLORMAP, U8Array

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden" / "frames.npz"
OUT = ROOT / "out" / "golden"
UPDATE = os.environ.get("OK_DOOMER_UPDATE_GOLDEN") == "1"


@pytest.fixture(scope="module")
def drawn() -> dict[str, U8Array]:
    r = renderer()
    return {v.name: Scene(v).render(r) for v in VIEWS}


@pytest.fixture(scope="module")
def kept() -> dict[str, U8Array]:
    if not GOLDEN.exists():
        return {}
    with np.load(GOLDEN) as data:
        return {name: data[name] for name in data.files}


def _png(frame: U8Array, path: Path) -> None:
    surface = make_frame_surface(RenderConfig().view())
    pygame.surfarray.blit_array(surface, frame)
    save_png(surface, path, scale=3)


def _explain(name: str, expected: U8Array, got: U8Array) -> str:
    differ = expected != got
    marked = COLORMAP[12][got].copy()  # the frame drawn, darkened
    marked[differ] = _magenta()
    for label, frame in (("expected", expected), ("got", got), ("differ", marked)):
        _png(frame, OUT / f"{name}-{label}.png")
    return (
        f"{name}: {int(differ.sum())} pixels differ (of {differ.size}); "
        f"see {OUT.relative_to(ROOT)}/{name}-*.png. If the picture was meant to "
        "change: OK_DOOMER_UPDATE_GOLDEN=1 .venv/bin/pytest tests/test_golden_frames.py"
    )


def _magenta() -> int:
    from ok_doomer.client.palette import PALETTE

    target = np.array([255, 0, 255])
    return int(np.argmin(((PALETTE.astype(int) - target) ** 2).sum(axis=1)))


@pytest.mark.skipif(not UPDATE, reason="only when asked: OK_DOOMER_UPDATE_GOLDEN=1")
def test_keep_the_frames_drawn_now(drawn: dict[str, U8Array]) -> None:
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(GOLDEN, **drawn)  # type: ignore[arg-type]


@pytest.mark.skipif(UPDATE, reason="keeping new frames instead")
@pytest.mark.parametrize("name", [v.name for v in VIEWS])
def test_each_view_draws_as_it_did(
    name: str, drawn: dict[str, U8Array], kept: dict[str, U8Array]
) -> None:
    assert name in kept, (
        f"no golden frame for {name!r}: OK_DOOMER_UPDATE_GOLDEN=1 .venv/bin/pytest "
        "tests/test_golden_frames.py"
    )
    expected, got = kept[name], drawn[name]
    assert expected.shape == got.shape, f"{name}: {expected.shape} kept, {got.shape} drawn"
    if not np.array_equal(expected, got):
        pytest.fail(_explain(name, expected, got))


@pytest.mark.skipif(UPDATE, reason="keeping new frames instead")
def test_the_kept_frames_are_the_views_and_no_others(kept: dict[str, U8Array]) -> None:
    assert sorted(kept) == sorted(v.name for v in VIEWS)


def test_the_views_are_named_once_and_not_blank(drawn: dict[str, U8Array]) -> None:
    names = [v.name for v in VIEWS]
    assert len(set(names)) == len(names)
    for name, frame in drawn.items():
        assert frame.shape == (RenderConfig().width, RenderConfig().view().height)
        # a real scene has many colours; floor and ceiling alone, a handful (a dark lobby: 40)
        assert len(np.unique(frame)) > 30, f"{name} looks blank"


def test_the_people_are_in_the_corridor_view() -> None:
    """The views exercise sprites too: the corridor's two players drawn
    (one holding the staple gun, composed at the hand)."""
    r = renderer()
    corridor = next(v for v in VIEWS if v.name == "corridor")
    scene = Scene(corridor)
    with_people = scene.render(r)
    scene.sprites = scene.sprites[: len(scene.sprites) - len(corridor.people)]
    without = scene.render(r)
    assert (with_people != without).sum() > 300  # both, the gun too: ~380 pixels
