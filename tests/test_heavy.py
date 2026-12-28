"""The classes' heavy weapons (shared/weapons.py): the Caretaker's nail gun
and the IT Guy's disk drive, whose floppies explode (shared/attacks.py)."""

import math
from dataclasses import replace

import numpy as np
import pytest

from ok_doomer.client.animation import Crashes, crashed, enemy_pose
from ok_doomer.client.config import RenderConfig
from ok_doomer.client.hud import BOSS_BAR_WIDTH, BOSS_FREEZE, draw_boss_bar
from ok_doomer.client.local import LocalSession
from ok_doomer.client.palette import CRASH_GREEN, GREEN
from ok_doomer.client.pixelart import ART_SIZE
from ok_doomer.client.render import Camera, Renderer
from ok_doomer.client.session import BLAST_SECONDS, Blast, blast_sprites
from ok_doomer.client.sounds import SOUNDS
from ok_doomer.client.sprites import (
    BLAST_MIDDLE,
    ENEMY_ART,
    HELD_SPRITES,
    SPARK_FRAMES,
    SPRITES,
    spark_name,
)
from ok_doomer.client.standin import in_flight
from ok_doomer.client.viewmodel import bake_held, muzzle
from ok_doomer.shared.ai import think
from ok_doomer.shared.attacks import resolve_attacks
from ok_doomer.shared.brains import BOSS_CRASH, CRASH_IMMUNE, crash_ticks
from ok_doomer.shared.building import floor_map_text
from ok_doomer.shared.events import EnemyHurt, EnemyStunned, Event, Exploded, Fired, Hurt
from ok_doomer.shared.mapfile import GameMap, parse_map
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.projectiles import scatter
from ok_doomer.shared.roles import equip, loadout, may_take, may_use, role_of
from ok_doomer.shared.sim import step
from ok_doomer.shared.spawn import arrive_on_floor, spawn_player
from ok_doomer.shared.weapons import (
    AMMO_MAX,
    AMMO_PICKUPS,
    DISK_DRIVE,
    NAIL_GUN,
    STAPLE_GUN,
    WEAPONS,
    held,
)
from ok_doomer.shared.world import World, drain_events, new_world

HEAVY = ("nail_gun", "disk_drive")
ROOM = """
[walls]
################
#..............#
#..............#
#..............#
#......#.......#
################

[things]
coop_start 1.5 2.5 0
exit 14.5 4.5 0
dm_spawn 1.5 2.5 0
dm_spawn 1.5 1.5 0
dm_spawn 1.5 3.5 0
dm_spawn 1.5 4.5 0
"""


def _world(things: str = "", mode: str = "coop", room: str = ROOM) -> tuple[World, PlayerState]:
    world = new_world(parse_map(room + things), mode, seed=1)
    ann = spawn_player(world, 1, "ann")
    ann.x, ann.y, ann.angle = 1.5, 2.5, 0.0
    drain_events(world)
    return world, ann


def _arm(player: PlayerState, weapon: str, ammo: int = 20) -> None:
    player.weapons, player.weapon, player.ready_at = f"fists,{weapon}", weapon, 0
    player.ammo = {WEAPONS[weapon].ammo: ammo}


def _play(world: World, ticks: int, fire: int = 0, walk: float = 0.0) -> list[Event]:
    """`ticks` of the server's, player 1 holding fire for the first `fire`."""
    out: list[Event] = []
    for i in range(ticks):
        me = world.players[1]
        go = PlayerInput(forward=walk, angle=me.angle, pitch=me.pitch, fire=i < fire)
        others = {p: PlayerInput(angle=world.players[p].angle) for p in world.players if p != 1}
        step(world, {1: go, **others})
        resolve_attacks(world)
        out += drain_events(world)
    return out


def _bystander(world: World, pid: int, x: float, y: float) -> PlayerState:
    p = spawn_player(world, pid, f"p{pid}")
    p.x, p.y, p.health = x, y, 100
    drain_events(world)
    return p


# -- whose they are -----------------------------------------------------------------


def test_each_class_has_its_own_heavy_weapon_and_ammo() -> None:
    assert role_of("nail_gun") == "caretaker" and role_of("disk_drive") == "it_guy"
    assert may_take("caretaker", "nail_gun") and not may_take("it_guy", "nail_gun")
    assert may_use("caretaker", "nails") and not may_use("caretaker", "floppies")
    assert may_use("it_guy", "floppies") and not may_use("it_guy", "nails")
    assert not may_use("", "nails") and may_use("", "staples")  # the Newb


