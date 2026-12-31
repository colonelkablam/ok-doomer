"""The sounds made in code (client/sounds.py), the mixer (client/audio.py)
and what plays when (client/soundscape.py)."""

import math

import numpy as np
import pytest

from ok_doomer.client.audio import Audio, stereo
from ok_doomer.client.bob import STEP_CELLS
from ok_doomer.client.config import AudioConfig
from ok_doomer.client.sounds import SOUNDS, _band, bank, save_wavs
from ok_doomer.client.soundscape import (
    AMBIENCE,
    CUBICLE,
    DOOR_FAMILY,
    LAND_SPEED,
    Soundscape,
    call_for,
    hit_sound,
    voice,
)
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.cubicles import CubicleDoor
from ok_doomer.shared.doors import HINGED, LIFT, SLIDING, Door
from ok_doomer.shared.enemies import ENEMY_ATTACKS, ENEMY_TYPES, Enemy
from ok_doomer.shared.events import (
    CubicleDoorUsed,
    Died,
    Dispensed,
    DoorLocked,
    EnemyAlerted,
    EnemyAttacked,
    EnemyDied,
    EnemyHurt,
    Event,
    Fired,
    Hurt,
    PassPickedUp,
    Refreshed,
    WeaponPickedUp,
)
from ok_doomer.shared.mapfile import GameMap, parse_map
from ok_doomer.shared.pickups import PICKUP_EFFECTS
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.weapons import AMMO_PICKUPS, WEAPONS

SPIN_UP = next(a.spin_up for a in AMBIENCE if a.sound == "server_hum")
RATE = 22050  # quicker to make than the mixer's 44100; the same shapes


# -- sounds ---------------------------------------------------------------


def test_every_sound_is_made_16_bit_loud_enough_and_never_clipped() -> None:
    made = bank(RATE)
    assert set(made) == set(SOUNDS)
    for name, variants in made.items():
        assert len(variants) == SOUNDS[name].variants
        for samples in variants:
            assert samples.dtype == np.int16 and samples.ndim == 1, name
            peak = int(np.max(np.abs(samples.astype(np.int32))))
            assert 0.2 * 32767 < peak < 32767, name


def test_one_shots_start_and_end_silent_so_they_dont_click() -> None:
    for name, variants in bank(RATE).items():
        if SOUNDS[name].loop:
            continue
        for samples in variants:
            assert abs(int(samples[0])) < 50 and abs(int(samples[-1])) < 50, name


def test_loops_have_no_jump_where_their_end_meets_their_start() -> None:
    loops = [name for name, kind in SOUNDS.items() if kind.loop]
    assert {"server_hum", "vending_hum"} <= set(loops)
    for name in loops:
        (samples,) = bank(RATE)[name]
        x = samples.astype(np.int32)
        steps = np.abs(np.diff(x))
        assert abs(x[0] - x[-1]) <= 3 * np.percentile(steps, 99), name


def test_sounds_are_the_same_every_run_and_variants_differ() -> None:
    kind = SOUNDS["step_carpet"]
    from ok_doomer.client.sounds import make

    assert np.array_equal(make(kind, RATE, 0), make(kind, RATE, 0))
    assert not np.array_equal(make(kind, RATE, 0), make(kind, RATE, 1))


def test_every_weapon_and_the_drone_have_their_sounds() -> None:
    for weapon in WEAPONS:
        assert f"fire_{weapon}" in SOUNDS
    for call in ("moan", "alert", "attack", "death", "search", "hurt"):
        assert f"drone_{call}" in SOUNDS


def test_save_wavs_writes_one_file_a_variant(tmp_path: object) -> None:
    names = save_wavs(str(tmp_path), RATE)
    assert len(names) == sum(k.variants for k in SOUNDS.values())


# -- placing a sound ------------------------------------------------------


def test_a_sound_to_your_right_is_louder_in_your_right_ear() -> None:
    # Facing east (0), y down: south (+y) is on your right.
    left, right = stereo((0.0, 0.0, 0.0), 0.0, 4.0, 20.0)
    assert right > left > 0.0
    left, right = stereo((0.0, 0.0, math.pi), 0.0, 4.0, 20.0)  # facing west: now on your left
    assert left > right > 0.0


