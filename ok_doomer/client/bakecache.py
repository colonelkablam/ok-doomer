"""Baked pictures kept between runs: bake once, load in milliseconds after.

The voxel sprites (the player's poses: ~1.6 s) and the weapons in your hands
(~0.4 s) come out the same every run unless the code that makes them
changes. So they're saved, as numpy arrays, in cache/ in the game's data
folder (client/paths.py), under a key: a hash of every source file of the
game (`source_key`); an installed build has no source files, so there the
key is the game's version. Hashing only
the files thought to matter is how a cache goes stale (one missed, and a
model's picture no longer matches its code); hashing all of them means any
change to the code bakes once more (a couple of seconds) and a stale
picture can't happen. Old entries are removed as new ones are written.

OK_DOOMER_BAKE_CACHE: a folder to use instead; "off" to bake every time
(the tests run with it off).
"""

import hashlib
import logging
import os
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import numpy.typing as npt

from ok_doomer.client.paths import data_dir, frozen
from ok_doomer.version import VERSION

log = logging.getLogger(__name__)

PACKAGE = Path(__file__).resolve().parents[1]  # ok_doomer/
ENV = "OK_DOOMER_BAKE_CACHE"
Arrays = dict[str, npt.NDArray[np.generic]]
_KEY: list[str] = []  # the source key, worked out once a run


def cache_dir() -> Path | None:
    """Where baked pictures are kept; None: not kept."""
    setting = os.environ.get(ENV, "")
    if setting.lower() == "off":
        return None
    return Path(setting) if setting else data_dir() / "cache"


def source_key() -> str:
    """A hash of every source file of the game (its path and its bytes),
    and numpy's version (the arrays' format): 16 hex digits. An installed
    build (no source files: compiled into the program) hashes its version
    instead, so an update bakes once more, as a change to the source does."""
    if not _KEY:
        digest = hashlib.sha256(np.__version__.encode())
        sources = [] if frozen() else sorted(PACKAGE.rglob("*.py"))
        if not sources:
            digest.update(f"version {VERSION}".encode())
        for path in sources:
            digest.update(str(path.relative_to(PACKAGE)).encode())
            digest.update(path.read_bytes())
        _KEY.append(digest.hexdigest()[:16])
    return _KEY[0]


def kept(name: str) -> bool:
    """Is `name` in the cache already, baked by this code? (False without
    a cache.) The loading screen asks, to say when a start will be slow."""
    folder = cache_dir()
    return folder is not None and (folder / f"{name}-{source_key()}.npz").is_file()


def load_or_bake(name: str, bake: Callable[[], Arrays]) -> Arrays:
    """The arrays `bake` makes, from the cache if this code baked them
    before; else baked now and saved (a cache that can't be read or
    written is only slower: it's baked)."""
    folder = cache_dir()
    if folder is None:
        return bake()
    path = folder / f"{name}-{source_key()}.npz"
    try:
        with np.load(path) as data:
            arrays: Arrays = {k: data[k] for k in data.files}
        log.debug("%s: from the cache", name)
        return arrays
    except (OSError, ValueError, EOFError, KeyError):
        pass  # not there yet, or unreadable: bake
    started = time.monotonic()
    arrays = bake()
    log.info("%s: baked in %.1f s, kept for next time", name, time.monotonic() - started)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(f"{name}-*.npz"):  # earlier code's: never used again
            old.unlink(missing_ok=True)
        part = path.with_suffix(".part")
        with part.open("wb") as f:  # written whole, then renamed: never half a file
            np.savez(f, **arrays)  # type: ignore[arg-type]
        part.replace(path)
    except OSError as e:
        log.warning("couldn't keep %s in the cache (%s): it'll bake again next time", name, e)
    return arrays