def test_another_classs_ammo_is_left_for_them_in_the_campaign() -> None:
    boxes = "nails 3.5 2.5 0\nfloppies 3.5 2.6 0\n"
    world, ann = _world(boxes)
    ann.role = "it_guy"
    _play(world, 60, walk=1.0)
    assert ann.ammo == {"floppies": AMMO_PICKUPS["floppies"][1]}
    assert [p.type for p in world.pickups if p.had] == ["floppies"]  # (one there for each IT Guy)
    world, ann = _world(boxes, "deathmatch")  # classless: anyone's
    _play(world, 60, walk=1.0)
    assert set(ann.ammo) == {"nails", "floppies"}


def test_taking_one_makes_the_newb_its_class() -> None:
    world, ann = _world("nail_gun 3.5 2.5 0\n")
    _play(world, 60, walk=1.0)
    assert ann.role == "caretaker" and ann.weapon == "nail_gun"
    assert ann.ammo == {"nails": NAIL_GUN.given}


def test_starting_over_you_have_your_melee_not_your_heavy() -> None:
    ann = PlayerState(1, "ann", 0.0, 0.0, 0.0, role="caretaker")
    _arm(ann, "nail_gun")
    equip(ann)
    assert held(ann.weapons) == ["mop", "fists"] and ann.weapon == "mop" and ann.ammo == {}


def test_up_the_lift_you_keep_every_weapon_and_its_ammo_dead_or_not() -> None:
    world, ann = _world()
    ann.role, ann.weapon = "it_guy", "disk_drive"
    ann.weapons = "keyboard,fists,staple_gun,disk_drive"
    ann.ammo = {"staples": 40, "floppies": 7}
    up = arrive_on_floor(world, floor_map_text("1")).players[1]
    assert up.weapons == ann.weapons
    assert up.weapon == "disk_drive" and up.ammo == {"staples": 40, "floppies": 7}
    ann.respawn_at, ann.health = world.tick + 60, 0  # dead as the lift arrives: back, there
    up = arrive_on_floor(world, floor_map_text("1")).players[1]
    assert up.weapons == ann.weapons and up.ammo == {"staples": 30, "floppies": 6}
    assert not up.dead and up.health == 80


@pytest.mark.parametrize(("role", "weapon"), [("caretaker", "nail_gun"), ("it_guy", "disk_drive")])
def test_the_test_loadout_has_it_full_and_only_ammo_you_can_fire(role: str, weapon: str) -> None:
    ann = PlayerState(1, "ann", 0.0, 0.0, 0.0)
    loadout(ann, role)
    ammo = WEAPONS[weapon].ammo
    assert weapon in held(ann.weapons)
    assert ann.ammo == {"staples": AMMO_MAX["staples"], ammo: AMMO_MAX[ammo]}


# -- the nail gun -------------------------------------------------------------------


def test_the_nail_gun_fires_ten_a_second_while_held() -> None:
    world, ann = _world()
    _arm(ann, "nail_gun", 50)
    fired = [e for e in _play(world, 60, fire=60) if isinstance(e, Fired)]
    assert len(fired) == 10 and ann.ammo["nails"] == 40


def test_six_nails_put_down_a_drone_and_make_no_blast() -> None:
    world, ann = _world("drone 3.5 2.5 180\n")
    _arm(ann, "nail_gun")
    events = _play(world, 60, fire=31)  # six shots
    assert world.enemies[0].dead
    assert sum(isinstance(e, EnemyHurt) for e in events) == 6
    assert not any(isinstance(e, Exploded) for e in events)


def test_nails_scatter_within_their_spread_and_staples_dont() -> None:
    off = [scatter(NAIL_GUN, 1, left, 1.0) - 1.0 for left in range(200)]
    most = math.radians(NAIL_GUN.spread)
    assert all(abs(a) <= most for a in off)
    assert min(off) < -0.7 * most and max(off) > 0.7 * most  # nearly all of it used
    assert abs(sum(off) / len(off)) < 0.15 * most  # and not to one side
    assert scatter(STAPLE_GUN, 1, 7, 1.0) == 1.0


