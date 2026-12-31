"""The game loop, in a window or full screen.

The game renders at a fixed low resolution (RenderConfig.width x height) and
the picture is scaled up, nearest-neighbour, into whatever the window is:
the starting window (window_scale), a window the player resized, or the whole
screen. `view_rect` decides where it goes.
"""

import logging
from dataclasses import replace

import pygame

from ok_doomer.client.audio import Audio
from ok_doomer.client.automap import AI_SIZE, RAY_STRIDE, SIZE, Automap
from ok_doomer.client.bob import Bob
from ok_doomer.client.chat import ChatLine
from ok_doomer.client.config import ClientConfig, ControlsConfig
from ok_doomer.client.console import Console
from ok_doomer.client.deskpc import DeskPC, pc_at
from ok_doomer.client.display import Display as Display
from ok_doomer.client.display import view_rect as view_rect
from ok_doomer.client.feedback import Feedback, draw_boost
from ok_doomer.client.firing import FirePrediction
from ok_doomer.client.help import HINT_SECONDS, draw_help, hint, key_name
from ok_doomer.client.hud import (
    Hud,
    console_line,
    draw_boss_bar,
    draw_name_tags,
    draw_offer,
    draw_recharge,
    draw_text,
    name_tags,
)
from ok_doomer.client.input import KeyboardMouseInput, compose_input
from ok_doomer.client.pause import Leave, PauseMenu, Resume
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.client.quickswap import QuickSwap
from ok_doomer.client.render import MAX_PITCH, Renderer, make_frame_surface
from ok_doomer.client.scoreboard import draw_round_over, draw_run_over, draw_scoreboard
from ok_doomer.client.session import GameSession
from ok_doomer.client.settings import load_look
from ok_doomer.client.soundscape import Soundscape
from ok_doomer.client.statusbar import StatusBar
from ok_doomer.client.tips import TIP_SECONDS, Tips
from ok_doomer.client.upgrade import Upgrading
from ok_doomer.client.viewmodel import HeldWeapon, muzzle
from ok_doomer.shared.events import Fired, Hurt, Shoved
from ok_doomer.shared.modes import GAME_MODES
from ok_doomer.shared.weapons import WEAPONS, at_level, in_hand

log = logging.getLogger(__name__)

GREETING_SECONDS = 8.0  # long enough to read out an address


def run(session: GameSession, config: ClientConfig, start_angle: float) -> None:
    """Play a session in a window of its own (no start screen), then close it."""
    pygame.init()
    display: Display | None = None
    try:
        display = Display(config.render)
        play(display, session, config, start_angle)
    finally:
        if display is not None:
            display.close()
        pygame.quit()


def play(
    display: Display,
    session: GameSession,
    config: ClientConfig,
    start_angle: float,
    greeting: str | None = None,
    hosting: bool = False,
) -> bool:
    """Play a session in the display's window until it ends: True if the
    player closed the window (quit altogether), False if they left the game
    (Esc, then leaving, in the pause menu) or it ended (back to the start
    screen). `greeting`: a message to start with (where others can join
    you, hosting). `hosting`: leaving ends the game for everyone, so the
    pause menu says so."""
    audio = Audio(config.audio)
    try:
        return _play(display, session, config, start_angle, greeting, hosting, audio)
    finally:
        audio.stop()  # nothing carries on into the start screen