def test_a_sound_ahead_is_in_the_middle_and_quieter_further_off() -> None:
    near = stereo((0.0, 0.0, 0.0), 2.0, 0.0, 20.0)
    far = stereo((0.0, 0.0, 0.0), 8.0, 0.0, 20.0)
    assert near[0] == pytest.approx(near[1]) and far[0] == pytest.approx(far[1])
    assert far[0] < near[0]
    assert stereo((0.0, 0.0, 0.0), 25.0, 0.0, 20.0) == (0.0, 0.0)


def test_audio_plays_on_the_dummy_driver_and_off_does_nothing() -> None:
    import pygame

    pygame.mixer.init()
    try:
        audio = Audio(AudioConfig())
        assert audio.on
        audio.place(0.0, 0.0, 0.0)
        audio.at("drone_moan", 2.0, 1.0)
        audio.here("use")
        audio.loop("server_hum", 0.2, 0.3)
        audio.loop("vending_hum", 0.2, 0.3)
        audio.pause(True)
        audio.pause(False)
        audio.loop("server_hum", 0.0, 0.0)
        audio.stop()
        off = Audio(AudioConfig(enabled=False))
        assert not off.on
        off.at("drone_moan", 1.0, 1.0)  # quietly nothing
        off.loop("server_hum", 1.0, 1.0)
    finally:
        pygame.mixer.quit()


# -- what plays when ------------------------------------------------------


class Heard:
    """A Speaker that writes down what it's asked to play."""

    def __init__(self) -> None:
        self.played: list[tuple[str, float | None, float | None, float]] = []
        self.loops: dict[str, tuple[float, float]] = {}

    def place(self, x: float, y: float, facing: float) -> None:
        pass

    def at(
        self, name: str, x: float, y: float, loudness: float = 1.0, hearing: float | None = None
    ) -> None:
        self.played.append((name, x, y, loudness))

    def here(self, name: str, loudness: float = 1.0) -> None:
        self.played.append((name, None, None, loudness))

    def loop(self, name: str, left: float, right: float) -> None:
        self.loops[name] = (left, right)

    @property
    def humming(self) -> tuple[float, float]:
        return self.loops.get("server_hum", (0.0, 0.0))

    def names(self) -> list[str]:
        return [p[0] for p in self.played]


def _ground() -> GameMap:
    return parse_map(floor_map_text("G"))


def _frame(
    scape: Soundscape,
    me: PlayerState,
    others: tuple[PlayerState, ...] = (),
    enemies: tuple[Enemy, ...] = (),
    events: tuple[Event, ...] = (),
    now: float = 0.0,
    power: bool = False,
    dt: float = 1 / 60,
) -> None:
    ear = (me.x, me.y, me.angle)
    scape.update(now, dt, ear, me.id, [me, *others], list(enemies), list(events), power)


def test_your_steps_come_once_a_step_walked_and_not_in_the_air() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    for _ in range(100):  # 3 steps' worth, in small moves
        me.x += 3 * STEP_CELLS / 100
        _frame(scape, me)
    assert heard.names().count("step_carpet") == 3
    assert all(p[1] is None for p in heard.played)  # yours: in the middle
    heard.played.clear()
    me.on_ground, me.z_velocity = False, 1.0
    for _ in range(100):
        me.x += 3 * STEP_CELLS / 100
        _frame(scape, me)
    assert heard.names() == []


def test_landing_a_jump_thumps_but_stepping_down_a_stair_doesnt() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    me.on_ground, me.z_velocity = False, -(LAND_SPEED + 0.5)
    _frame(scape, me)
    me.on_ground = True
    _frame(scape, me)
    assert heard.names() == ["land_carpet"]
    heard.played.clear()
    me.on_ground, me.z_velocity = False, -1.5  # off a stair
    _frame(scape, me)
    me.on_ground = True
    _frame(scape, me)
    assert heard.names() == []


