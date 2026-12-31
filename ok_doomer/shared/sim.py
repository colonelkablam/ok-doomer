"""The simulation step. Deterministic: no clocks, sockets, files or global random.

Single-player, the server, and (later) client prediction all call `step`.

Vertical movement: the player has a feet height `z`. Each tick, horizontal
movement goes first, with a height-aware collision test (a cell blocks you if
its floor is above your feet plus the step height, or its ceiling leaves no
room for your body). Then gravity: you stand on the highest floor under your
collision box, climb small rises automatically (stairs), fall off edges,
and bump your head on ceilings.
"""

import math
from collections.abc import Iterable, Mapping

from ok_doomer.shared.building import START_FLOOR, next_floor
from ok_doomer.shared.collision import (
    Obstacle,
    ThinWall,
    move_box,
    obstacle_support,
    obstacles_in_the_way,
)
from ok_doomer.shared.config import MovementConfig, SimConfig
from ok_doomer.shared.cubicles import (
    cubicle_door_in_reach,
    cubicle_door_leaves,
    cubicle_door_walls,
    update_cubicle_doors,
    use_cubicle_door,
)
from ok_doomer.shared.dispensers import dispense, dispenser_in_reach
from ok_doomer.shared.doors import LIFT, door_walls, try_use, update_doors
from ok_doomer.shared.events import (
    CubicleDoorUsed,
    Dispensed,
    DoorLocked,
    DoorToggled,
    Fired,
    LevelComplete,
    LiftCalled,
    LiftDeparting,
    LiftNoPower,
    LiftWaiting,
    PassPickedUp,
    Refreshed,
    RummageStarted,
    Shoved,
    SwitchThrown,
    WeaponPickedUp,
)
from ok_doomer.shared.mapfile import RAIL_HEIGHT, RAILING_WALL_TYPE, GameMap
from ok_doomer.shared.modes import GAME_MODES
from ok_doomer.shared.pickups import CONTRACT, METER_MAX, Pickup, take_pickups
from ok_doomer.shared.player import PlayerInput, PlayerState
from ok_doomer.shared.roles import NEWB, become, class_ammo, max_health, may_take, may_use, role_of
from ok_doomer.shared.roles import speed as class_speed
from ok_doomer.shared.rounding import kept
from ok_doomer.shared.runs import gain_lives, in_run
from ok_doomer.shared.screens import SCREEN_HALF, screens_at_height
from ok_doomer.shared.specials import boost, hold_ticks
from ok_doomer.shared.switches import POWER, try_switch
from ok_doomer.shared.things import CUBICLE_WIDTH
from ok_doomer.shared.tokens import upgrade
from ok_doomer.shared.weapons import (
    AMMO_MAX,
    AMMO_PICKUPS,
    GUARD_PACE,
    SWITCH_SECONDS,
    WEAPONS,
    at_level,
    held,
    holding,
    in_hand,
    in_slot,
)
from ok_doomer.shared.world import World

TAU = math.tau
TELL_AGAIN = 5.0  # seconds between saying who the lift's waiting for
RIDE_SECONDS = 2.5  # the lift ride up a floor, doors shut
PICKUP_RETURN_SECONDS = 30.0  # deathmatch: a taken ammo box or coffee is back this long after
_EPS = 1e-9


DEAD_EYE_HEIGHT = 0.08  # walls: the view from the floor


def step(world: World, inputs: Mapping[int, PlayerInput]) -> None:
    """Advance the world by one fixed tick. Players without input stand still
    (but still fall)."""
    _return_pickups(world)
    for player_id, player in world.players.items():
        apply_input(world, player, inputs.get(player_id) or idle_input(player))
    positions = [(p.x, p.y) for p in world.players.values()]
    power = POWER in world.flags
    playing = world.over_until < 0  # (the lift stops too, the run lost)
    if playing and world.ride < 0.0 and power and positions and _ready_to_ride(world, positions):
        waiting = _classless(world)
        if not waiting:
            world.ride = 0.0
            world.events.append(LiftDeparting(world.tick))
        elif world.tick >= world.tell_waiting:
            world.tell_waiting = world.tick + round(TELL_AGAIN * world.config.tick_rate)
            world.events.append(LiftWaiting(world.tick, waiting))
    # Doors open for (sliding) and don't shut on enemies either.
    bodies = positions + [(e.x, e.y) for e in world.enemies if not e.dead]
    update_doors(
        world.doors,
        bodies,
        world.config.movement.radius,
        world.config.dt,
        world.passes,
        power,
        departing=world.ride >= 0.0,
    )
    update_cubicle_doors(world.cubicle_doors, world.config.dt, bodies, world.config.movement.radius)
    if playing and world.ride >= 0.0 and not world.complete:
        _ride(world, positions)
    world.tick += 1


