"""Specials (shared/specials.py; GAME.md, "Specials"): a class gets charge
by holding E at its own sources (the IT Guy the boss's PC and the servers,
the Caretaker clinical waste bins), and spends it going berserk (Q): it
drains, and the class's own weapons do double damage meanwhile."""

from ok_doomer.shared.combat import hurt, respawn_due
from ok_doomer.shared.dispensers import DISPENSERS
from ok_doomer.shared.events import (
    BoostEnded,
    BoostRefused,
    BoostStarted,
    Dispensed,
    RummageStarted,
)
from ok_doomer.shared.mapfile import parse_map
from ok_doomer.shared.pickups import MAX_CHARGE
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.sim import step
from ok_doomer.shared.specials import BOOST_DAMAGE, BOOST_MIN, damage
from ok_doomer.shared.switches import POWER
from ok_doomer.shared.weapons import KEYBOARD, MOP, STAPLE_GUN
from ok_doomer.shared.world import World, drain_events, new_world

# A room: a clinical bin east of the start, a PC and a server further on.
MAP = """\
[walls]
###########
#.........#
#.........#
###########

[things]
coop_start 1.5 1.5 0
exit 9.5 1.5 0
dm_spawn 1.5 1.5 0
dm_spawn 9.5 2.5 0
dm_spawn 3.5 2.5 0
dm_spawn 6.5 2.5 0
bin_clinical 2.5 1.5 0
pc 5.5 1.5 0
server 8.5 1.5 0
"""

HOLD = PlayerInput(use=True)


def _world(role: str, x: float = 1.5, mode: str = "coop") -> World:
    world = new_world(parse_map(MAP), mode)
    world.players[1] = PlayerState(1, "ann", x, 1.5, 0.0, role=role)
    return world


def _hold(world: World, ticks: int, how: PlayerInput = HOLD) -> list[object]:
    events: list[object] = []
    for _ in range(ticks):
        step(world, {1: how})
        events += drain_events(world)
    return events


def test_the_caretaker_rummages_charge_out_of_a_clinical_bin_by_holding_e() -> None:
    world = _world("caretaker")
    ann = world.players[1]
    events = _hold(world, 30)  # half a second: not yet
    assert any(isinstance(e, RummageStarted) for e in events) and ann.charge == 0
    assert ann.rummaging >= 0
    events = _hold(world, 31)
    got = [e for e in events if isinstance(e, Dispensed)]
    assert got and got[0].meter == "charge" and ann.charge == DISPENSERS["bin_clinical"].per_use
    assert ann.rummaging == -1
    _hold(world, 1, PlayerInput())
    events = _hold(world, 80)  # once a floor: nothing left
    assert ann.charge == 50 and any(
        isinstance(e, Dispensed) and e.reason == "empty" for e in events
    )


def test_letting_go_moving_or_being_hurt_breaks_it_off() -> None:
    for broken in (
        PlayerInput(),
        PlayerInput(use=True, strafe=1.0),
        PlayerInput(use=True, fire=True),
    ):
        world = _world("caretaker")
        _hold(world, 40)
        _hold(world, 1, broken)
        assert world.players[1].rummaging == -1
        _hold(world, 40)  # holding on: it's not started again without a new press
        assert world.players[1].charge == 0
    world = _world("caretaker")
    _hold(world, 40)
    hurt(world, world.players[1], 5)
    _hold(world, 40)
    assert world.players[1].charge == 0


def test_a_source_is_its_class_alone() -> None:
    for role in ("", "it_guy"):  # the Newb, the other class: not for them
        world = _world(role)
        events = _hold(world, 70)
        assert world.players[1].charge == 0 and not any(
            isinstance(e, RummageStarted | Dispensed) for e in events
        )
    world = _world("caretaker", mode="deathmatch")  # classless
    _hold(world, 70)
    assert world.players[1].charge == 0


def test_the_it_guy_downloads_from_the_pc_and_from_servers_only_with_power() -> None:
    world = _world("it_guy", x=4.6)  # facing the PC
    _hold(world, 61)
    assert world.players[1].charge == 60
    world = _world("it_guy", x=7.6)  # the server, the power off
    world.flags.discard(POWER)  # (a map with no breaker starts with it on)
    events = _hold(world, 61)
    assert world.players[1].charge == 0
    assert any(isinstance(e, Dispensed) and e.reason == "no power" for e in events)
    world.flags.add(POWER)
    _hold(world, 1, PlayerInput())
    _hold(world, 61)
    assert world.players[1].charge == 15