def test_others_steps_and_shots_come_from_where_they_are_yours_from_the_loop() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    bob = PlayerState(2, "bob", 9.0, 5.0, 0.0, crouching=True)
    for _ in range(60):
        bob.y += STEP_CELLS / 60
        _frame(scape, me, (bob,))
    ((name, x, _, loudness),) = heard.played
    assert name == "step_carpet" and x == 9.0 and loudness < 0.5  # crouched: softer
    heard.played.clear()
    _frame(scape, me, (bob,), events=(Fired(0, 2, "mop"), Fired(0, 1, "mop")))
    assert heard.played == [("fire_mop", 9.0, bob.y, 1.0)]  # yours: the loop plays it
    scape.fired("staple_gun")
    scape.used()
    assert heard.names()[-2:] == ["fire_staple_gun", "use"]


def test_drones_moan_on_their_own_and_call_out_attack_and_die_where_they_stand() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    drones = tuple(Enemy(10 + i, "drone", 6.0 + i, 5.0, 0.0, 30) for i in range(3))
    for frame in range(60 * 30):
        _frame(scape, me, enemies=drones, now=frame / 60)
    calls = heard.names().count("drone_moan") + heard.names().count("drone_search")
    assert 3 * 30 / 12 <= calls <= 3 * 30 / 5 + 3  # each every 5-12 s
    assert heard.names().count("drone_search") < calls / 2  # now and then a sniff, mostly moans
    heard.played.clear()
    events = (EnemyAlerted(0, 10, "drone", 1, "sight"), EnemyAttacked(0, 11, "drone", "swipe", 1))
    _frame(scape, me, enemies=drones, events=events, now=30.0)
    drones[2].dead_at = 5
    _frame(scape, me, enemies=drones, events=(EnemyDied(0, 12, "drone", 1),), now=30.0)
    assert heard.played == [
        ("drone_alert", 6.0, 5.0, 1.0),
        ("drone_attack", 7.0, 5.0, 1.0),
        ("drone_death", 8.0, 5.0, 1.0),
    ]
    assert 12 not in scape.moans  # the dead don't moan


def test_a_searching_drone_sniffs_instead_of_moaning_and_stops_when_it_gives_up() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    drone = Enemy(10, "drone", 7.0, 5.0, 0.0, 30, goal="search")
    when = []
    for frame in range(60 * 60):  # searching a minute (a search is 5 s: many searches' worth)
        heard.played.clear()
        _frame(scape, me, enemies=(drone,), now=frame / 60)
        drone_calls = [n for n in heard.names() if n.startswith("drone_")]
        assert "drone_moan" not in drone_calls
        when += [frame / 60 for _ in drone_calls]
    gaps = [b - a for a, b in zip(when, when[1:], strict=False)]
    pairs = sum(0.8 <= g <= 1.02 for g in gaps)  # a second straight after the first
    alone = sum(1.4 <= g <= 2.62 for g in gaps)
    assert pairs + alone == len(gaps) and pairs >= 5 and alone >= 5
    assert when[0] <= 0.82  # the first soon
    heard.played.clear()
    heard.played.clear()
    drone.goal = "return"  # it gave up
    for frame in range(60 * 5, 60 * 7):
        _frame(scape, me, enemies=(drone,), now=frame / 60)
    assert heard.names() == []  # not straight away: neither a sniff nor a moan


def test_the_servers_hum_only_with_the_power_on_rising_as_they_spin_up() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 29.5, 14.7, 0.0)  # by the plant room's cabinets, facing them
    _frame(scape, me)
    assert heard.humming == (0.0, 0.0)
    _frame(scape, me, power=True, dt=SPIN_UP / 3)
    early = heard.humming
    _frame(scape, me, power=True, dt=SPIN_UP)
    full = heard.humming
    assert 0.0 < early[0] < full[0]
    assert full[0] == pytest.approx(full[1], rel=0.2)  # ahead of you: both ears
    _frame(scape, me, power=False)
    assert heard.humming == (0.0, 0.0)
    far = PlayerState(1, "me", 5.0, 5.0, 0.0)
    _frame(scape, far, power=True, dt=SPIN_UP)
    assert heard.humming == (0.0, 0.0)  # out of earshot


