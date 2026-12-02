"""Is a newer version out (client/updates.py)? Asked of GitHub by an
installed build; here, of stand-ins: no test touches the network."""

import urllib.request

import numpy as np

from ok_doomer.client import updates
from ok_doomer.client.config import ClientConfig
from ok_doomer.client.menu import Menu
from ok_doomer.client.updates import UpdateCheck, newer, notice, parse_version
from ok_doomer.shared.config import from_dict
from ok_doomer.version import VERSION


def test_versions_read_as_numbers_or_not_at_all() -> None:
    assert parse_version("v0.2.0") == (0, 2, 0)
    assert parse_version(" 1.10.3\n") == (1, 10, 3)
    for odd in ("", "v2", "0.2", "0.2.0-beta", "latest", "v0.2.0; rm -rf", "1.2.3.4"):
        assert parse_version(odd) is None, odd


def test_only_a_newer_version_is_news() -> None:
    assert newer("v0.2.0", "0.1.0") == "0.2.0"
    assert newer("v0.10.0", "0.9.9") == "0.10.0"  # by number, not by letters
    assert newer("v1.0.0", "0.9.0") == "1.0.0"
    assert newer("v0.1.0", "0.1.0") is None  # this one
    assert newer("v0.0.9", "0.1.0") is None  # an older one
    assert newer(None, "0.1.0") is None  # no answer
    assert newer("nightly", "0.1.0") is None  # not a version


def test_this_game_s_own_version_reads() -> None:
    assert parse_version(VERSION) is not None


def test_the_check_asks_once_on_its_own_thread() -> None:
    asked = []

    def fetch() -> str | None:
        asked.append(1)
        return "v9.0.0"

    check = UpdateCheck(fetch, current="0.1.0")
    check.wait(5.0)
    assert check.newer == "9.0.0" and asked == [1]


def test_no_answer_is_no_news_and_no_error() -> None:
    check = UpdateCheck(lambda: None, current="0.1.0")
    check.wait(5.0)
    assert check.newer is None


def test_fetching_survives_no_network(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def refuse(*args: object, **kwargs: object) -> None:
        raise OSError("network is unreachable")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    assert updates.fetch_latest_tag() is None


def test_fetching_reads_the_tag_and_nothing_odd(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    class Answer:
        def __init__(self, body: bytes) -> None:
            self.body = body

        def __enter__(self) -> "Answer":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, limit: int) -> bytes:
            return self.body[:limit]

    bodies = iter([b'{"tag_name": "v0.3.0"}', b'{"tag_name": 7}', b"[1, 2]", b"not json"])
    seen = []

    def urlopen(request, timeout):  # type: ignore[no-untyped-def]
        seen.append((request.full_url, request.get_header("User-agent"), timeout))
        return Answer(next(bodies))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert updates.fetch_latest_tag() == "v0.3.0"
    assert [updates.fetch_latest_tag() for _ in range(3)] == [None, None, None]
    url, agent, timeout = seen[0]
    assert url == updates.LATEST_RELEASE and agent == "ok-doomer" and timeout > 0


def test_the_menu_says_a_newer_version_is_out_and_which_this_is() -> None:
    plain, told = np.zeros((320, 200), dtype=np.uint8), np.zeros((320, 200), dtype=np.uint8)
    menu = Menu("ann")
    menu.draw(plain)
    assert plain[280:, :12].any()  # this version, top right
    menu.update = "0.2.0"
    menu.draw(told)
    assert (told != plain)[:, 172:186].any()  # the notice: a line over the hint
    assert not (told != plain)[:, :160].any()  # and nothing else moved
    menu.go("single")  # only the main screen says so
    other = np.zeros((320, 200), dtype=np.uint8)
    menu.draw(other)
    assert not other[280:, :12].any()


def test_the_notice_is_in_the_font() -> None:
    from ok_doomer.client.pixelart import FONT_5X7

    missing = set(notice("10.20.30") + f"V{VERSION}") - set(FONT_5X7)
    assert not missing, missing


def test_the_check_can_be_turned_off_in_the_settings() -> None:
    assert ClientConfig().updates.check
    assert not from_dict(ClientConfig, {"updates": {"check": False}}).updates.check