def _play(
    display: Display,
    session: GameSession,
    config: ClientConfig,
    start_angle: float,
    greeting: str | None,
    hosting: bool,
    audio: Audio,
) -> bool:
    rc = config.render
    frame = make_frame_surface(rc)
    view_rows = rc.height - rc.status_bar  # the 3D view's; the status bar under it
    renderer = Renderer(rc.view(), config.lighting if config.lighting.enabled else None)
    status_bar = StatusBar()
    hud = Hud(rc.max_messages)
    hud.arrive(session.game_map, 0.0)
    if hint(config.controls):
        hud.say(hint(config.controls), pygame.time.get_ticks() / 1000.0, HINT_SECONDS)
    if greeting:
        hud.say(greeting, pygame.time.get_ticks() / 1000.0, GREETING_SECONDS)
    automap = Automap(session.game_map)
    use_keys = " / ".join(key_name(k) for k in config.controls.use) or "-"
    tips = Tips(
        " / ".join(key_name(k) for k in config.controls.boost) or "-",
        use_keys,
        GAME_MODES[session.mode()].classes,
        " / ".join(key_name(k) for k in config.controls.upgrade) or "-",
    )
    upgrading = Upgrading(tips.upgrade_keys)  # U: what a token would do; again, spend it
    swap = QuickSwap()  # R: between two weapons (client/quickswap.py)
    campaign = GAME_MODES[session.mode()].runs  # tips are the campaign's only
    show_map = False
    show_scores = False  # F2: the scoreboard, top right (you can play with it up)
    show_net = False  # F3: fps and the connection's stats
    show_help = False  # F1: the controls
    show_ai = False  # F4: the enemies' debug overlay, on the whole map
    console = Console()  # backquote: every event, everyone's
    console_font = pygame.font.Font(None, 30)
    controls = KeyboardMouseInput(config.controls, start_angle, MAX_PITCH)
    chat = ChatLine()  # T: type to everyone
    desk_pc = DeskPC()  # tap E at the boss's PC: its DOS prompt (client/deskpc.py)
    held = HeldWeapon(rc.view(), load_look())  # the weapon in your hands, in your look
    bob = Bob(rc.bob)  # the view's bob as you walk, and the weapon's sway
    firing = FirePrediction()  # your own shots shown on the click (client/firing.py)
    shoving = FirePrediction()  # and your shoves (right-click), the same way
    alt_was = False  # last frame's right button: a shove is a press
    feedback = Feedback()  # hit markers, and flinching when hit (client/feedback.py)
    paused: PauseMenu | None = None  # Esc: resume or leave
    was_paused = False
    sounds = Soundscape(audio, session.game_map)  # what plays when (client/soundscape.py)
    used = False  # E held last frame: a sound a press
    chat_keys = {pygame.key.key_code(k) for k in config.controls.chat}
    toggles = toggle_keys(config.controls)
    controls.set_captured(True)
    clock = pygame.time.Clock()
    log.info(
        "running %r; Esc for the menu (leave the game from there); "
        "F11 or Alt+Enter for full screen; %s in the game shows the controls",
        session.game_map.name,
        "/".join(config.controls.help) or "nothing",
    )

    while True:
        real_dt = clock.tick(rc.max_fps) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return True
            if event.type == pygame.KEYDOWN and _is_fullscreen_toggle(event):
                display.toggle_fullscreen()
                controls.set_captured(controls.captured)  # re-grab in the new window
            elif paused is not None:  # the pause menu has the keys and the mouse
                choice = None
                if event.type == pygame.KEYDOWN:
                    choice = paused.key(event.key, event.unicode)
                elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                    index = paused.item_at(display.to_frame(event.pos)[1])
                    if event.type == pygame.MOUSEMOTION and index is not None:
                        paused.selected = index
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        choice = paused.activate(index)
                if isinstance(choice, Leave):
                    return False
                if isinstance(choice, Resume):
                    paused = None
                    controls.set_captured(True)
            elif event.type == pygame.KEYDOWN and chat.open:  # typing: keys are letters
                if (said := chat.key(event.key, event.unicode)) is not None:
                    session.say(said)
            elif event.type == pygame.KEYDOWN and desk_pc.using:  # its keyboard, not the game's
                if event.key == pygame.K_ESCAPE:
                    desk_pc.leave()
                elif desk_pc.at_screen:
                    desk_pc.dos.key(event.key, event.unicode)
            elif event.type == pygame.KEYDOWN and event.key in chat_keys:
                chat.start()
            elif (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE) or (
                event.type == pygame.WINDOWFOCUSLOST
            ):
                paused = PauseMenu(session.solo(), hosting)
                controls.set_captured(False)
            elif event.type == pygame.MOUSEBUTTONDOWN and not controls.captured:
                controls.set_captured(True)
            elif event.type == pygame.MOUSEWHEEL and event.y:
                automap.change_zoom(1 if event.y > 0 else -1)
            elif event.type == pygame.KEYDOWN and event.key in toggles:
                which = toggles[event.key]
                if which == "automap":
                    show_map = not show_map
                elif which == "scoreboard":
                    show_scores = not show_scores
                elif which == "stats":
                    show_net = not show_net
                elif which == "help":
                    show_help = not show_help
                elif which == "console":
                    console.visible = not console.visible
                elif which == "ai":
                    show_ai = not show_ai
            elif event.type == pygame.KEYDOWN and event.key in _ZOOM_KEYS:
                automap.change_zoom(_ZOOM_KEYS[event.key])

        view = controls.angle, controls.pitch
        player_input = controls.poll(real_dt, keyboard=not chat.open and paused is None)
        if desk_pc.using:  # at the boss's PC you stand still, facing as you were
            controls.angle, controls.pitch = view
            player_input = compose_input(frozenset(), *view)
        now = pygame.time.get_ticks() / 1000.0
        if chat.open or paused is not None or desk_pc.using:
            swap.cancel()
        else:
            you = session.you()
            take = swap.update(now, controls.swap, you, other=player_input.weapon > 0)
            buy = campaign and upgrading.update(now, player_input.upgrade, you)
            player_input = replace(player_input, take=take, upgrade=buy)
            if said := swap.news():
                hud.say(said, now)
        if (paused is not None) != was_paused:  # the sound stops with the game
            was_paused = paused is not None
            audio.pause(was_paused)
        floor = session.game_map
        if paused is not None and session.solo():
            events = []  # paused: no inputs sent, so its server doesn't tick
        else:
            events = session.update(real_dt, player_input)
        names = session.names()
        hud.handle(events, now, session.me(), names)
        feedback.handle(events, session.me(), now)
        for happened in events:
            console.add(console_line(happened, names))
            mine = happened.player_id == session.me() if isinstance(happened, Shoved) else False
            if mine and not shoving.confirmed():  # a shove the click didn't guess
                held.shoved(now)
                sounds.shoved()
            if not isinstance(happened, Fired) or happened.player_id != session.me():
                continue
            if not firing.confirmed():  # the server fired one we didn't guess
                held.fired(now)
                feedback.fired(happened.weapon, now)
                sounds.fired(happened.weapon)
                shot_from = muzzle(happened.weapon, controls.pitch)
                if shot_from is not None:  # your staples are drawn as stand-ins only
                    session.shoot(session.camera(controls.angle, controls.pitch), shot_from)
        if (reason := session.ended()) is not None:
            log.info("game over: %s", reason)
            return False
        if session.game_map is not floor:  # the lift's arrived on the next floor
            automap = Automap(session.game_map)
            controls.angle = session.spawn_angle()
            hud.arrive(session.game_map, now)
            sounds.arrive(session.game_map)
            tips.arrive()
            log.info("arrived at %r", session.game_map.name)

        you = session.you()
        hurt = any(isinstance(e, Hurt) and e.player_id == session.me() for e in events)
        if paused is None:
            if not desk_pc.using:
                near = you is not None and not you.dead and not chat.open
                here = pc_at(session.game_map, you, session.power()) if near and you else None
                desk_pc.use(player_input.use, real_dt, here, session.game_map)
            desk_pc.update(real_dt, you, hurt)
        turn, lift = feedback.jolt(now)  # a flinch, a recoil: the view only, not your aim
        camera = session.camera(controls.angle + turn, controls.pitch + lift)
        alive = you is not None and not you.dead
        if campaign:
            for tip in tips.update(session.game_map, you, session.power(), session.contract()):
                hud.say(tip, now, TIP_SECONDS)
        bob.update(
            camera.x,
            camera.y,
            you.on_ground if alive and you is not None else True,
            you.z_velocity if alive and you is not None else 0.0,
            real_dt,
        )
        if paused is None:
            ear = (camera.x, camera.y, camera.angle)
            sounds.update(now, real_dt, ear, session.me(), session.players(),
                          session.enemies(), events, session.power(),
                          session.doors(), session.cubicle_doors())  # fmt: skip
            if player_input.use and not used and alive:
                sounds.used()
        used = player_input.use
        if alive:  # the eye bobs and dips (the picture only: aim and shots use `camera`'s)
            camera = replace(camera, z=camera.z + bob.offset())
        camera = desk_pc.lean(camera)  # the picture only, too
        pixels = pygame.surfarray.pixels2d(frame)
        scene = pixels[:, :view_rows]  # the 3D view: what's drawn over it goes here
        scene[:] = renderer.render_indices(
            session.game_map,
            camera,
            session.sprites(),
            session.boxes(),
            session.power(),
            now,
        )
        # The automap: what's in view is now seen; Tab shows or hides it.
        automap.observe(camera.x, camera.y, *renderer.eye_level_rays(RAY_STRIDE))
        tags = name_tags(renderer, session.people())
        draw_name_tags(scene, tags, rc.name_scale, rc.name_panel)
        cooldown = 0.0  # 0: nothing to fire (no weapon, dead, out of ammo)
        if you is not None and not you.dead and you.weapon in WEAPONS:
            weapon = at_level(you.weapon, you.levels.get(you.weapon, 1))
            if not weapon.ammo or you.ammo.get(weapon.ammo, 0) >= weapon.per_use:
                cooldown = weapon.cooldown
        if firing.fire(now, player_input.fire, cooldown, session.weapon_ready_in()):
            held.fired(now)  # predicted: the server's Fired confirms it later
            if you is not None:
                sounds.fired(you.weapon)
                feedback.fired(you.weapon, now)
            if you is not None and (out := muzzle(you.weapon, controls.pitch)) is not None:
                aim = session.camera(controls.angle, controls.pitch)
                session.shoot(aim, out, unconfirmed=len(firing.pending))
        alt = in_hand(you.weapon, you.levels) if you is not None else None
        shove = alt.alt_cooldown if alt is not None and alt.alt == "shove" and alive else 0.0
        pressed = player_input.alt and not alt_was
        alt_was = player_input.alt
        if shoving.fire(now, pressed, shove, session.alt_ready_in()):
            held.shoved(now)  # predicted: the server's Shoved confirms it later
            sounds.shoved()
        if you is not None and not you.dead and you.weapon and not desk_pc.leaned:
            held.wear(you.look)  # as the server has it (the same, unless changed)
            light = renderer.light_at(you.x, you.y)
            level = you.levels.get(you.weapon, 1)
            held.draw(scene, you.weapon, now, light, bob.sway(), you.guarding, level)
        if show_map or show_ai:
            automap.draw(
                scene, camera.x, camera.y, camera.angle, show_ai, AI_SIZE if show_ai else SIZE
            )
        if show_ai:
            automap.draw_enemies(scene, camera.x, camera.y, session.enemy_views())
        hud.draw_frame(scene, now, rc.message_scale)  # over the map too
        draw_offer(scene, upgrading.lines(now, you), rc.message_scale)
        draw_boss_bar(scene, session.boss(), rc.message_scale, session.boss_recharge())
        over_in = session.round_over_in()  # between deathmatch rounds, or runs
        respawn_in = session.respawn_in()
        if over_in is None:  # (over: no crosshair through the words)
            hud.draw_status(scene, session.you(), respawn_in, rc.message_scale,
                            swap.holding(now) or session.rummaging(), session.lives())  # fmt: skip
            draw_recharge(scene, shoving.recharge(now, shove, session.alt_ready_in()),
                          rc.message_scale)  # fmt: skip
        status_bar.draw(pixels[:, view_rows:], session.you(), session.passes(), session.lives())
        deathmatch = session.mode() == "deathmatch"
        if over_in is not None and deathmatch:
            draw_round_over(scene, session.players(), session.me(), over_in, rc.message_scale)
        elif over_in is not None:
            draw_run_over(scene, hud.complete, over_in, rc.message_scale)
        if show_scores or (over_in is not None and deathmatch):
            draw_scoreboard(scene, session.players(), session.me(),
                            deathmatch, session.frag_limit())  # fmt: skip
        feedback.draw_marker(scene, now)
        chat.draw(scene, rc.message_scale)
        corner = [f"{clock.get_fps():.0f} fps"] if rc.show_fps or show_net else []
        if show_net:
            corner += session.net_stats().lines()
        for i, text in enumerate(corner):  # top left, a line under another
            draw_text(scene, text, FONT_5X7, 3, 9 + i * 10, centre=False)
        if desk_pc.at_screen:
            desk_pc.draw(pixels)
        if show_help and paused is None:
            draw_help(pixels, config.controls)
        if paused is not None:
            paused.draw(pixels, others=len(session.people()))
        del pixels, scene  # unlock the surface
        # 8-bit frame -> window format, then nearest-neighbour scale into
        # the picture's place in the window (it may have been resized).
        shown = display.show(frame)
        feedback.draw_pain(shown, now)
        if you is not None and you.boosting and not you.dead:
            draw_boost(shown, you.role, now)
        console.draw(shown, console_font)
        pygame.display.flip()


TOGGLES = ("help", "scoreboard", "stats", "automap", "console", "ai")


def toggle_keys(controls: ControlsConfig) -> dict[int, str]:
    """Key code -> what it shows or hides in the game (ControlsConfig's
    toggles; a name pygame doesn't know is skipped, with a warning)."""
    out = {}
    for which in TOGGLES:
        for name in getattr(controls, which):
            try:
                out[pygame.key.key_code(name)] = which
            except ValueError:
                log.warning("unknown key %r for %s", name, which)
    return out


# Zoom the automap in (+1) or out (-1).
_ZOOM_KEYS = {
    pygame.K_EQUALS: 1,
    pygame.K_PLUS: 1,
    pygame.K_KP_PLUS: 1,
    pygame.K_MINUS: -1,
    pygame.K_KP_MINUS: -1,
}


def _is_fullscreen_toggle(event: pygame.event.Event) -> bool:
    """F11, or Alt+Enter."""
    alt = bool(event.mod & pygame.KMOD_ALT)
    return bool(event.key == pygame.K_F11 or (alt and event.key == pygame.K_RETURN))
