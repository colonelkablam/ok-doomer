"""The bake cache (client/bakecache.py): baked once, loaded after; a change
to any source file bakes again; a broken cache only bakes."""

from pathlib import Path

import numpy as np
import pytest

from ok_doomer.client import bakecache


@pytest.fixture
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(bakecache.ENV, str(tmp_path))
    return tmp_path


def _counted() -> tuple[list[int], object]:
    calls: list[int] = []

    def bake() -> bakecache.Arrays:
        calls.append(1)
        return {"a": np.arange(4, dtype=np.uint8), "b/c": np.array([True, False])}

    return calls, bake


def test_baked_once_then_loaded(cache: Path) -> None:
    calls, bake = _counted()
    first = bakecache.load_or_bake("thing", bake)  # type: ignore[arg-type]
    second = bakecache.load_or_bake("thing", bake)  # type: ignore[arg-type]
    assert len(calls) == 1
    assert set(first) == set(second) == {"a", "b/c"}
    assert np.array_equal(first["a"], second["a"]) and second["b/c"].dtype == np.bool_


def test_a_change_to_the_code_bakes_again_and_drops_the_old(
    cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls, bake = _counted()
    bakecache.load_or_bake("thing", bake)  # type: ignore[arg-type]
    monkeypatch.setattr(bakecache, "_KEY", ["0123456789abcdef"])  # as if a file changed
    bakecache.load_or_bake("thing", bake)  # type: ignore[arg-type]
    assert len(calls) == 2
    assert [p.name for p in cache.glob("thing-*.npz")] == ["thing-0123456789abcdef.npz"]


def test_the_key_covers_every_source_file() -> None:
    bakecache._KEY.clear()
    key = bakecache.source_key()
    assert len(key) == 16 and bakecache.source_key() == key
    files = list(bakecache.PACKAGE.rglob("*.py"))
    assert any(f.name == "people.py" for f in files) and any(f.name == "sim.py" for f in files)


def test_a_broken_cache_file_only_bakes(cache: Path) -> None:
    calls, bake = _counted()
    (cache / f"thing-{bakecache.source_key()}.npz").write_bytes(b"not an npz")
    assert set(bakecache.load_or_bake("thing", bake)) == {"a", "b/c"}  # type: ignore[arg-type]
    assert len(calls) == 1


def test_off_always_bakes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(bakecache.ENV, "off")
    calls, bake = _counted()
    bakecache.load_or_bake("thing", bake)  # type: ignore[arg-type]
    bakecache.load_or_bake("thing", bake)  # type: ignore[arg-type]
    assert len(calls) == 2


def test_sprites_and_held_frames_survive_the_round_trip() -> None:
    from ok_doomer.client.config import RenderConfig
    from ok_doomer.client.sprites import SPRITES, _from_arrays, _to_arrays
    from ok_doomer.client.viewmodel import bake_held, frames_from_arrays, frames_to_arrays

    back = _from_arrays(_to_arrays(SPRITES))
    assert set(back) == set(SPRITES)
    for name, sp in SPRITES.items():
        b = back[name]
        assert np.array_equal(b.index, sp.index) and np.array_equal(b.opaque, sp.opaque)
        assert (b.fullbright, b.on_ceiling, b.sink, b.reach) == (
            sp.fullbright, sp.on_ceiling, sp.sink, sp.reach,
        )  # fmt: skip
    held = bake_held(RenderConfig())
    again = frames_from_arrays(frames_to_arrays(held))
    assert [len(again[n]) for n in held] == [len(held[n]) for n in held]
    assert again["mop"][3].left == held["mop"][3].left
    assert again["nail_gun"][1].coins == held["nail_gun"][1].coins != ()
    assert len(again["mop"][3].bands) == 2
    assert np.array_equal(again["mop"][3].bands[1].index, held["mop"][3].bands[1].index)
    assert np.array_equal(again["staple_gun"][1].index, held["staple_gun"][1].index)