def test_berserk_needs_enough_charge_then_drains_to_nothing() -> None:
    world = _world("it_guy")
    ann = world.players[1]
    ann.charge = BOOST_MIN - 1
    events = _hold(world, 1, PlayerInput(boost=True))
    assert not ann.boosting and any(isinstance(e, BoostRefused) for e in events)
    ann.charge = BOOST_MIN
    _hold(world, 1, PlayerInput())
    events = _hold(world, 1, PlayerInput(boost=True))
    assert ann.boosting and any(isinstance(e, BoostStarted) for e in events)
    events = _hold(world, 60 * 5 + 5, PlayerInput())  # 10 a second: 5 s
    assert not ann.boosting and ann.charge == 0
    assert sum(isinstance(e, BoostEnded) for e in events) == 1


def test_berserk_doubles_the_class_weapon_only() -> None:
    ann = PlayerState(1, "ann", 0.0, 0.0, 0.0, role="it_guy")
    assert damage(ann, KEYBOARD) == KEYBOARD.damage
    ann.boosting = True
    assert damage(ann, KEYBOARD) == KEYBOARD.damage * BOOST_DAMAGE
    assert damage(ann, STAPLE_GUN) == STAPLE_GUN.damage  # anyone's
    assert damage(ann, MOP) == MOP.damage  # not his


def test_dying_empties_the_bar_and_it_caps_at_the_most() -> None:
    world = _world("caretaker")
    ann = world.players[1]
    ann.charge, ann.boosting = MAX_CHARGE, True
    hurt(world, ann, 1000)
    assert ann.charge == 0 and not ann.boosting
    world.tick = ann.respawn_at
    respawn_due(world)
    assert ann.charge == 0
    world = _world("caretaker")
    world.players[1].charge = MAX_CHARGE - 10
    _hold(world, 61)
    assert world.players[1].charge == MAX_CHARGE  # what fits: the rest stays


def test_the_ground_floor_gives_each_class_about_the_same_charge() -> None:
    from pathlib import Path

    from ok_doomer.shared.dispensers import charge_by_role

    office = parse_map((Path(__file__).parent.parent / "maps" / "office.map").read_text())
    totals = charge_by_role(office)
    assert totals == {"it_guy": 180, "caretaker": 150}
    assert max(totals.values()) <= min(totals.values()) * 4 / 3  # within a third


def test_your_class_sees_tags_over_its_sources_with_charge_left_for_you() -> None:
    from ok_doomer.client.session import charge_tags, rummage

    def names(role: str, pose: int) -> str:
        return f"{role}_{pose}"

    def tags(world: World, now: float = 0.0) -> list[tuple[str, float]]:
        return [(t.name, t.x) for t in charge_tags(world, 1, names, 4, now)]

    world = _world("caretaker")
    assert tags(world) == [("caretaker_0", 2.6)]  # the bin (brought out 0.1), not the PC
    assert tags(world, 1.0) == [("caretaker_2", 2.6)]  # spinning: half a turn a second
    world.players[1].role = ""
    assert tags(world) == []  # the Newb: none
    world.players[1].role = "caretaker"
    _hold(world, 30)
    progress = rummage(world, 1)
    assert progress is not None and progress[0] == "Rummaging" and 0.4 < progress[1] < 0.6
    _hold(world, 31)
    assert rummage(world, 1) is None
    assert tags(world) == []  # used: gone
    world = _world("it_guy")
    world.flags.discard(POWER)
    assert [x for _, x in tags(world)] == [5.5]  # the PC; the server: no power


def test_the_gauge_shows_charge_and_whether_its_enough() -> None:
    from ok_doomer.client.statusbar import BERSERK, CHARGING, READY, gauge

    assert gauge(0, False) == [-1] * 8
    assert gauge(25, False)[0] == CHARGING and gauge(25, False)[1] == -1
    assert set(gauge(MAX_CHARGE, False)) == {READY}
    assert set(gauge(MAX_CHARGE, True)) == {BERSERK}
