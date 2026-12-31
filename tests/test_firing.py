"""Weapon prediction (client/firing.py): your own shots show on the click,
paced as the server paces them, each shown once."""

import math

from ok_doomer.client.firing import CONFIRM_SECONDS, FirePrediction
from ok_doomer.client.local import LocalSession
from ok_doomer.shared.building import arena_map_text
from ok_doomer.shared.events import Fired
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.weapons import MOP

COOLDOWN = MOP.cooldown


def test_a_click_fires_at_once_then_not_until_the_cooldown() -> None:
    f = FirePrediction()
    assert f.fire(0.0, True, COOLDOWN, 0.0)
    assert not f.fire(0.3, True, COOLDOWN, 0.0)
    assert f.fire(COOLDOWN, True, COOLDOWN, 0.0)


def test_nothing_without_the_button_or_a_weapon() -> None:
    f = FirePrediction()
    assert not f.fire(0.0, False, COOLDOWN, 0.0)
    assert not f.fire(0.0, True, 0.0, 0.0)  # no weapon in hand


def test_never_ahead_of_the_server() -> None:
    """The server says not for 0.3 s (a weapon just switched to): nor here."""
    f = FirePrediction()
    assert not f.fire(0.0, True, COOLDOWN, 0.3)
    assert not f.fire(0.2, True, COOLDOWN, 0.1)
    assert f.fire(0.31, True, COOLDOWN, 0.0)


def test_the_servers_fired_confirms_a_predicted_shot_or_shows_one() -> None:
    f = FirePrediction()
    assert not f.confirmed()  # nothing predicted: show the server's
    f.fire(0.0, True, COOLDOWN, 0.0)
    assert f.confirmed()  # predicted: already shown
    assert not f.confirmed()


def test_an_unconfirmed_guess_is_forgotten() -> None:
    f = FirePrediction()
    f.fire(0.0, True, COOLDOWN, 0.0)
    f.fire(CONFIRM_SECONDS + 0.2, False, COOLDOWN, 0.0)  # time passes; the server never said
    assert not f.confirmed()


def test_in_a_game_each_swing_shows_once_the_first_on_the_click() -> None:
    """The game loop's use of it (client/app.py), on a real (in-process)
    server: hold fire with the mop for two seconds."""
    session = LocalSession(arena_map_text(), "ann", "deathmatch")
    me = session.player
    me.weapons, me.weapon, me.ready_at = "mop", "mop", 0
    f = FirePrediction()
    dt, shown, fired, first_shown = 1 / 60, 0, 0, math.inf
    for frame in range(120):
        now = frame * dt
        held = PlayerInput(angle=0.0, fire=True)
        for event in session.update(dt, held):
            if isinstance(event, Fired) and event.player_id == session.me():
                fired += 1
                if not f.confirmed():  # (in-process, the server answers the same frame)
                    shown += 1
                    first_shown = min(first_shown, now)
        you = session.you()
        assert you is not None
        if f.fire(now, held.fire, COOLDOWN, session.weapon_ready_in()):
            shown += 1
            first_shown = min(first_shown, now)
    assert fired == 4  # 0, 0.6, 1.2, 1.8 s
    assert shown == fired  # each once
    assert first_shown == 0.0  # on the click, not a round trip later


def test_how_far_to_the_next() -> None:
    """The strip under the crosshair: from the click, not a round trip later."""
    shove = FirePrediction()
    assert shove.recharge(10.0, 3.0, 0.0) is None
    assert shove.fire(10.0, True, 3.0, 0.0)
    assert shove.recharge(10.0, 3.0, 0.0) == 0.0
    assert shove.recharge(11.5, 3.0, 0.0) == 0.5
    assert shove.recharge(13.0, 3.0, 0.0) is None
    assert shove.recharge(13.0, 3.0, 1.5) == 0.5  # the server says not yet
    assert shove.recharge(11.5, 0.0, 0.0) is None  # nothing in hand that shoves
