"""A run's next floor, made in slices while the one below's played
(server/game.py; shared/generator/floor.py, `Coming`; shared/slices.py)."""

import logging

import pytest

from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.building import RUN_FLOORS, START_FLOOR, floor_map_text
from ok_doomer.shared.generator import floor as floors
from ok_doomer.shared.generator.floor import Coming, generate
from ok_doomer.shared.generator.plan import Misfit
from ok_doomer.shared.generator.schedule import SCHEDULE, Team
from ok_doomer.shared.mapfile import format_map, parse_map
from ok_doomer.shared.modes import DEATHMATCH, SOLO
from ok_doomer.shared.protocol import PROTOCOL_VERSION, Hello, NewFloor, Welcome
from ok_doomer.shared.sim import RIDE_SECONDS
from ok_doomer.shared.slices import Work, finish

SEED = 5


def _server(mode: str = "coop", **config: object) -> GameServer:
    return GameServer(ServerConfig(mode=mode, **config), SEED)  # type: ignore[arg-type]


def _join(server: GameServer, name: str, role: str = "") -> int:
    welcome = server.join(Hello(PROTOCOL_VERSION, name))
    assert isinstance(welcome, Welcome)
    server.world.players[welcome.player_id].role = role
    return welcome.player_id


def _up(server: GameServer, pid: int) -> str:
    """The lift arrives: the map the player's sent."""
    server.world.ride = RIDE_SECONDS - server.world.config.dt / 2
    (sent,) = [m for m in server.tick()[pid] if isinstance(m, NewFloor)]
    return sent.map_text


def _text(storey: str, *roles: str) -> str:
    return format_map(generate(SEED, storey, Team(roles)).game_map)


def test_work_in_slices_gives_its_answer() -> None:
    def part(n: int) -> Work[int]:
        for _ in range(n):
            yield
        return n

    def whole() -> Work[int]:
        return (yield from part(2)) + (yield from part(3))

    assert sum(1 for _ in whole()) == 5 and finish(whole()) == 5


def test_a_runs_floors_are_the_ones_the_schedule_has() -> None:
    assert (START_FLOOR, *SCHEDULE) == RUN_FLOORS


def test_a_floor_made_in_slices_as_the_game_goes_is_the_same_floor() -> None:
    server = _server()
    ann = _join(server, "ann", "caretaker")
    assert server.coming is not None
    ticks = 0
    while not server.coming.ready:
        server.world.players[ann].health = 100
        server.clients[ann].last_heard = server.ticks  # (no need to send anything)
        server.tick()
        ticks += 1
    assert ticks > 500  # spread out, not done in a few
    assert _up(server, ann) == _text("1", "caretaker")


def test_taken_early_the_lift_still_brings_them_to_the_same_floors() -> None:
    server = _server()
    ann, _ = _join(server, "ann", "caretaker"), _join(server, "bob", "it_guy")
    assert _up(server, ann) == _text("1", "caretaker", "it_guy")
    assert server.world.map.storey == "1" and server.coming is not None
    assert server.coming.storey == "2"
    assert _up(server, ann) == _text("2", "caretaker", "it_guy")
    assert server.coming is None  # (the top of what's built)


def test_whoever_dropped_out_is_still_stocked_for() -> None:
    server = _server()
    ann, bob = _join(server, "ann", "caretaker"), _join(server, "bob", "it_guy")
    server.leave(bob)
    there = {t.type for t in parse_map(_up(server, ann)).things}
    assert {"nail_gun", "disk_drive", "nails", "floppies"} <= there


def test_alone_its_stocked_for_the_newb() -> None:
    server = _server(SOLO.name)
    assert _up(server, _join(server, "ann")) == _text("1")


def test_the_next_run_has_other_floors() -> None:
    server = _server()
    first = server.coming
    server._new_run({})
    assert first is not None and server.coming is not None
    assert server.coming is not first and server.coming.seed == server.run_seed != SEED


def test_deathmatch_and_a_server_told_not_to_make_none() -> None:
    assert _server(DEATHMATCH.name).coming is None
    server = _server(generated=False)
    assert server.coming is None
    assert _up(server, _join(server, "ann")) == floor_map_text("1")


def test_if_none_can_be_made_its_the_made_one(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def never(*_: object) -> None:
        raise Misfit("a test")

    monkeypatch.setattr(floors, "make_plan", never)
    with caplog.at_level(logging.ERROR):
        text = Coming(SEED, "2", alone=False).map_text({"caretaker"})
    assert text == floor_map_text("2") and "made floor" in caplog.text
    assert parse_map(text).storey == "2"  # the spare, as floor 2
    assert parse_map(text).walls == parse_map(floor_map_text("1")).walls
