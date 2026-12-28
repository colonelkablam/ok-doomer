"""The boss's PC: its DOS (client/dos.py), and sitting down at it
(client/deskpc.py)."""

import math
from pathlib import Path

import numpy as np
import pygame
import pytest

from ok_doomer.client.app import run
from ok_doomer.client.config import ClientConfig, RenderConfig
from ok_doomer.client.deskpc import DOS_FONT, GLASS, LEAN_SECONDS, MARGIN, TAP, DeskPC, pc_at
from ok_doomer.client.dos import BOOT, COLUMNS, DISK, ROWS, TYPED_MAX, Dos
from ok_doomer.client.input import KeyboardMouseInput, compose_input
from ok_doomer.client.local import LocalSession
from ok_doomer.client.render import Camera
from ok_doomer.shared.events import Event, Hurt
from ok_doomer.shared.mapfile import GameMap, load_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.sim import step
from ok_doomer.shared.world import new_world

OFFICE = load_map("maps/office.map")
PC = next(t for t in OFFICE.things if t.type == "pc")
DT = 1 / 60


def ready() -> Dos:
    dos = Dos()
    dos.key(pygame.K_SPACE, " ")  # skips the boot
    return dos


def enter(dos: Dos, line: str) -> list[str]:
    """Type a line; what it printed."""
    dos.lines.clear()
    for c in line:
        dos.key(ord(c), c)
    dos.key(pygame.K_RETURN, "\r")
    assert dos.lines[-1] == ""
    return dos.lines[1:-1]


def test_boot_shows_line_by_line_then_the_prompt() -> None:
    dos = Dos()
    assert dos.screen() == []
    for _ in range(600):
        dos.tick(DT)
    assert dos.lines == list(BOOT)
    assert dos.screen() == [*BOOT, "C:\\>_"]


def test_a_key_skips_the_boot_and_isnt_typed() -> None:
    dos = ready()
    assert dos.lines == list(BOOT) and dos.typed == ""


def test_looking_round_the_disk() -> None:
    dos = ready()
    assert any("GAMES" in line and "<DIR>" in line for line in enter(dos, "dir"))
    assert enter(dos, "cd nowhere") == ["INVALID DIRECTORY"]
    assert enter(dos, "cd games") == []
    assert dos.prompt == "C:\\GAMES>"
    assert any("DOOM" in line and "10-12-93" in line for line in enter(dos, "dir"))
    assert "1993" in " ".join(enter(dos, "type readme.txt"))
    assert "PROGRAM" in enter(dos, "type doom.exe")[0]
    assert "NEEDS" in enter(dos, "doom")[0]
    enter(dos, "cd..")
    assert dos.prompt == "C:\\>"
    assert enter(dos, "doom") == ["BAD COMMAND OR FILE NAME"]  # not in this directory
    assert enter(dos, "type c:\\memos\\synergy.txt")[1] == "RE: SYNERGY"
    assert enter(dos, "type \\password.txt") and enter(dos, "type nope") == ["FILE NOT FOUND"]


def test_exit_delete_and_the_line_editor() -> None:
    dos = ready()
    before = {d: dict(files) for d, files in DISK.items()}
    assert "DENIED" in enter(dos, "del command.com")[0] and before == DISK
    dos.key(pygame.K_UP)
    assert dos.typed == "DEL COMMAND.COM"
    dos.key(pygame.K_BACKSPACE, "\b")
    assert dos.typed == "DEL COMMAND.CO"
    for _ in range(100):
        dos.key(pygame.K_x, "x")
    assert len(dos.typed) == TYPED_MAX
    dos.typed = ""
    assert not dos.left
    enter(dos, "exit")
    assert dos.left


def test_everything_fits_the_glass_in_letters_the_font_has() -> None:
    dos = ready()
    shown = [*BOOT]
    for d in DISK:
        shown += enter(dos, f"dir \\{d}")
        for name, file in DISK[d].items():
            printed = enter(dos, f"type \\{d}\\{name}" if d else f"type \\{name}")
            assert printed != ["FILE NOT FOUND"], name
            assert len(printed) <= ROWS - 2, name
            shown += printed + file.text.split("\n")
    for command in ("help", "ver", "date", "echo", "echo hi", "format c:"):
        shown += enter(dos, command)
    for line in shown:
        assert len(line) <= COLUMNS, line
        assert set(line) <= set(DOS_FONT), line
    longest = f"C:\\{max(DISK, key=len)}>" + "X" * TYPED_MAX + "_"
    assert len(longest) <= COLUMNS
    left, top, right, bottom = GLASS
    assert RenderConfig().width - left - right >= COLUMNS * 6 + 2 * MARGIN
    assert RenderConfig().height - top - bottom >= ROWS * 8 + 2 * MARGIN