@pytest.mark.parametrize("late", [0, 9])
def test_the_nails_you_see_go_where_the_servers_do(late: int) -> None:
    """Through the session, as the game loop does it, the server's news
    reaching the client `late` ticks after: every nail drawn on the click
    flies the way the server's did."""
    session = LocalSession(floor_map_text("G"), "ann")
    me = session.player
    me.role, me.weapons, me.weapon, me.ammo = "caretaker", "mop,nail_gun", "nail_gun", {"nails": 60}
    session.update(1 / 60, PlayerInput())
    drawn: list[float] = []
    real: dict[int, float] = {}
    ammo = [60] * (late + 1)
    fired = 0
    seen = session.you()
    assert seen is not None
    for _ in range(60):
        session.update(1 / 60, PlayerInput(fire=True))
        ammo.append(me.ammo["nails"])
        for shot in session.world.projectiles:
            real.setdefault(shot.id, math.atan2(shot.vy, shot.vx))
        while fired < len(real):  # the click's shot, by what the client's heard so far
            fired += 1
            known = ammo[-1 - late]
            seen.ammo["nails"] = known
            unconfirmed = fired - (60 - known)
            session.standins.flying.clear()
            muzzle_at = muzzle("nail_gun", 0.0)
            assert muzzle_at is not None
            session.shoot(session.camera(0.0, 0.0), muzzle_at, unconfirmed)
            shot = session.standins.flying[0].shot
            drawn.append(math.atan2(shot.vy, shot.vx))
    assert len(drawn) >= 9 and drawn == pytest.approx(list(real.values()), abs=1e-3)
    assert len({round(a, 3) for a in drawn}) > 5


# -- floppies -----------------------------------------------------------------------


def test_a_floppy_blows_up_on_a_wall_on_the_near_side() -> None:
    world, ann = _world()
    _arm(ann, "disk_drive")
    blasts = [e for e in _play(world, 120, fire=1) if isinstance(e, Exploded)]
    assert len(blasts) == 1 and not world.projectiles
    b = blasts[0]
    assert (b.player_id, b.weapon) == (1, "disk_drive") and 14.7 < b.x < 14.96


def test_a_blast_hurts_everyone_near_less_the_further_out() -> None:
    world, ann = _world(
        "drone 8.5 2.5 180\ndrone 8.5 3.4 180\ndrone 8.5 1.1 180\ndrone 12.5 2.5 0\n"
    )
    _arm(ann, "disk_drive")
    events = _play(world, 90, fire=1)
    lost = {e.enemy_id: e.amount for e in events if isinstance(e, EnemyHurt)}
    struck, near, further, far = (e.id for e in world.enemies)
    assert lost[struck] == DISK_DRIVE.damage  # its hit, not the splash on top
    assert DISK_DRIVE.splash > lost[near] > lost[further] > 0
    assert far not in lost


def test_a_wall_shields_you_from_a_blast() -> None:
    world, ann = _world(mode="deathmatch")  # the wall's at (7, 4)
    _arm(ann, "disk_drive")
    ann.x, ann.y = 3.5, 4.5
    behind = _bystander(world, 2, 8.3, 4.5)  # 1.35 cells from the blast, but behind it
    beside = _bystander(world, 3, 6.6, 3.4)
    _play(world, 60, fire=1)
    assert behind.health == 100 and beside.health < 100


def test_your_own_burst_never_hurts_you_nor_your_team_mates() -> None:
    for mode, hurt in (("coop", []), ("deathmatch", [2])):
        world, ann = _world(mode=mode)
        _arm(ann, "disk_drive")
        ann.x = 13.7  # close to the east wall
        _bystander(world, 2, 13.7, 3.5)
        hurts = [e for e in _play(world, 30, fire=1) if isinstance(e, Hurt)]
        assert [e.player_id for e in hurts] == hurt


def test_berserk_doubles_the_hit_and_the_splash() -> None:
    totals = []
    for boosting in (False, True):
        world, ann = _world("sales_manager 8.5 1.8 180\nsales_manager 8.5 3.6 180\n")
        _arm(ann, "disk_drive")
        ann.role, ann.boosting, ann.charge = "it_guy", boosting, 200
        ann.y = 1.8
        events = _play(world, 60, fire=1)
        totals.append([e.amount for e in events if isinstance(e, EnemyHurt)])
    (hit, splash), (hit2, splash2) = totals
    assert hit == DISK_DRIVE.damage and hit2 == 2 * hit
    assert splash > 0 and abs(splash2 - 2 * splash) <= 1


