"""Is a newer version out? An installed build can't update itself as a
checkout does (play.sh, play.bat: git), so once as it starts it asks GitHub
what the latest release is, and the start screen says if that's newer.

Only that: nothing's downloaded or installed, and what's shown is built
from the numbers of the version (never GitHub's text). Asked on a thread,
with a short timeout; no network, no answer, anything odd: no notice, no
complaint (a LAN game is often offline). `[updates] check = false` in the
client's settings turns it off; a checkout never asks.
"""

import json
import logging
import re
import threading
import urllib.request
from collections.abc import Callable

from ok_doomer.version import VERSION

log = logging.getLogger(__name__)

REPOSITORY = "colonelkablam/ok-doomer"
LATEST_RELEASE = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
DOWNLOADS = f"GITHUB.COM/{REPOSITORY.upper()}"  # as the start screen writes it
TIMEOUT_SECONDS = 3.0
MAX_ANSWER = 256 * 1024  # bytes of GitHub's answer read, at most
_TAG = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})")

Numbers = tuple[int, int, int]


def parse_version(text: str) -> Numbers | None:
    """ "v0.2.0" or "0.2.0" as (0, 2, 0); anything else: None."""
    match = _TAG.fullmatch(text.strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def newer(latest: str | None, current: str = VERSION) -> str | None:
    """The latest release's version ("0.2.0"), if it's newer than this
    game's; else None (older, the same, or not a version at all)."""
    theirs, ours = parse_version(latest or ""), parse_version(current)
    if theirs is None or ours is None or theirs <= ours:
        return None
    return ".".join(str(n) for n in theirs)


def notice(version: str) -> str:
    """What the start screen says of a newer version."""
    return f"VERSION {version} IS OUT: {DOWNLOADS}"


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
