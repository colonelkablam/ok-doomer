"""The scoreboard (F3, client/scoreboard.py) and deathmatch rounds
(shared/combat.py's check_match): first to the frag limit wins, an
intermission, then a fresh round."""

import numpy as np

from ok_doomer.client.config import RenderConfig
from ok_doomer.client.local import LocalSession
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.client.scoreboard import (
    NAME_FITS,
    draw_round_over,
    draw_scoreboard,
    score_lines,
    winner,
)
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.combat import check_match
from ok_doomer.shared.events import MatchStarted, MatchWon
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.snapshot import apply, capture


def _players() -> list[PlayerState]:
    ann, bob, cath = (
        PlayerState(i, n, 1.0, 1.0, 0.0) for i, n in ((1, "ann"), (2, "bob"), (3, "c" * 20))
    )
    ann.frags, bob.frags, cath.frags = 2, 5, -1
    return [ann, bob, cath]


def test_deathmatch_lists_the_best_first_with_frags_and_marks_you() -> None:
    assert score_lines(_players(), 1, True) == [
        (" BOB", "5"),
        (">ANN", "2"),
        (" " + "C" * NAME_FITS, "-1"),
    ]
    words = "".join(w for line in score_lines(_players(), 1, True) for w in line)
    assert set(words) <= set(FONT_5X7)


def test_the_campaign_lists_who_joined_first_without_frags() -> None:
    assert score_lines(_players(), 2, False) == [
        (" ANN", ""),
        (">BOB", ""),
        (" " + "C" * NAME_FITS, ""),
    ]


def test_drawn_small_in_the_top_right_corner() -> None:
    cfg = RenderConfig()
    blank = np.zeros((cfg.width, cfg.height), dtype=np.uint8)
    drawn = blank.copy()
    draw_scoreboard(drawn, _players(), 1, True, 10)
    changed = np.argwhere(drawn != blank)
    assert int(np.min(changed[:, 0])) > cfg.width // 2  # the right half
    assert int(np.max(changed[:, 1])) < cfg.height // 3  # the top
    assert (drawn != blank).mean() < 0.05  # out of the way


def test_the_winner_is_the_most_frags_the_first_in_on_a_tie() -> None:
    players = _players()
    assert winner(players).name == "bob"  # type: ignore[union-attr]
    players[0].frags = 5
    assert winner(players).name == "ann"  # type: ignore[union-attr]
    blank = np.zeros((RenderConfig().width, RenderConfig().height), dtype=np.uint8)
    draw_round_over(blank, players, 1, 4.2)
    assert blank.any()


def _deathmatch(bots: int = 1) -> LocalSession:
    session = LocalSession(arena_map_text(), "ann", "deathmatch", bots=bots)
    session.update(1 / 60, PlayerInput())
    return session


def test_the_frag_limit_ends_the_round_then_a_fresh_one_starts() -> None:
    session = _deathmatch()
    world = session.server.world
    me = world.players[session.me()]
    me.frags = world.config.combat.frag_limit
    me.weapons, me.ammo = "mop staple_gun", {"staples": 50}
    world.pickups[0].taken = True
    check_match(world)
    assert world.over_until > world.tick
    assert any(isinstance(e, MatchWon) and e.player_id == me.id for e in world.events)
    world.events.clear()
    world.tick = world.over_until
    check_match(world)
    assert world.over_until == -1
    assert any(isinstance(e, MatchStarted) for e in world.events)
    assert all(p.frags == 0 and p.health == 100 for p in world.players.values())
    assert me.weapons == "fists" and me.ammo == {} and not world.pickups[0].taken


def test_between_rounds_nobody_moves_or_fires() -> None:
    session = _deathmatch()
    world = session.server.world
    me = world.players[session.me()]
    me.frags = world.config.combat.frag_limit
    check_match(world)
    x, y = me.x, me.y
    for _ in range(30):
        session.update(1 / 60, PlayerInput(forward=1.0, fire=True))
    assert (me.x, me.y) == (x, y)
    assert session.round_over_in() is not None and session.round_over_in() > 0  # type: ignore[operator]


def test_the_intermission_reaches_the_client_in_the_snapshot() -> None:
    session = _deathmatch()
    world = session.server.world
    world.over_until = world.tick + 100
    snap = capture(world)
    apply(session.mirror.world, snap)
    assert session.mirror.world.over_until == world.over_until


def test_the_campaign_has_no_rounds() -> None:
    session = _deathmatch(bots=0)
    world = session.server.world
    world.mode = "coop"  # (the arena has no coop start: the rule's what's tested)
    world.players[session.me()].frags = 99
    check_match(world)
    assert world.over_until == -1 and session.round_over_in() is None


def test_stacked_lines_are_one_shaded_block_with_no_gap() -> None:
    from ok_doomer.client.hud import TextStack, text_box

    pixels = np.full((320, 200), 7, dtype=np.uint8)
    stack = TextStack(pixels)
    stack.text("HELLO THERE", 160.0, 60)
    stack.text("HI", 160.0, 70)  # a gap of a few rows between their panels
    first, second = (
        text_box("HELLO THERE", FONT_5X7, 160.0, 60),
        text_box("HI", FONT_5X7, 160.0, 70),
    )
    assert first is not None and second is not None and second[1] > first[3]
    gap = pixels[second[0] : second[2], first[3] : second[1]]
    assert (gap != 7).all()  # shaded
    assert (pixels[: first[0], :] == 7).all()  # nothing outside
