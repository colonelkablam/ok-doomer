"""Compile Doom as a small program with no window (pipe.c), and try it.

    python packaging/doom/build.py OUT_FOLDER

A trial (Dec 2026) of Doom on the boss's PC (docs/DESIGN.md, "The boss's
PC"): does it build and run on Windows, macOS and Linux? The source
(doomgeneric, GPL 2 or later, as cydoomgeneric packages it) and the
shareware's data are fetched, each checked against its SHA-256: neither is
in this repository, and nothing here publishes them. Needs a C compiler
(gcc or clang) and only Python's standard library.
"""

import hashlib
import io
import logging
import os
import struct
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("doom")

SOURCE = (
    "https://files.pythonhosted.org/packages/source/c/cydoomgeneric/cydoomgeneric-0.1.0.tar.gz",
    "b6d59939d06354f8afb61dcb760bf856423b308c7ae0c0f9781fbd174b2b0d72",
)
SHAREWARE = (  # a Debian package: doom1.wad (version 1.9), unmodified
    "http://archive.ubuntu.com/ubuntu/pool/multiverse/d/doom-wad-shareware/"
    "doom-wad-shareware_1.9.fixed-2_all.deb",
    "a46bf38d583bc820df9a6662f36f7e5db847cd83700393f8cc5cf374554cf7ca",
)
FRAME = 320 * 200 * 4
KEY_UP = 0xAD  # doomkeys.h
CHECK_SECONDS = 20.0  # a hang is stopped after this


def fetch(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as reply:
        data: bytes = reply.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha256:
        raise SystemExit(f"{url}: SHA-256 is {got}, not {sha256}")
    return data


def unpack_source(archive: bytes, to: Path) -> Path:
    """The C files, flat in one folder."""
    to.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            path = Path(member.name)
            if path.parent.name == "doomgeneric" and path.suffix in (".c", ".h"):
                file = tar.extractfile(member)
                assert file is not None
                (to / path.name).write_bytes(file.read())
    return to


def unpack_wad(deb: bytes) -> bytes:
    """doom1.wad out of the .deb: an `ar` archive (60-byte headers) with the
    files in a tar inside."""
    at = 8  # past "!<arch>\n"
    while at < len(deb):
        name = deb[at : at + 16].decode().strip()
        size = int(deb[at + 48 : at + 58])
        if name.startswith("data.tar"):
            with tarfile.open(fileobj=io.BytesIO(deb[at + 60 : at + 60 + size])) as tar:
                for member in tar:
                    if member.name.endswith("/doom1.wad"):
                        file = tar.extractfile(member)
                        assert file is not None
                        return file.read()
        at += 60 + size + size % 2
    raise SystemExit("no doom1.wad in the package")


def compile_doom(source: Path, program: Path) -> None:
    here = Path(__file__).parent
    flags = ["-O2", "-w", "-std=gnu99", "-fcommon"]
    flags += ["-Wno-implicit-function-declaration", "-Wno-int-conversion"]
    link = ["-lm"]
    if sys.platform == "win32":
        compiler = "gcc"  # MinGW; -static: no DLLs of its own to ship
        link += ["-static", "-luser32"]
        # doomtype.h's `#define strncasecmp _strnicmp` turns MinGW's inline
        # strncasecmp (which calls _strnicmp) into one that calls itself for
        # ever, at -O2: leave the inlines out.
        flags += ["-D__CRT__NO_INLINE"]
    else:
        compiler = "cc"
        flags += ["-DNORMALUNIX", "-D_DEFAULT_SOURCE"]
        flags += ["-DLINUX"] if sys.platform == "linux" else []
    files = [str(here / "pipe.c"), *(str(p) for p in sorted(source.glob("*.c")))]
    command = [compiler, *flags, f"-I{source}", *files, "-o", str(program), "-s", *link]
    subprocess.run(command, check=True)


def check(program: Path, wad: Path, folder: Path) -> None:
    """Play E1M1 for ten seconds of its time, walking forward: frames come,
    the view moves, and it stops when its stdin closes."""
    command = [str(program), "-iwad", str(wad), "-warp", "1", "1", "-skill", "2", "-nogui"]
    with (folder / "doom.log").open("wb") as messages:
        doom = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=messages, cwd=folder
        )
    assert doom.stdin is not None and doom.stdout is not None
    watchdog = threading.Timer(CHECK_SECONDS, doom.kill)
    watchdog.start()
    try:
        frames = []
        began = time.perf_counter()
        for tick in range(350):
            frame = doom.stdout.read(FRAME)
            if len(frame) != FRAME:
                said = (folder / "doom.log").read_text(errors="replace")[-2000:]
                code = doom.wait(CHECK_SECONDS)
                hung = time.perf_counter() - began >= CHECK_SECONDS
                why = "it hung" if hung else f"it ended with {code}"
                raise SystemExit(f"frame {tick}: {len(frame)} bytes; {why}. It said:\n{said}")
            frames.append(frame)
            keys = bytes([1, 1, KEY_UP]) if tick == 100 else bytes([0])
            doom.stdin.write(keys)
            doom.stdin.flush()
        each = (time.perf_counter() - began) / len(frames) * 1000
        # Standing (less the face and the gun, two rows), then walking.
        view = slice(0, 320 * 100 * 4)
        moved = sum(a != b for a, b in zip(frames[99][view], frames[200][view], strict=True))
        if moved < 20000:
            raise SystemExit(f"the view hardly changed, walking: {moved} bytes")
        doom.stdin.close()
        doom.stdout.read()
        code = doom.wait(10)
    finally:
        watchdog.cancel()
        doom.kill()
    if code != 0:
        raise SystemExit(f"it ended with {code} when its stdin closed")
    write_bmp(folder / "e1m1.bmp", frames[200])
    log.info("350 frames, %.2f ms each; the view moves; it stops when asked", each)


def write_bmp(path: Path, frame: bytes) -> None:
    """A frame as a picture to look at (32-bit BMP, top row first)."""
    header = struct.pack("<2sIII", b"BM", 54 + FRAME, 0, 54)
    header += struct.pack("<IiiHHIIiiII", 40, 320, -200, 1, 32, 0, FRAME, 0, 0, 0, 0)
    path.write_bytes(header + frame)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    out = Path(sys.argv[1]).resolve()
    source = unpack_source(fetch(*SOURCE), out / "source")
    wad = out / "doom1.wad"
    wad.write_bytes(unpack_wad(fetch(*SHAREWARE)))
    program = out / ("doom.exe" if sys.platform == "win32" else "doom")
    compile_doom(source, program)
    log.info("built %s: %d KB", program.name, os.path.getsize(program) // 1024)
    check(program, wad, out)


if __name__ == "__main__":
    main()