# -- at the desk ----------------------------------------------------------------


def beside(pc_angle: float = PC.angle, dist: float = 0.85, **kw: object) -> PlayerState:
    """Someone on the screen's side of the PC, facing it."""
    x, y = PC.x + dist * math.cos(pc_angle), PC.y + dist * math.sin(pc_angle)
    return PlayerState(1, "p", x, y, pc_angle + math.pi, **kw)  # type: ignore[arg-type]


def test_which_pc_you_could_use() -> None:
    assert pc_at(OFFICE, beside(), power=True) == PC
    assert pc_at(OFFICE, beside(), power=False) is None  # a dead screen
    assert pc_at(OFFICE, beside(dist=1.2), power=True) is None
    assert pc_at(OFFICE, beside(PC.angle + math.pi), power=True) is None  # behind the tube
    turned = beside()
    turned.angle += math.pi
    assert pc_at(OFFICE, turned, power=True) is None


@pytest.mark.parametrize("path", ["maps/office.map", "maps/floor1.map"])
def test_you_can_walk_up_to_every_pcs_screen(path: str) -> None:
    game_map = load_map(path)
    for pc in (t for t in game_map.things if t.type == "pc"):
        assert walks_up(game_map, pc.x, pc.y, pc.angle)


def walks_up(game_map: GameMap, x: float, y: float, angle: float) -> bool:
    world = new_world(game_map, "coop")
    you = PlayerState(1, "p", x + 1.4 * math.cos(angle), y + 1.4 * math.sin(angle), angle + math.pi)
    world.players[1] = you
    for _ in range(60):
        step(world, {1: PlayerInput(forward=1.0, angle=angle + math.pi)})
    return pc_at(game_map, you, power=True) is not None


def tap(desk: DeskPC, seconds: float, here: bool = True) -> None:
    pc = PC if here else None
    for _ in range(max(1, round(seconds / DT))):
        desk.use(True, DT, pc, OFFICE)
    desk.use(False, DT, pc, OFFICE)


def sat_down() -> DeskPC:
    desk = DeskPC()
    tap(desk, 0.1)
    for _ in range(round(LEAN_SECONDS / DT) + 2):
        desk.update(DT, beside(), hurt=False)
    assert desk.at_screen
    return desk


def test_a_tap_sits_you_down_a_hold_doesnt() -> None:
    desk = DeskPC()
    tap(desk, TAP * 3)  # the IT Guy's download
    assert not desk.using
    tap(desk, 0.1, here=False)
    assert not desk.using
    desk.use(True, DT, None, OFFICE)  # E held as you walk up to it: not a tap there
    desk.use(True, DT, PC, OFFICE)
    desk.use(False, DT, PC, OFFICE)
    assert not desk.using
    tap(desk, 0.1)
    assert desk.using and not desk.at_screen  # leaning in yet


def test_the_view_leans_in_to_the_screen_and_back() -> None:
    desk = DeskPC()
    yours = Camera(PC.x - 0.8, PC.y, 0.3, 0.6, 0.2)
    assert desk.lean(yours) is yours
    desk = sat_down()
    at = desk.lean(yours)
    assert math.hypot(at.x - PC.x, at.y - PC.y) < 0.31 and at.pitch == pytest.approx(0.0)
    assert math.remainder(at.angle - PC.angle - math.pi, math.tau) == pytest.approx(0.0)
    desk.leave()
    assert not desk.at_screen and desk.leaned > 0.0
    for _ in range(60):
        desk.update(DT, beside(), hurt=False)
    assert desk.lean(yours) is yours