def _ride(world: World, positions: list[tuple[float, float]]) -> None:
    """The ride up: the occupied cars climb a floor over RIDE_SECONDS (their
    indicators count), then the floor's done."""
    world.ride = kept(world.ride + world.config.dt)
    occupied = {(math.floor(x), math.floor(y)) for x, y in positions}
    for door in world.doors:
        if door.kind == LIFT and door.car in occupied:
            door.car_floor = kept(door.here + min(1.0, world.ride / RIDE_SECONDS))
    if world.ride >= RIDE_SECONDS:
        world.complete = True
        world.events.append(LevelComplete(world.tick, next_floor(world.map.storey)))


def apply_input(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """One tick of a player's input: look, use, walk and jump, pick up,
    switch weapon and fire. The dead do nothing (shared/combat.py), nor
    does anyone between deathmatch rounds, or runs (they look round, that's all)."""
    if player.dead:
        return
    if world.over_until >= 0:
        _steer(world, player, player_input)
        return
    _steer(world, player, player_input)
    _use(world, player, player_input)
    _walk(world, player, player_input)
    _pick_up(world, player)
    boost(world, player, player_input)
    upgrade(world, player, player_input)
    _alt(world, player, player_input)
    _arm(world, player, player_input)


def predict_move(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """What the input does to the player's own movement alone: look, walk,
    jump, fall. Nothing in the world changes (no use, no pickups): a client
    predicting itself, which the server then confirms or corrects."""
    if player.dead:
        return
    _steer(world, player, player_input)
    if world.over_until >= 0:
        return
    _walk(world, player, player_input)


def _steer(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    # The view as the simulation keeps it (shared/rounding.py): short on the wire.
    angle = kept(player_input.angle % TAU)
    player.angle = 0.0 if angle >= TAU else angle  # (6.28319 rounds to 6.2832, past tau)
    player.pitch = kept(player_input.pitch)
    _update_crouch(world.map, player, player_input.crouch, world.config.movement)


def _use(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    _rummage(world, player, player_input)
    if player_input.use and not player.use_held:  # a press, not a hold
        thrown = try_switch(world.switches, player.x, player.y, player.angle)
        power = POWER in world.flags
        role = player.role if GAME_MODES[world.mode].classes else None
        tap = (
            None
            if thrown
            else dispenser_in_reach(world.dispensers, player.x, player.y, player.angle, role)
        )
        if tap is not None:
            meter = tap.kind.meter
            before = _meter(player, meter)
            dead = tap.kind.needs_power and not power
            full = before >= _cap(player, meter)
            if tap.kind.hold and not dead and not full and tap.left_for(player.id) > 0:
                if not player.boosting:  # no charging while it drains
                    player.rummaging, player.rummage_at = tap.id, world.tick
                    world.events.append(RummageStarted(world.tick, player.id, tap.type))
            else:
                _dispense(world, player, tap.id, dead)
        cubicle = (
            None
            if thrown or tap
            else cubicle_door_in_reach(world.cubicle_doors, player.x, player.y, player.angle)
        )
        if cubicle is not None:
            moved = use_cubicle_door(cubicle)
            world.events.append(
                CubicleDoorUsed(world.tick, cubicle.id, player.id, cubicle.opening, not moved)
            )
        used = (
            None
            if thrown or tap or cubicle
            else try_use(world.doors, player.x, player.y, player.angle, world.passes, power)
        )
        if thrown is not None:
            world.flags.add(thrown.flag)
            world.events.append(SwitchThrown(world.tick, thrown.id, player.id, thrown.flag))
        if used is not None:
            door, allowed = used
            if allowed and door.kind == LIFT and door.called:
                world.events.append(LiftCalled(world.tick, door.id, player.id))
            elif allowed:
                world.events.append(DoorToggled(world.tick, door.id, player.id, door.opening))
            elif door.lock is not None and door.lock not in world.passes:
                world.events.append(DoorLocked(world.tick, door.id, player.id, door.lock))
            elif door.kind == LIFT:
                world.events.append(LiftNoPower(world.tick, door.id, player.id))
    player.use_held = player_input.use


def _walk(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    move = world.config.movement
    dt = world.config.dt
    forward = _clamp(player_input.forward)
    strafe = _clamp(player_input.strafe)
    length = math.hypot(forward, strafe)
    if length > 1.0:  # diagonal movement isn't faster
        forward, strafe = forward / length, strafe / length
    if length > 0.0:
        cos_a, sin_a = math.cos(player.angle), math.sin(player.angle)
        # Facing (cos, sin); right of that is (-sin, cos) because y points down.
        vx = forward * cos_a - strafe * sin_a
        vy = forward * sin_a + strafe * cos_a
        speed = move.walk_speed * (move.crouch_speed_factor if player.crouching else 1.0)
        speed *= class_speed(player.role)  # the Caretaker slower, the IT Guy quicker
        speed *= GUARD_PACE if player.guarding else 1.0
        distance = speed * dt
        move_player(world, player, vx * distance, vy * distance)

    if player_input.jump and player.on_ground:
        player.z_velocity = move.jump_speed(world.config.dt)
        player.on_ground = False
    _apply_gravity(world.map, player, move, dt, all_obstacles(world))
    # Kept short (shared/rounding.py): here, so the server and a client's
    # prediction round alike and agree to the last digit.
    player.x, player.y = kept(player.x), kept(player.y)
    player.z, player.z_velocity = kept(player.z), kept(player.z_velocity)


def _arm(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """Switch to the weapon in the slot pressed (if held: it takes
    SWITCH_SECONDS to be ready), and fire the one in hand while the button's
    held, once each cooldown: a Fired event, whose hits the server works out
    (shared/attacks.py)."""
    # A press, not a hold: held, key 1 would go mop, fists, mop... a tick.
    if player_input.weapon and player_input.weapon != player.weapon_held:
        name = in_slot(player.weapons, player_input.weapon, player.weapon)
        if name is not None and name != player.weapon:
            _take_in_hand(world, player, name)
    player.weapon_held = player_input.weapon
    # By name (quick swap): safe to ask for again each tick till it's there.
    if player_input.take != player.weapon and player_input.take in held(player.weapons):
        _take_in_hand(world, player, player_input.take)
    if player.guarding:
        return  # the keyboard's up: no attacking behind it
    if player_input.fire and player.weapon and world.tick >= player.ready_at:
        weapon = at_level(player.weapon, player.levels.get(player.weapon, 1))
        if weapon.ammo and player.ammo.get(weapon.ammo, 0) < weapon.per_use:
            _out_of_ammo(world, player)
            return
        if weapon.ammo:
            player.ammo[weapon.ammo] -= weapon.per_use
        player.ready_at = world.tick + max(1, round(weapon.cooldown * world.config.tick_rate))
        world.events.append(Fired(world.tick, player.id, player.weapon))


def _alt(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """Right-click with the weapon in hand (shared/weapons.py, GUARD_ARC):
    held, a block; pressed, a shove (a Shoved event, worked out by the
    server: shared/attacks.py), once each `alt_cooldown`."""
    weapon = in_hand(player.weapon, player.levels)
    alt = weapon.alt if weapon is not None else ""
    player.guarding = alt == "block" and player_input.alt
    pressed = player_input.alt and not player.alt_held
    player.alt_held = player_input.alt
    if weapon is not None and alt == "shove" and pressed and world.tick >= player.alt_ready_at:
        rate = world.config.tick_rate
        player.alt_ready_at = world.tick + max(1, round(weapon.alt_cooldown * rate))
        world.events.append(Shoved(world.tick, player.id, player.weapon))


def _out_of_ammo(world: World, player: PlayerState) -> None:
    """Fire with nothing to fire: to the best weapon that needs no ammo (the
    mop, else your fists), if you hold one; else nothing."""
    spare = min(
        (n for n in held(player.weapons) if not WEAPONS[n].ammo),
        key=lambda n: -WEAPONS[n].rank,
        default=None,
    )
    if spare is not None and spare != player.weapon:
        _take_in_hand(world, player, spare)


def _take_in_hand(world: World, player: PlayerState, name: str) -> None:
    player.weapon = name
    switch = round(SWITCH_SECONDS * world.config.tick_rate)
    player.ready_at = max(player.ready_at, world.tick + switch)


def _pick_up(world: World, player: PlayerState) -> None:
    classes = GAME_MODES[world.mode].classes

    def wants(pickup: Pickup) -> bool:
        if pickup.weapon is not None:
            if classes and not may_take(player.role, pickup.weapon):
                return False  # another class's: it stays where it lies, for you
            return pickup.weapon not in held(player.weapons)
        if pickup.type in AMMO_PICKUPS:
            ammo = AMMO_PICKUPS[pickup.type][0]
            if classes and not may_use(player.role, ammo):
                return False  # another class's: left for them
            return player.id not in pickup.had and player.ammo.get(ammo, 0) < AMMO_MAX[ammo]
        if pickup.type == CONTRACT:
            return in_run(world)
        return all(_meter(player, m) < _cap(player, m) for m in pickup.effects)

    for pickup in take_pickups(world.pickups, player.x, player.y, player.z, wants):
        if pickup.weapon is not None:
            _gain(world, player, pickup.weapon)
            continue
        if pickup.type in AMMO_PICKUPS:
            ammo, amount = AMMO_PICKUPS[pickup.type]
            added = _add_ammo(player, ammo, amount)
            if classes and class_ammo(ammo):  # one there for each of the class
                pickup.taken = False
                pickup.had[player.id] = 1
            _comes_back(world, pickup)
            world.events.append(Refreshed(world.tick, player.id, pickup.type, ammo, added))
            continue
        if pickup.type == CONTRACT:
            gain_lives(world, player.id)
            continue
        colour = pickup.pass_colour
        if colour is not None and colour not in world.passes:
            world.passes.add(colour)
            world.events.append(PassPickedUp(world.tick, player.id, colour))
        if pickup.effects:  # coffee (a pass is the team's: gone for good)
            _comes_back(world, pickup)
        for meter, amount in pickup.effects.items():
            before = _meter(player, meter)
            after = min(_cap(player, meter), before + amount)
            setattr(player, meter, after)
            world.events.append(
                Refreshed(world.tick, player.id, pickup.type, meter, after - before)
            )


def _gain(world: World, player: PlayerState, name: str) -> None:
    """A weapon's theirs, with the ammo that comes with it, and in hand."""
    player.weapons = holding(player.weapons, name)
    _take_in_hand(world, player, name)
    weapon = WEAPONS[name]
    if weapon.ammo:
        _add_ammo(player, weapon.ammo, weapon.given)
    became = ""
    owner = role_of(name)
    if GAME_MODES[world.mode].classes and owner is not None and player.role == NEWB:
        become(player, owner)  # the mop: you're the Caretaker now
        became = owner
    world.events.append(WeaponPickedUp(world.tick, player.id, name, became))


def _comes_back(world: World, pickup: Pickup) -> None:
    """Taken: back PICKUP_RETURN_SECONDS from now (where pickups come back:
    `_return_pickups`)."""
    world.returns[pickup.id] = world.tick + round(PICKUP_RETURN_SECONDS * world.config.tick_rate)


def _add_ammo(player: PlayerState, ammo: str, amount: int) -> int:
    """Up to the most a player carries; what was added."""
    before = player.ammo.get(ammo, 0)
    player.ammo[ammo] = min(AMMO_MAX[ammo], before + amount)
    return player.ammo[ammo] - before


def _return_pickups(world: World) -> None:
    """In deathmatch, a taken ammo box or cup is back PICKUP_RETURN_SECONDS later
    (GAME.md, Pickups); in the campaign, gone is gone."""
    if not GAME_MODES[world.mode].pickups_return:
        return
    for pickup_id, back in list(world.returns.items()):
        if world.tick >= back:
            world.pickups[pickup_id].taken = False
            del world.returns[pickup_id]


def idle_input(player: PlayerState) -> PlayerInput:
    """A player with no input this tick stands still, still looking and
    crouching as they were (so a late packet doesn't snap the view level)."""
    return PlayerInput(angle=player.angle, pitch=player.pitch, crouch=player.crouching)


def move_player(world: World, player: PlayerState, dx: float, dy: float) -> None:
    """Move a player across the floor by (dx, dy), stopped by everything
    that stops them at their height: walls, steps too high, furniture, doors,
    cubicle screens (up on the desks) and balcony railings."""
    move = world.config.movement
    body = body_height(player, move)
    railed = on_railed_floor(world.map, player, move.radius)
    # Cubicle screens block you only while you're up on the desks.
    walls = [
        ThinWall(sc.axis, sc.at, sc.lo, sc.hi, SCREEN_HALF)
        for sc in screens_at_height(world.screens, player.z)
    ]
    # Only what's within reach of this move can stop it: on a floor of dozens
    # of desks and doors, checking the rest was most of the server's tick.
    reach = move.radius + max(abs(dx), abs(dy)) + _NEAR_MARGIN
    x, y = player.x, player.y
    walls += [
        wall
        for door in world.doors
        if abs(door.x - x) <= 0.5 + reach and abs(door.y - y) <= 0.5 + reach  # in its cell
        for wall in door_walls(door)
    ]
    walls += cubicle_door_walls(
        [d for d in world.cubicle_doors if _near(d.centre(), x, y, CUBICLE_WIDTH + reach)]
    )
    obstacles = obstacles_near(world, x, y, reach) + [
        ob
        for ob in enemy_bodies(world)
        if abs(ob.x - x) <= ob.half_x + reach and abs(ob.y - y) <= ob.half_y + reach
    ]
    player.x, player.y = move_box(
        world.map,
        player.x,
        player.y,
        dx,
        dy,
        move.radius,
        obstacles_in_the_way(obstacles, player.z, move.step_height),
        lambda cx, cy: (
            cell_blocks(world.map, cx, cy, player.z, body, move.step_height, player.x, player.y)
            or (railed and drops_away(world.map, cx, cy, player, move.step_height))
        ),
        walls,
    )


_NEAR_MARGIN = 0.01  # cells: slack on "within reach", so the filter is never the edge case


def _near(point: tuple[float, float], x: float, y: float, within: float) -> bool:
    return abs(point[0] - x) <= within and abs(point[1] - y) <= within


def _dispense(world: World, player: PlayerState, tap_id: int, dead: bool = False) -> None:
    """Use a dispenser: what it gives (if anything: `dead`, no power), and
    the Dispensed event that tells the player."""
    tap = world.dispensers[tap_id]
    meter = tap.kind.meter
    before = _meter(player, meter)
    amount = 0 if dead else dispense(tap, player.id, before, _cap(player, meter))
    setattr(player, meter, before + amount)
    left = tap.left_for(player.id)
    reason = "no power" if dead else "" if amount else "empty" if left == 0 else "full"
    world.events.append(Dispensed(world.tick, player.id, tap.type, meter, amount, left, reason))


def _rummage(world: World, player: PlayerState, player_input: PlayerInput) -> None:
    """Holding E at a charge source (shared/specials.py): done after its
    `hold`; broken off, nothing got, by letting go, moving, jumping or
    firing (or being hurt: shared/combat.py), or by the source being out
    of reach or out of power."""
    if player.rummaging < 0:
        return
    tap = world.dispensers[player.rummaging]
    in_reach = dispenser_in_reach([tap], player.x, player.y, player.angle, player.role)
    moved = player_input.forward or player_input.strafe or player_input.jump
    dead = tap.kind.needs_power and POWER not in world.flags
    if not player_input.use or moved or player_input.fire or in_reach is None or dead:
        player.rummaging = -1
    elif world.tick - player.rummage_at >= hold_ticks(world, tap.kind.hold):
        player.rummaging = -1
        _dispense(world, player, tap.id)


def _cap(player: PlayerState, meter: str) -> int:
    """The most of a meter a player can have: their class's health
    (shared/roles.py), the same coffee for all."""
    return max_health(player.role) if meter == "health" else METER_MAX[meter]


def _meter(player: PlayerState, meter: str) -> int:
    value: int = getattr(player, meter)
    return value


def _ready_to_ride(world: World, positions: list[tuple[float, float]]) -> bool:
    """Is every player in a lift car that's here, with its doors shut (and
    not just arrived), that the team may send (its pass, if it's locked)?"""
    ready = {
        door.car
        for door in world.doors
        if door.kind == LIFT
        and door.car_here
        and door.open == 0.0
        and not door.opening
        and door.arrive_in == 0.0
        and door.unlocked_by(world.passes)
    }
    return all((math.floor(x), math.floor(y)) in ready for x, y in positions)


def _classless(world: World) -> tuple[str, ...]:
    """Who the lift waits for on the start floor: with classes, whoever
    hasn't one yet (the user, 28 Dec 2026), if there are any to be had."""
    here = world.map.storey == START_FLOOR and GAME_MODES[world.mode].classes
    if not here or all(p.weapon is None or role_of(p.weapon) is None for p in world.pickups):
        return ()
    return tuple(p.name for p in world.players.values() if p.role == NEWB)


def body_height(player: PlayerState, move: MovementConfig) -> float:
    return move.crouch_height if player.crouching else move.height


def hit_span(player: PlayerState, config: SimConfig) -> tuple[float, float]:
    """What of a player a shot or a swing can hit: (bottom, top), heights
    above their feet, matching the pose they're drawn in (CombatConfig)."""
    combat = config.combat
    top = combat.crouch_hit_height if player.crouching else config.movement.height
    return (0.0 if player.on_ground else combat.air_hit_lift), top


def eye_height(player: PlayerState, move: MovementConfig) -> float:
    """Eye height above the feet, for the camera (and later, for aiming):
    on the floor, dead."""
    if player.dead:
        return DEAD_EYE_HEIGHT
    return move.crouch_eye_height if player.crouching else move.eye_height


def cell_blocks(
    game_map: GameMap,
    cx: int,
    cy: int,
    feet: float,
    body: float,
    step: float,
    x: float | None = None,
    y: float | None = None,
) -> bool:
    """Can't move into a cell whose floor is too high to step up onto, or whose
    ceiling is too low for your body once you're on its floor. The floor is
    measured at the point of the cell nearest (x, y), which matters on stairs:
    you step onto the low end, and can't climb on from the side halfway up."""
    if x is None or y is None:
        floor = game_map.floor_height(cx, cy)  # inf for full walls
    else:
        floor = game_map.floor_at(_clamp_to(x, cx), _clamp_to(y, cy))
    if floor > feet + step + _EPS:
        return True
    return game_map.ceiling_height(cx, cy) - max(floor, feet) < body - _EPS


def on_railed_floor(game_map: GameMap, player: PlayerState, radius: float) -> bool:
    """Standing on a balcony (below the top of its railing)? Then its railings
    stop you walking off any edge that drops away."""
    for cx, cy in _cells_under(player.x, player.y, radius):
        if game_map.wall_at(cx, cy) == RAILING_WALL_TYPE and game_map.is_low_block(cx, cy):
            top = game_map.floor_height(cx, cy)
            if top - _EPS <= player.z < top + RAIL_HEIGHT:
                return True
    return False


def drops_away(game_map: GameMap, cx: int, cy: int, player: PlayerState, step: float) -> bool:
    """Is the floor of cell (cx, cy), where you'd step into it, more than a step
    below your feet? (Stairs arriving at a balcony are level with it: fine.)"""
    floor = game_map.floor_at(_clamp_to(player.x, cx), _clamp_to(player.y, cy))
    return floor < player.z - step - _EPS


def support_height(game_map: GameMap, x: float, y: float, radius: float) -> float:
    """The highest floor under a collision box: what you're standing on. Sampled
    at the box's corners and centre (clamped into each cell under it), so a
    stair's slope is followed smoothly."""
    best = -math.inf
    points = [(x + sx * radius, y + sy * radius) for sx in (-1, 1) for sy in (-1, 1)]
    points.append((x, y))
    for cx, cy in _cells_under(x, y, radius):
        for px, py in points:
            best = max(best, game_map.floor_at(_clamp_to(px, cx), _clamp_to(py, cy)))
    return best


def _clamp_to(v: float, cell: int) -> float:
    """Clamp a coordinate into a cell (just inside its edges)."""
    return min(max(v, cell + _EPS), cell + 1 - _EPS)


def headroom(game_map: GameMap, x: float, y: float, radius: float) -> float:
    """The lowest ceiling over a collision box."""
    return min(game_map.ceiling_height(cx, cy) for cx, cy in _cells_under(x, y, radius))


def _cells_under(x: float, y: float, r: float) -> list[tuple[int, int]]:
    xs = range(math.floor(x - r + _EPS), math.ceil(x + r - _EPS))
    ys = range(math.floor(y - r + _EPS), math.ceil(y + r - _EPS))
    return [(cx, cy) for cx in xs for cy in ys]


def _update_crouch(
    game_map: GameMap, player: PlayerState, want: bool, move: MovementConfig
) -> None:
    if want:
        player.crouching = True
    elif player.crouching:
        # Only stand up if there's room above you.
        room = headroom(game_map, player.x, player.y, move.radius) - player.z
        player.crouching = room < move.height - _EPS


def door_panels(world: World) -> list[ThinWall]:
    """What of every doorway is shut (doors and cubicle doors), as thin
    walls: they stop a swing, a staple or a bot's sight as they stop you.
    Full height (a door's lintel is over it)."""
    walls = [wall for door in world.doors for wall in door_walls(door)]
    return walls + cubicle_door_walls(world.cubicle_doors)


def enemy_bodies(world: World) -> list[Obstacle]:
    """The living enemies, as what stops a player walking into them: a
    square of the body's radius, at any height (a player who jumped onto
    one's head would fall into it: the simulation has no standing on them)."""
    return [Obstacle.square(e.x, e.y, e.kind.radius) for e in world.enemies if not e.dead]


def all_obstacles(world: World) -> list[Obstacle]:
    """The furniture, and the leaves of open cubicle doors."""
    return [*world.obstacles, *cubicle_door_leaves(world.cubicle_doors)]


def obstacles_near(world: World, x: float, y: float, reach: float) -> list[Obstacle]:
    """all_obstacles' within `reach` of (x, y) on each axis (box to point), in
    the same order."""
    near = furniture_near(world, x, y, reach)
    near += [
        ob
        for ob in cubicle_door_leaves(world.cubicle_doors)
        if abs(ob.x - x) <= ob.half_x + reach and abs(ob.y - y) <= ob.half_y + reach
    ]
    return near


def furniture_near(world: World, x: float, y: float, reach: float) -> list[Obstacle]:
    """The furniture within `reach` of (x, y) on each axis (box to point), in
    its order in the world. Looked up by cell, not checked one by one: with a
    few dozen Drones moving, checking every desk for each was most of their
    thinking."""
    cells = world.obstacle_cells
    if cells is None:
        cells = world.obstacle_cells = {}
        for i, ob in enumerate(world.obstacles):
            for cx in range(math.floor(ob.x - ob.half_x), math.floor(ob.x + ob.half_x) + 1):
                for cy in range(math.floor(ob.y - ob.half_y), math.floor(ob.y + ob.half_y) + 1):
                    cells.setdefault((cx, cy), []).append(i)
    x0, x1 = math.floor(x - reach), math.floor(x + reach)
    y0, y1 = math.floor(y - reach), math.floor(y + reach)
    if (x1 - x0 + 1) * (y1 - y0 + 1) > len(world.obstacles):  # a wide reach: all of them
        nearby: Iterable[Obstacle] = world.obstacles
    else:
        found: set[int] = set()
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                found.update(cells.get((cx, cy), ()))
        nearby = (world.obstacles[i] for i in sorted(found))
    return [
        ob
        for ob in nearby
        if abs(ob.x - x) <= ob.half_x + reach and abs(ob.y - y) <= ob.half_y + reach
    ]


def standing_height(
    game_map: GameMap,
    obstacles: list[Obstacle] | tuple[Obstacle, ...],
    x: float,
    y: float,
    radius: float,
    feet: float,
    step: float,
) -> float:
    """What a box at (x, y), feet at `feet`, stands on: the floor, or the top
    of furniture under it that it's up on (or can step onto)."""
    floor = support_height(game_map, x, y, radius)
    return max(floor, obstacle_support(obstacles, x, y, radius, feet, step))


def _apply_gravity(
    game_map: GameMap,
    player: PlayerState,
    move: MovementConfig,
    dt: float,
    obstacles: list[Obstacle] | tuple[Obstacle, ...] = (),
) -> None:
    support = standing_height(
        game_map, obstacles, player.x, player.y, move.radius, player.z, move.step_height
    )
    if (
        player.on_ground
        and player.z_velocity <= 0.0
        and abs(player.z - support) <= move.step_height + _EPS
    ):
        # Standing, climbing a step, or walking down stairs (a small drop is
        # followed rather than fallen, as in Doom): stay on the floor.
        player.z = support
        player.z_velocity = 0.0
        return
    player.z_velocity -= move.gravity * dt
    player.z += player.z_velocity * dt
    if player.z <= support:  # landed
        player.z, player.z_velocity, player.on_ground = support, 0.0, True
    else:
        player.on_ground = False
    ceiling = headroom(game_map, player.x, player.y, move.radius) - body_height(player, move)
    if player.z > ceiling:  # bumped your head
        player.z, player.z_velocity = max(support, ceiling), min(player.z_velocity, 0.0)


def _clamp(v: float) -> float:
    return max(-1.0, min(1.0, v))