# -- crashing (WeaponType.stun) -------------------------------------------------------


def _burst_on(things: str, *ticks: int, until: int) -> tuple[World, list[str]]:
    """A burst reaching world.enemies[0] at each of `ticks`; its goal, tick by tick."""
    world, _ = _world(things)
    enemy, goals = world.enemies[0], []
    for i in range(until):
        step(world, {1: PlayerInput()})
        if i in ticks:
            stunned = EnemyStunned(world.tick, enemy.id, enemy.type, 1, DISK_DRIVE.stun)
            world.events.append(stunned)
        think(world, world.events)
        drain_events(world)
        goals.append(enemy.goal)
    return world, goals


def test_a_burst_freezes_who_it_hits_and_those_beside_them_not_those_beyond() -> None:
    world, ann = _world("manager 8.5 2.5 180\nmanager 8.5 3.8 180\nmanager 13.5 2.5 180\n")
    _arm(ann, "disk_drive")
    for i in range(60):
        step(world, {1: PlayerInput(fire=i == 0)})
        resolve_attacks(world)
        think(world, world.events)
        drain_events(world)
    assert [e.goal == "crashed" for e in world.enemies] == [True, True, False]
    where = [(e.x, e.y) for e in world.enemies[:2]]
    for _ in range(20):
        step(world, {1: PlayerInput()})
        think(world, world.events)
    assert all(math.dist(a, (e.x, e.y)) < 0.05 for a, e in zip(where, world.enemies, strict=False))


def test_it_comes_round_and_cant_be_frozen_again_at_once() -> None:
    frozen = round(DISK_DRIVE.stun * 60)
    _, goals = _burst_on("drone 5.5 2.5 180\n", 10, 40, 10 + frozen + 20, until=400)
    assert goals.count("crashed") == frozen  # the later bursts added nothing
    later = 10 + frozen + round(CRASH_IMMUNE * 60) + 5
    _, goals = _burst_on("drone 5.5 2.5 180\n", 10, later, until=400)
    assert goals.count("crashed") == 2 * frozen


def test_a_drones_swing_is_broken_off_by_a_crash() -> None:
    world, goals = _burst_on("drone 2.3 2.5 180\n", until=120)
    assert "attack" in goals
    at = goals.index("attack") + 3
    world, goals = _burst_on("drone 2.3 2.5 180\n", at, until=at + 10)
    assert goals[-1] == "crashed" and world.enemies[0].swing_at == -1


def test_a_boss_crashes_for_less_and_not_in_a_charge() -> None:
    _, goals = _burst_on("sales_manager 8.5 2.5 0\n", 5, until=200)  # not seen her yet
    assert goals.count("crashed") == round(DISK_DRIVE.stun * BOSS_CRASH * 60)
    world, _ = _world("sales_manager 8.5 2.5 180\n")
    boss = world.enemies[0]
    boss.attack, boss.swing_at = next(a for a in boss.kind.attacks if "charge" in a), world.tick
    world.events.append(EnemyStunned(world.tick, boss.id, boss.type, 1, DISK_DRIVE.stun))
    think(world, world.events)
    assert boss.goal != "crashed"


@pytest.mark.parametrize("who", ["drone", "sales_manager"])
def test_the_client_knows_when_it_can_be_frozen_again(who: str) -> None:
    """Bursts every tick: each freeze starts on the very tick the client,
    told nothing but goals and bursts, says it can (`Crashes`)."""
    world, _ = _world(f"{who} 12.5 2.5 0\n")
    enemy, crashes = world.enemies[0], Crashes()
    greens, starts, ready_at, was = [], [], [], False
    for _ in range(900):
        step(world, {1: PlayerInput()})
        world.events.append(EnemyStunned(world.tick, enemy.id, who, 1, DISK_DRIVE.stun))
        think(world, world.events)
        now = enemy.goal == "crashed"
        if crashes.recharge(enemy, world.tick) is None:
            ready_at.append(world.tick)
        crashes.take(world, drain_events(world))
        if now and not was:
            starts.append(world.tick)
        was = now
        greens.append(crashes.green(enemy, world.tick, 60))
        assert crashes.immune(enemy, world.tick) == (not now)
    assert len(starts) >= 2 and starts == ready_at
    frozen, _ = crash_ticks(enemy.kind, DISK_DRIVE.stun, 60)
    first = greens[:frozen]
    assert all(first[: frozen - 30]) and set(first[frozen - 30 :]) == {True, False}
    enemy.dead_at = world.tick
    crashes.take(world, [])
    assert not crashes.immune(enemy, world.tick) and crashes.recharge(enemy, world.tick) is None