@pytest.mark.parametrize("why", ["hurt", "dead", "shoved", "exit"])
def test_what_gets_you_up(why: str) -> None:
    desk = sat_down()
    desk.dos.key(pygame.K_SPACE, " ")
    if why == "exit":
        enter(desk.dos, "exit")
    you = beside(dist=2.0) if why == "shoved" else beside()
    if why == "dead":
        you.respawn_at = 10
    desk.update(DT, you, hurt=why == "hurt")
    assert not desk.using
    assert (desk.leaned == 0.0) == (why != "exit")  # knocked out of it at once


def test_an_e_being_typed_as_youre_hit_isnt_a_tap() -> None:
    desk = sat_down()
    desk.update(DT, beside(), hurt=True)
    tap(desk, 0.1)  # still down from typing, then let go
    assert not desk.using
    tap(desk, 0.1)
    assert desk.using


def test_the_same_pc_keeps_its_screen() -> None:
    desk = sat_down()
    desk.dos.key(pygame.K_SPACE, " ")
    enter(desk.dos, "ver")
    dos = desk.dos
    desk.leave()
    desk.use(False, DT, PC, OFFICE)
    tap(desk, 0.1)
    assert desk.dos is dos and desk.using


def test_the_monitor_is_drawn_and_kept_until_it_changes() -> None:
    desk = sat_down()
    desk.dos.key(pygame.K_SPACE, " ")
    first, second = np.zeros((2, 320, 200), dtype=np.uint8)
    desk.draw(first)
    kept = desk._drawn
    desk.draw(second)
    assert desk._drawn is kept and (first == second).all()
    enter(desk.dos, "dir")
    desk.draw(second)
    assert (first != second).any()


# -- in the game loop ------------------------------------------------------------


class AtTheDesk(LocalSession):
    """Beside the boss's PC with the power on, following a script: update
    number -> keys pressed; `hit_at`: hurt then."""

    hit_at = -1

    def __init__(self, keys: dict[int, list[tuple[int, str]]], frames: int) -> None:
        super().__init__(Path("maps/office.map").read_text(), "smoke")
        self.keys, self.frames, self.n = keys, frames, 0
        self.inputs: list[PlayerInput] = []

    def power(self) -> bool:
        return True

    def you(self) -> PlayerState | None:
        return beside()

    def update(self, real_dt: float, player_input: PlayerInput) -> list[Event]:
        self.n += 1
        self.inputs.append(player_input)
        for key, char in self.keys.get(self.n, []):
            event = pygame.event.Event(pygame.KEYDOWN, key=key, unicode=char, mod=0)
            pygame.event.post(event)
        if self.n == self.frames:
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        super().update(real_dt, compose_input(frozenset(), 0.0))
        return [Hurt(0, self.me(), 5, 0, 0, 90)] if self.n == self.hit_at else []


@pytest.mark.parametrize("hit", [False, True])
def test_the_loop_gives_the_pc_the_keys_and_the_server_stillness(
    hit: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    desks: list[DeskPC] = []

    class Desk(DeskPC):
        def __init__(self) -> None:
            super().__init__()
            desks.append(self)

        def update(self, dt: float, you: PlayerState | None, hurt: bool) -> None:
            super().update(0.05, you, hurt)  # whatever the machine's speed

    class Session(AtTheDesk):
        hit_at = 20 if hit else -1

    session = Session(
        {12: [(pygame.K_SPACE, " ")], 14: [(ord(c), c) for c in "tver"], 16: [(pygame.K_F2, "")]},
        26,
    )

    def poll(self: KeyboardMouseInput, real_dt: float, keyboard: bool = True) -> PlayerInput:
        self.angle += 0.1  # a mouse on the move, W and fire held; E for a frame
        return PlayerInput(1.0, 0.0, self.angle, fire=True, use=session.n == 1)

    monkeypatch.setattr(KeyboardMouseInput, "poll", poll)
    monkeypatch.setattr("ok_doomer.client.app.DeskPC", Desk)
    run(session, ClientConfig(render=RenderConfig(vsync=False)), 0.0)
    (desk,) = desks
    assert desk.dos.typed == "TVER"  # T didn't open the chat
    still = session.inputs[5:19]
    assert all(i.forward == 0.0 and not i.fire for i in still)
    assert len({i.angle for i in still}) == 1
    assert desk.using is not hit
    assert session.inputs[-1].fire is hit  # thrown out: the controls are yours again