def test_dispensers_sound_from_the_machine_giving_or_refusing_but_dead_without_power() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.6, 7.3, 0.0)  # at the cooler at (5.65, 6.87)
    _frame(scape, me, events=(Dispensed(0, 1, "water_cooler", "health", 5, 20),))
    ((name, x, y, _),) = heard.played
    assert name == "water_cooler_dispense" and x == 5.65 and y == pytest.approx(6.87)
    heard.played.clear()
    vend = PlayerState(1, "me", 9.5, 15.5, math.pi)  # at the vending machine (9.01, 15.5)
    for reason in ("full", "no power"):
        _frame(scape, vend, events=(Dispensed(0, 1, "vending_machine", "health", 0, 40, reason),))
    assert heard.names() == ["vending_machine_refuse"]


def test_water_coolers_blub_now_and_then_each_on_its_own() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.6, 7.3, 0.0)
    for frame in range(60 * 120):
        _frame(scape, me, now=frame / 60)
    blubs = [p for p in heard.played if p[0] == "water_cooler_blub"]
    assert len({(x, y) for _, x, y, _ in blubs}) >= 3  # several coolers, not in step
    assert 120 / 40 <= len(blubs) / 6 <= 120 / 12 + 1  # each every 12-40 s


def test_the_vending_machine_hums_only_with_the_power_on() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 10.0, 15.5, math.pi)  # facing it, a cell off
    _frame(scape, me)
    assert heard.loops["vending_hum"] == (0.0, 0.0)
    _frame(scape, me, power=True, dt=1.0)
    left, right = heard.loops["vending_hum"]
    assert left > 0.0 and left == pytest.approx(right, rel=0.2)


def test_the_four_carpet_steps_are_unlike_each_other() -> None:
    """Not one recipe with a little noise (noise alone makes any two
    uncorrelated): their brightness, the spectrum's centre, spreads wide."""
    centres = []
    for v in bank(RATE)["step_carpet"]:
        spectrum = np.abs(np.fft.rfft(v.astype(np.float64)))
        freqs = np.fft.rfftfreq(len(v), 1.0 / RATE)
        centres.append(float(np.sum(spectrum * freqs) / np.sum(spectrum)))
    assert len(centres) == 4
    assert max(centres) / min(centres) > 2.5  # FOOTFALLS: ~4x


def test_servers_bleep_with_the_power_on_and_close_by_only() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 29.5, 14.7, 0.0)
    for frame in range(60 * 30):
        _frame(scape, me, now=frame / 60)
    assert "server_bleep" not in heard.names()
    for frame in range(60 * 30):
        _frame(scape, me, now=30 + frame / 60, power=True)
    bleeps = [p for p in heard.played if p[0] == "server_bleep"]
    assert len(bleeps) >= 5  # several cabinets, every 3-12 s each


def _door_frame(
    scape: Soundscape,
    doors: tuple[Door, ...] = (),
    cubicles: tuple[CubicleDoor, ...] = (),
    events: tuple[Event, ...] = (),
) -> None:
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    scape.update(0.0, 1 / 60, (5.0, 5.0, 0.0), 1, [me], [], list(events), False, doors, cubicles)


def test_a_door_sounds_as_it_starts_to_open_gets_there_starts_to_close_and_shuts() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    door = Door(7, HINGED, 6.5, 5.5, 0.0)
    _door_frame(scape, (door,))
    assert heard.names() == []  # first seen: nothing's happened
    door.opening, door.open = True, 0.1
    _door_frame(scape, (door,))
    door.open = 1.0
    _door_frame(scape, (door,))
    door.opening, door.open = False, 0.9
    _door_frame(scape, (door,))
    door.open = 0.0
    _door_frame(scape, (door,))
    assert heard.names() == ["door_open", "door_opened", "door_close", "door_shut"]
    assert all((x, y) == door.centre for _, x, y, _ in heard.played)