def test_frozen_when_you_joined_its_green_without_a_countdown() -> None:
    world, _ = _world("drone 5.5 2.5 180\n")
    world.enemies[0].goal, crashes = "crashed", Crashes()
    crashes.take(world, [])
    assert crashes.green(world.enemies[0], world.tick, 60)
    world.enemies[0].goal = "chase"
    crashes.take(world, [])
    assert not crashes.immune(world.enemies[0], world.tick)


def test_the_boss_bar_has_a_green_strip_only_while_it_cant_be_frozen() -> None:
    world, _ = _world("sales_manager 8.5 2.5 180\n")
    lit = []
    for recharge in (None, 0.0, 0.5, 1.0):
        pixels = np.zeros((320, 200), np.uint8)
        draw_boss_bar(pixels, world.enemies[0], 1, recharge)
        lit.append(int((pixels == BOSS_FREEZE).sum()))
    assert lit == [0, 0, BOSS_BAR_WIDTH // 2, BOSS_BAR_WIDTH]


def test_a_crashed_enemy_is_drawn_frozen_and_green() -> None:
    world, _ = _world("drone 5.5 2.5 180\nsales_manager 8.5 2.5 180\n")
    for enemy in world.enemies:
        enemy.goal = "crashed"
        art = ENEMY_ART[enemy.type]
        assert crashed(enemy)
        assert enemy_pose(enemy, 100, 60, gait=0.5) == (art.dazed or art.pain)
        enemy.dead_at = 100
        assert not crashed(enemy)
    assert all(int(i) >> 4 == GREEN for i in CRASH_GREEN)


def test_a_block_takes_its_share_of_a_floppy_not_all_of_it() -> None:
    world, ann = _world(mode="deathmatch")
    _arm(ann, "disk_drive")
    bob = _bystander(world, 2, 6.5, 2.5)
    bob.angle, bob.weapons, bob.weapon = math.pi, "keyboard,fists", "keyboard"
    guard = PlayerInput(angle=math.pi, alt=True)
    for i in range(40):
        step(world, {1: PlayerInput(fire=i == 0), 2: guard})
        resolve_attacks(world)
    assert 100 - bob.health == DISK_DRIVE.damage - round(DISK_DRIVE.damage * 0.7)


def test_enemies_hear_the_blast_where_it_went_off() -> None:
    world, ann = _world("drone 11.5 1.5 0\n")  # facing away; out of the blast
    _arm(ann, "disk_drive")
    x, y = 14.0, 3.5
    world.events.append(Exploded(world.tick, 1, "disk_drive", x, y, 0.5))
    think(world, world.events)
    known = world.minds[world.enemies[0].id].knows[1]
    assert (known.x, known.y, known.sense) == (x, y, "sound")


def test_one_hurt_by_the_blast_knows_who_did_it() -> None:
    world, ann = _world("drone 11.5 1.5 0\n")
    drone = world.enemies[0]
    world.events += [
        EnemyHurt(world.tick, drone.id, "drone", 5, 1, 25, 5.0),
        Exploded(world.tick, 1, "disk_drive", 11.0, 1.5, 0.5),
    ]
    think(world, world.events)
    known = world.minds[drone.id].knows[1]
    assert (known.x, known.y, known.sense) == (ann.x, ann.y, "pain")


# -- what you see and hear ----------------------------------------------------------


def test_they_have_everything_drawn_and_heard() -> None:
    frames = bake_held()
    for name in HEAVY:
        ammo = WEAPONS[name].ammo
        assert HELD_SPRITES[name] in SPRITES
        assert len(frames[name]) > 1 and muzzle(name, 0.0) is not None
        assert {f"fire_{name}", f"hit_{name}", f"pickup_{ammo}"} <= SOUNDS.keys()
        assert in_flight(name, 1.0, 1.0, 0.5, 0.0, 0.1).name in SPRITES
    assert "blast" in SOUNDS
    assert all(spark_name(k) in SPRITES for k in range(SPARK_FRAMES + 1))


def test_a_burst_is_drawn_from_flash_to_last_pixels_then_gone() -> None:
    world, _ = _world()
    blast = Blast(5.0, 2.5, 0.05, began=10.0)
    names = []
    for i in range(20):
        now = 10.0 + BLAST_SECONDS * i / 20
        assert not blast.gone(now)
        (sprite,) = blast_sprites(world, [blast], now)
        assert sprite.name in SPRITES
        assert sprite.z + BLAST_MIDDLE / ART_SIZE == pytest.approx(blast.z)  # where it went off
        names.append(sprite.name)
    assert len(set(names)) == 7 and blast.gone(10.01 + BLAST_SECONDS)


PILLAR = """
[walls]
############
#..........#
#..........#
#....##....#
#....##....#
#..........#
#..........#
############

[things]
coop_start 1.5 1.5 0
exit 10.5 6.5 0
dm_spawn 9.5 6.5 0
dm_spawn 9.5 5.5 0
dm_spawn 9.5 4.5 0
dm_spawn 9.5 3.5 0
"""


@pytest.mark.parametrize(
    ("eye", "burst", "least", "most"),
    [
        ((1.5, 1.4, 0.0), (4.5, 1.05, 0.55), 0.97, 1.0),  # beside a wall, at a slant
        ((9.5, 2.0, -0.6), (10.95, 1.05, 0.5), 0.97, 1.0),  # in a corner of the room
        ((2.5, 1.7, 0.0), (4.5, 1.8, 0.02), 0.97, 1.0),  # on the floor
        ((2.5, 1.7, 0.0), (4.5, 1.8, 0.98), 0.97, 1.0),  # on the ceiling
        ((3.4, 3.2, 0.0), (7.05, 3.2, 0.5), 0.0, 0.0),  # against the pillar's far side
        ((3.5, 2.5, 0.45), (7.05, 3.6, 0.5), 0.0, 0.1),  # and past its corner
    ],
)
def test_a_burst_is_whole_beside_a_wall_and_hidden_behind_one(
    eye: tuple[float, float, float],
    burst: tuple[float, float, float],
    least: float,
    most: float,
) -> None:
    world, _ = _world(room=PILLAR)
    renderer = Renderer(RenderConfig())
    sprites = blast_sprites(world, [Blast(*burst, began=0.0)], 0.1)
    camera = Camera(*eye)

    def drawn(game_map: GameMap) -> int:
        renderer.render_indices(game_map, camera, sprites)
        return sum(seen.pixels for seen in renderer.seen.values())

    row = "#" + "." * 10 + "#"
    bare = PILLAR.replace("#....##....#", row)
    clear = [replace(s, z=s.z + 0.5 - burst[2], against=()) for s in sprites]
    # In the open, mid-room: the most of it there is to see at that distance.
    away = math.dist(eye[:2], burst[:2]) * math.cos(
        math.atan2(burst[1] - eye[1], burst[0] - eye[0]) - eye[2]
    )
    renderer.render_indices(
        parse_map(bare), Camera(1.5, 4.0, 0.0), [replace(clear[0], x=1.5 + away, y=4.0)]
    )
    whole = sum(seen.pixels for seen in renderer.seen.values())
    assert least <= drawn(world.map) / whole <= most + 0.03


def test_both_wait_where_you_step_out_on_floor_1_and_not_before() -> None:
    ground, first = (parse_map(floor_map_text(f)) for f in ("G", "1"))
    start = first.things_of_type("coop_start")[0]
    for name in HEAVY:
        assert not ground.things_of_type(name)
        assert not ground.things_of_type(WEAPONS[name].ammo)
        (it,) = first.things_of_type(name)
        assert 1.0 < math.dist((start.x, start.y), (it.x, it.y)) < 5.0
    nail, drive = (first.things_of_type(name)[0] for name in HEAVY)
    assert math.dist((nail.x, nail.y), (drive.x, drive.y)) > 2.0
