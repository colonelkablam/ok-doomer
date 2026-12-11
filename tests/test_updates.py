"""Is a newer version out (client/updates.py)? Asked of GitHub by an
installed build; here, of stand-ins: no test touches the network."""

import subprocess
import sys
import urllib.request
import webbrowser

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


def test_a_version_in_work_is_older_than_its_release() -> None:
    assert parse_version("0.2.0.dev0") == (0, 2, 0)
    assert newer("v0.2.0", "0.2.0.dev0") == "0.2.0"  # its release is out
    assert newer("v0.1.0", "0.2.0.dev0") is None  # the last one: older
    assert newer("v0.3.0", "0.2.0.dev0") == "0.3.0"
    assert newer("v0.2.0.dev0", "0.2.0.dev0") is None  # (never released, but)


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

    missing = set(notice("10.20.30") + f"V{VERSION.upper()}") - set(FONT_5X7)
    assert not missing, missing


def test_the_check_can_be_turned_off_in_the_settings() -> None:
    assert ClientConfig().updates.check
    assert not from_dict(ClientConfig, {"updates": {"check": False}}).updates.check


def test_about_offers_the_newer_version_and_opens_its_page() -> None:
    menu = Menu("ann")
    menu.go("about")
    assert [i.action for i in menu.items()] == ["back"]  # nothing newer: just back
    menu.update = "0.2.0"
    labels = [i.label for i in menu.items()]
    assert labels[0] == "GET VERSION 0.2.0 - OPENS YOUR BROWSER" and labels[-1] == "BACK"
    opened: list[str] = []

    def opens() -> bool:
        opened.append("page")
        return True

    menu.open_page = opens
    assert menu.activate(0) is None and opened == ["page"]
    assert menu.screen == "about" and "YOUR BROWSER" in menu.message  # stays put, says so
    menu.open_page = lambda: False
    menu.activate(0)
    assert "ADDRESS IS ABOVE" in menu.message  # no browser: the page has the address


def test_the_button_s_words_are_in_the_font_and_fit() -> None:
    from ok_doomer.client.about import about_lines
    from ok_doomer.client.pixelart import FONT_5X7

    menu = Menu("ann")
    menu.go("about")
    menu.update = "10.20.30"
    messages = []
    for result in (True, False):
        menu.open_page = (lambda: True) if result else (lambda: False)
        menu.activate(0)
        messages.append(menu.message)
    words = [menu.items()[0].label, *messages, *(w for w, _ in about_lines("10.20.30"))]
    assert not {c for w in words for c in w.upper()} - set(FONT_5X7)  # drawn in capitals
    assert max(len(w) for w in words) <= 48  # each one line, at the page's size
    quiet = np.zeros((320, 200), dtype=np.uint8)
    menu.message = ""
    menu.draw(quiet)
    for message in messages:  # the fullest the page gets: the button and a message
        menu.message = message
        page = np.zeros((320, 200), dtype=np.uint8)
        menu.draw(page)
        assert menu.rows[-1][1] < 175  # BACK
        assert (page[:, 186:] == quiet[:, 186:]).all()  # the message stops above the hint
        assert (page != quiet).any()  # and is drawn


def test_the_page_opened_is_ours_whatever_github_says(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    opened: list[str] = []
    monkeypatch.setattr(updates, "frozen", lambda: False)

    def browser(url: str) -> bool:
        opened.append(url)
        return True

    monkeypatch.setattr(webbrowser, "open", browser)
    assert updates.open_page() and opened == [
        "https://github.com/colonelkablam/ok-doomer/releases/latest"
    ]


def test_an_installed_linux_build_gives_the_browser_the_system_s_libraries(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """PyInstaller's own library path would be inherited by the browser
    (and can crash it): the path from before the game started is put back."""
    started: list[tuple[list[str], dict[str, str]]] = []

    def popen(args: list[str], env: dict[str, str], **kwargs: object) -> None:
        started.append((args, env))

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(updates, "frozen", lambda: True)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/game/_internal")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/local/lib")
    assert updates.open_page("https://example.invalid/x")
    args, env = started[0]
    assert args == ["xdg-open", "https://example.invalid/x"]
    assert env["LD_LIBRARY_PATH"] == "/usr/local/lib" and "LD_LIBRARY_PATH_ORIG" not in env
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG")  # there was none before: none for the browser
    updates.open_page("https://example.invalid/x")
    assert "LD_LIBRARY_PATH" not in started[1][1]

    def no_xdg_open(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("xdg-open")

    monkeypatch.setattr(subprocess, "Popen", no_xdg_open)
    assert not updates.open_page("https://example.invalid/x")
