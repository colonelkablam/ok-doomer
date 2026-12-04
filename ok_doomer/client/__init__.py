"""The game client. Imported before any of its modules, so this is where an
installed build (packaging/) points numba's cache at the game's own data
folder: inside the install it may be read-only (a Mac app bundle, Program
Files), and numba would otherwise compile the ray caster every launch, ~3 s.
A checkout keeps numba's default (__pycache__ beside the source)."""

import os

from ok_doomer.client.paths import data_dir, frozen

if frozen():
    os.environ.setdefault("NUMBA_CACHE_DIR", str(data_dir() / "cache" / "numba"))