def test_a_lift_dings_as_its_car_arrives_but_not_reopened_from_inside() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    lift = Door(3, LIFT, 2.5, 2.5, 0.0, called=True, car_floor=2.0, here=0)
    _door_frame(scape, (lift,))
    lift.called, lift.car_floor, lift.opening, lift.open = False, 0.0, True, 0.05
    _door_frame(scape, (lift,))
    assert heard.names() == ["lift_ding", "lift_open"]
    heard.played.clear()
    lift.opening = False  # shut from the car's panel, then opened again
    _door_frame(scape, (lift,))
    lift.opening = True
    _door_frame(scape, (lift,))
    assert heard.names() == ["lift_close", "lift_open"]


def test_glass_doors_open_for_whoever_is_near_with_no_event() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    glass = Door(4, SLIDING, 8.5, 5.5, 0.0)
    _door_frame(scape, (glass,))
    glass.opening, glass.open = True, 0.1
    _door_frame(scape, (glass,))
    assert heard.names() == ["glass_open"]


def test_locked_doors_and_engaged_cubicles_rattle_where_they_are() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    door = Door(7, HINGED, 6.5, 5.5, 0.0, lock="blue")
    cubicle = CubicleDoor(9, 3.0, 3.0, 0.0, 0, 2, locked=True)
    events = (DoorLocked(0, 7, 1, "blue"), CubicleDoorUsed(0, 9, 1, False, engaged=True))
    _door_frame(scape, (door,), (cubicle,), events)
    assert heard.played == [
        ("door_locked", *door.centre, 1.0),
        ("cubicle_engaged", *cubicle.centre(), 1.0),
    ]


def test_every_door_family_has_its_sounds_and_the_lift_its_ding() -> None:
    for family in {*DOOR_FAMILY.values(), CUBICLE}:
        assert f"{family}_open" in SOUNDS and f"{family}_shut" in SOUNDS, family
    assert "lift_ding" in SOUNDS and "door_locked" in SOUNDS


def _likeness(a: np.ndarray, b: np.ndarray) -> float:
    """How alike two sounds are, 0..1: their loudness over time (to ~16 ms)
    times their spectra's shape (log, smoothed over 40 Hz, so not the
    noise's grain), each a correlation."""

    def envelope(v: np.ndarray, n: int) -> np.ndarray:
        e = np.pad(_band(np.abs(v.astype(np.float64)), RATE, 0, 60), (0, n - len(v)))
        return np.asarray(e / np.linalg.norm(e))

    def shape(v: np.ndarray) -> np.ndarray:
        s = np.abs(np.fft.rfft(v.astype(np.float64), 2 * RATE))
        s = np.log(np.convolve(s, np.ones(80) / 80, "same")[40:16000] + 1e-6)
        s -= s.mean()
        return np.asarray(s / np.linalg.norm(s))

    n = max(len(a), len(b))
    return float(envelope(a, n) @ envelope(b, n)) * float(shape(a) @ shape(b))


def test_no_two_variants_of_a_sound_are_near_copies() -> None:
    """Variants are for sounds heard over and over, and are worth having
    only if you can tell them apart (the user, 15 Dec 2026). Before that,
    most were copies but for the noise's grain: the mop's swings were
    0.99 alike by this measure, the lift doors' 0.97; designed ones are
    0.9 or less."""
    for name, variants in bank(RATE).items():
        for i, a in enumerate(variants):
            for b in variants[i + 1 :]:
                assert _likeness(a, b) < 0.93, name


def test_the_staple_guns_shots_ring_at_different_pitches() -> None:
    rings = []
    for samples in bank(RATE)["fire_staple_gun"]:
        spectrum = np.abs(np.fft.rfft(samples.astype(np.float64)))
        freqs = np.fft.rfftfreq(len(samples), 1.0 / RATE)
        near = (freqs > 1400) & (freqs < 2400)  # the ring's lowest partial
        rings.append(float(freqs[near][np.argmax(spectrum[near])]))
    rings.sort()
    for low, high in zip(rings, rings[1:], strict=False):
        assert high / low > 1.1  # more than a semitone and a half apart


