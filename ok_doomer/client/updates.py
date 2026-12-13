"""Is a newer version out? An installed build can't update itself as a
checkout does (play.sh, play.bat: git), so once as it starts it asks GitHub
what the latest release is, and the start screen says if that's newer.

Only that: nothing's downloaded or installed by the game, and what's shown
is built from the numbers of the version (never GitHub's text). Asked on a
thread, with a short timeout; no network, no answer, anything odd: no
notice, no complaint (a LAN game is often offline). `[updates] check =
false` in the client's settings turns it off; a checkout never asks.

Getting it is the player's: the ABOUT page's button opens the release's
page in their browser (`open_page`, a fixed address, never one from
GitHub's answer), where they download it as they did the first time.
Their settings live apart from the game's folder (client/paths.py), so
they carry over.
"""

import json
import logging
import os
import re
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from collections.abc import Callable

from ok_doomer.client.paths import frozen
from ok_doomer.version import VERSION

log = logging.getLogger(__name__)

REPOSITORY = "colonelkablam/ok-doomer"
LATEST_RELEASE = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
DOWNLOAD_PAGE = f"https://github.com/{REPOSITORY}/releases/latest"  # for people
TIMEOUT_SECONDS = 3.0
MAX_ANSWER = 256 * 1024  # bytes of GitHub's answer read, at most
_TAG = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(\.dev\d{1,4})?")

Numbers = tuple[int, int, int]


def parse_version(text: str) -> Numbers | None:
    """ "v0.2.0" or "0.2.0" as (0, 2, 0), and a version in work too
    ("0.2.0.dev0", from a milestone's branch: version.py); anything else:
    None."""
    match = _TAG.fullmatch(text.strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def in_work(text: str) -> bool:
    """A version still being made ("0.2.0.dev0"): older than 0.2.0 itself."""
    return ".dev" in text


def newer(latest: str | None, current: str = VERSION) -> str | None:
    """The latest release's version ("0.2.0"), if it's newer than this
    game's; else None (older, the same, or not a version at all). A
    version in work is older than the release of its number."""
    theirs, ours = parse_version(latest or ""), parse_version(current)
    if theirs is None or ours is None or theirs < ours:
        return None
    if theirs == ours and not (in_work(current) and not in_work(latest or "")):
        return None
    return ".".join(str(n) for n in theirs)


def notice(version: str) -> str:
    """What the start screen says of a newer version: a line; where to get
    it is on its ABOUT page (client/about.py)."""
    return f"VERSION {version} IS OUT - SEE ABOUT"


def fetch_latest_tag(timeout: float = TIMEOUT_SECONDS) -> str | None:
    """The latest release's tag, asked of GitHub; None if it can't be had."""
    request = urllib.request.Request(
        LATEST_RELEASE,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ok-doomer"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            data = json.loads(answer.read(MAX_ANSWER))
    except (OSError, ValueError) as e:  # offline, no releases yet (404), not JSON
        log.debug("no word of a newer version: %s", e)
        return None
    tag = data.get("tag_name") if isinstance(data, dict) else None
    return tag if isinstance(tag, str) else None


def open_page(url: str = DOWNLOAD_PAGE) -> bool:
    """`url` in the player's browser; False if nothing would open it.

    An installed build on Linux has its own copies of system libraries on
    the library path (PyInstaller puts them there, keeping the path it
    found in LD_LIBRARY_PATH_ORIG); a browser started with that path can
    load them in place of its own and crash. So there the browser gets
    the path the game was started with."""
    if sys.platform.startswith("linux") and frozen():
        env = dict(os.environ)
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
        try:
            subprocess.Popen(
                ["xdg-open", url],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,  # not the game's: closing it leaves the browser
            )
        except OSError as e:
            log.info("couldn't open a browser: %s", e)
            return False
        return True
    try:
        return webbrowser.open(url)
    except webbrowser.Error as e:
        log.info("couldn't open a browser: %s", e)
        return False


class UpdateCheck:
    """Asks once, on a thread of its own; `newer` is the newer version's
    number once (and if) there's word of one."""

    def __init__(
        self, fetch: Callable[[], str | None] = fetch_latest_tag, current: str = VERSION
    ) -> None:
        self.newer: str | None = None
        self._fetch, self._current = fetch, current
        self._thread = threading.Thread(target=self._ask, name="update-check", daemon=True)
        self._thread.start()

    def _ask(self) -> None:
        self.newer = newer(self._fetch(), self._current)
        if self.newer is not None:
            log.info("version %s is out (this is %s)", self.newer, self._current)

    def wait(self, timeout: float | None = None) -> None:
        """Until it's been answered (the tests)."""
        self._thread.join(timeout)
