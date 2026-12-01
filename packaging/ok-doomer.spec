# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for the installable game: one folder (or a Mac app) with
# the game, the maps and Python inside it. From the checkout's root:
#     pip install -r requirements-build.txt
#     pyinstaller packaging/ok-doomer.spec
# gives dist/ok-doomer/ (dist/OK Doomer.app on a Mac). See docs/DESIGN.md,
# "Packaging".
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent  # the checkout: this file is in packaging/
sys.path.insert(0, str(ROOT))
from ok_doomer.version import VERSION  # noqa: E402

NAME = "ok-doomer"
ICON = str(ROOT / "ok-doomer.ico")

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    # The maps go beside the code, where ok_doomer/shared/building.py looks
    # for them (two folders up from itself: _internal/maps).
    datas=[(str(ROOT / "maps"), "maps")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    # Nothing in the game needs these; leaving them out keeps the build smaller.
    excludes=["tkinter", "unittest", "pydoc", "scipy", "matplotlib", "PIL"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # a game: no terminal window (logs go to the data folder)
    icon=ICON,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="OK Doomer.app",
        icon=ICON,
        bundle_identifier="uk.co.boomerindustries.okdoomer",
        version=VERSION,
        info_plist={"NSHighResolutionCapable": True},
    )