def test_every_blow_and_pickup_the_soundscape_can_name_has_its_sound() -> None:
    for weapon in WEAPONS:
        assert f"hit_{weapon}" in SOUNDS
    for kind in ENEMY_TYPES.values():
        e = Enemy(1, kind.name, 0.0, 0.0, 0.0, kind.health)
        for call in ("hurt", "alert", "search", "moan", "death"):
            assert f"{voice(e)}_{call}" in SOUNDS
        if kind.boss:
            assert "boss_enraged" in SOUNDS and "slam" in SOUNDS and "dazed" in SOUNDS
        for attack in kind.attacks:
            assert hit_sound(ENEMY_ATTACKS[attack]) in SOUNDS
            assert call_for(e, attack) in SOUNDS
    for pickup in (*AMMO_PICKUPS, *PICKUP_EFFECTS):
        assert f"pickup_{pickup}" in SOUNDS
    for name in (
        "hurt",
        "death",
        "pickup_weapon",
        "pickup_pass",
        "pickup_token",
        "pickup_contract",
        "upgrade",
    ):
        assert name in SOUNDS


def test_a_hit_is_the_blow_by_what_dealt_it_then_a_cry_from_whoever_took_it() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    bob = PlayerState(2, "bob", 9.0, 5.0, 0.0, weapon="mop")
    _frame(scape, me, (bob,), events=(Hurt(0, 1, 20, 0, 2, 80),))
    assert heard.played == [("hit_mop", None, None, 1.0), ("hurt", None, None, 1.0)]  # yours
    heard.played.clear()
    drones = (Enemy(10, "drone", 8.0, 5.0, 0.0, 30), Enemy(11, "drone", 6.0, 5.0, 0.0, 30))
    drones[0].swing_at = 3  # the far one's mid-swing: its blow, not the near one's idle hands
    _frame(scape, me, (bob,), drones, events=(Hurt(0, 2, 10, 0, 0, 70),), now=1.0)
    assert heard.played == [("hit_swipe", 9.0, 5.0, 1.0), ("hurt", 9.0, 5.0, 1.0)]
    heard.played.clear()
    dying = (Hurt(0, 2, 70, 0, 0, 0), Died(0, 2, "bob", 0, ""))
    _frame(scape, me, (bob,), drones, events=dying, now=2.0)
    assert heard.names() == ["hit_swipe", "death"]  # no cry as well: the death is it


def test_a_drone_shot_cries_out_but_not_at_every_staple_and_not_as_it_dies() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0, weapon="staple_gun")
    drone = Enemy(10, "drone", 8.0, 5.0, 0.0, 30)
    for i, health in enumerate((26, 22, 18)):
        hit = (EnemyHurt(0, 10, "drone", 4, 1, health),)
        _frame(scape, me, enemies=(drone,), events=hit, now=0.1 * i)
    assert heard.names() == ["hit_staple_gun", "drone_hurt", "hit_staple_gun", "hit_staple_gun"]
    assert all(p[1:3] == (8.0, 5.0) for p in heard.played)  # from the Drone
    heard.played.clear()
    _frame(scape, me, enemies=(drone,), events=(EnemyHurt(0, 10, "drone", 18, 1, 0),), now=5.0)
    assert heard.names() == ["hit_staple_gun"]  # dead: its death call follows (EnemyDied)


def test_pickups_yours_in_the_middle_others_from_them_and_a_pass_for_everyone() -> None:
    heard = Heard()
    scape = Soundscape(heard, _ground())
    me = PlayerState(1, "me", 5.0, 5.0, 0.0)
    bob = PlayerState(2, "bob", 9.0, 5.0, 0.0)
    events = (
        Refreshed(0, 1, "coffee_cup", "coffee", 5),
        Refreshed(0, 1, "coffee_cup", "coffee", 0),  # full: nothing taken, nothing heard
        Refreshed(0, 2, "staples", "staples", 20),
        WeaponPickedUp(0, 2, "staple_gun"),
        PassPickedUp(0, 2, "blue"),
    )
    _frame(scape, me, (bob,), events=events)
    assert heard.played == [
        ("pickup_coffee_cup", None, None, 1.0),
        ("pickup_staples", 9.0, 5.0, 1.0),
        ("pickup_weapon", 9.0, 5.0, 1.0),
        ("pickup_pass", None, None, 1.0),
    ]
