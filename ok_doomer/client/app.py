"""The game loop, in a window or full screen.

The game renders at a fixed low resolution (RenderConfig.width x height) and
the picture is scaled up, nearest-neighbour, into whatever the window is:
the starting window (window_scale), a window the player resized, or the whole
screen. `view_rect` decides where it goes.
"""

import logging
import math

import pygame

from ok_doomer.client.automap import RAY_STRIDE, Automap
from ok_doomer.client.chat import ChatLine
from ok_doomer.client.config import ClientConfig, ControlsConfig, RenderConfig
from ok_doomer.client.console import Console
from ok_doomer.client.feedback import Feedback
from ok_doomer.client.firing import FirePrediction
from ok_doomer.client.help import HINT_SECONDS, draw_help, hint
from ok_doomer.client.hud import Hud, console_line, draw_name_tags, draw_text, name_tags
from ok_doomer.client.input import KeyboardMouseInput
from ok_doomer.client.pause import Leave, PauseMenu, Resume
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.client.render import MAX_PITCH, Renderer, make_frame_surface
from ok_doomer.client.scoreboard import draw_round_over, draw_scoreboard
from ok_doomer.client.session import GameSession
from ok_doomer.client.viewmodel import HeldWeapon, muzzle
from ok_doomer.client.watchdog import Watchdog
from ok_doomer.shared.events import Fired
from ok_doomer.shared.weapons import WEAPONS

log = logging.getLogger(__name__)

GREETING_SECONDS = 8.0  # long enough to read out an address


class Display:
    """The window, shared by the start screen and the game: open, full
    screen or not (F11, Alt+Enter), and the 320x200 frame scaled into it."""

    def __init__(self, config: RenderConfig) -> None:
        self.config = config
        self.windowed_size = (
            config.width * config.window_scale,
            config.height * config.window_scale,
        )
        self.fullscreen = config.fullscreen
        self.window = _open_window(self.windowed_size, config.vsync, self.fullscreen)
        pygame.display.set_caption("OK Doomer")
        self.watchdog = Watchdog()  # a freeze is logged: ~/.ok-doomer/hang.log

    def toggle_fullscreen(self) -> None:
        """Full screen, or back to a window: the window's mode switched in
        place. Rebuilding it (set_mode again, vsync and all) froze on
        Windows; that's kept only for where switching in place isn't to be
        had."""
        self.fullscreen = not self.fullscreen
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error as e:
            log.info("switching in place failed (%s): making the window again", e)
            self.window = _open_window(self.windowed_size, self.config.vsync, self.fullscreen)
        self.window = pygame.display.get_surface() or self.window

    def close(self) -> None:
        self.watchdog.close()

    def show(self, frame: pygame.Surface) -> pygame.Surface:
        """The frame scaled into its place in the window (which may have been
        resized), black round it; that place, to draw more on before flip."""
        rc = self.config
        self.watchdog.pet()  # frames are coming: not frozen
        self.window = pygame.display.get_surface() or self.window
        rect = view_rect(self.window.get_size(), (rc.width, rc.height), rc.integer_scaling)
        if rect.size != self.window.get_size():
            self.window.fill((0, 0, 0))  # the borders
        view = self.window.subsurface(rect)
        pygame.transform.scale(frame.convert(self.window), rect.size, view)
        return view

    def to_frame(self, pos: tuple[int, int]) -> tuple[float, float]:
        """A point in the window (the mouse) in frame pixels."""
        rc = self.config
        rect = view_rect(self.window.get_size(), (rc.width, rc.height), rc.integer_scaling)
        return (pos[0] - rect.x) * rc.width / rect.w, (pos[1] - rect.y) * rc.height / rect.h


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
    rc = config.render
    frame = make_frame_surface(rc)
    renderer = Renderer(rc, config.lighting if config.lighting.enabled else None)
    hud = Hud(rc.max_messages)
    hud.arrive(session.game_map, 0.0)
    if hint(config.controls):
        hud.say(hint(config.controls), pygame.time.get_ticks() / 1000.0, HINT_SECONDS)
    if greeting:
        hud.say(greeting, pygame.time.get_ticks() / 1000.0, GREETING_SECONDS)
    automap = Automap(session.game_map)
    show_map = False
    show_scores = False  # F2: the scoreboard, top right (you can play with it up)
    show_net = False  # F3: fps and the connection's stats
    show_help = False  # F1: the controls
    console = Console()  # backquote: every event, everyone's
    console_font = pygame.font.Font(None, 30)
    controls = KeyboardMouseInput(config.controls, start_angle, MAX_PITCH)
    chat = ChatLine()  # T: type to everyone
    held = HeldWeapon(rc)  # the weapon in your hands
    firing = FirePrediction()  # your own shots shown on the click (client/firing.py)
    feedback = Feedback()  # hit markers, and flinching when hit (client/feedback.py)
    paused: PauseMenu | None = None  # Esc: resume or leave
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
            elif event.type == pygame.KEYDOWN and event.key in _ZOOM_KEYS:
                automap.change_zoom(_ZOOM_KEYS[event.key])

        player_input = controls.poll(real_dt, keyboard=not chat.open and paused is None)
        now = pygame.time.get_ticks() / 1000.0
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
            if not isinstance(happened, Fired) or happened.player_id != session.me():
                continue
            if not firing.confirmed():  # the server fired one we didn't guess
                held.fired(now)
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
            log.info("arrived at %r", session.game_map.name)

        turn, lift = feedback.jolt(now)  # a flinch: the view only, not your aim
        camera = session.camera(controls.angle + turn, controls.pitch + lift)
        renderer.render(
            frame,
            session.game_map,
            camera,
            session.sprites(),
            session.boxes(),
            session.power(),
            now,
        )
        # The automap: what's in view is now seen; Tab shows or hides it.
        automap.observe(camera.x, camera.y, *renderer.eye_level_rays(RAY_STRIDE))
        pixels = pygame.surfarray.pixels2d(frame)
        tags = name_tags(renderer, session.people())
        draw_name_tags(pixels, tags, rc.name_scale, rc.name_panel)
        you = session.you()
        cooldown = 0.0  # 0: nothing to fire (no weapon, dead, out of ammo)
        if you is not None and not you.dead and you.weapon in WEAPONS:
            weapon = WEAPONS[you.weapon]
            if not weapon.ammo or you.ammo.get(weapon.ammo, 0) >= weapon.per_use:
                cooldown = weapon.cooldown
        if firing.fire(now, player_input.fire, cooldown, session.weapon_ready_in()):
            held.fired(now)  # predicted: the server's Fired confirms it later
            if you is not None and (out := muzzle(you.weapon, controls.pitch)) is not None:
                session.shoot(session.camera(controls.angle, controls.pitch), out)
        if you is not None and not you.dead and you.weapon:
            held.walked(you.x, you.y)
            held.draw(pixels, you.weapon, now, renderer.light_at(you.x, you.y))
        if show_map:
            automap.draw(pixels, camera.x, camera.y, camera.angle)
        hud.draw_frame(pixels, now, rc.message_scale)  # over the map too
        over_in = session.round_over_in()  # deathmatch, between rounds
        respawn_in = session.respawn_in() if over_in is None else None
        hud.draw_status(pixels, session.you(), respawn_in, rc.message_scale)
        if over_in is not None:
            draw_round_over(pixels, session.players(), session.me(), over_in, rc.message_scale)
        if show_scores or over_in is not None:
            draw_scoreboard(pixels, session.players(), session.me(),
                            session.mode() == "deathmatch", session.frag_limit())  # fmt: skip
        feedback.draw_marker(pixels, now)
        chat.draw(pixels, rc.message_scale)
        corner = [f"{clock.get_fps():.0f} fps"] if rc.show_fps or show_net else []
        if show_net:
            corner += session.net_stats().lines()
        for i, text in enumerate(corner):  # top left, a line under another
            draw_text(pixels, text, FONT_5X7, 3, 9 + i * 10, centre=False)
        if show_help and paused is None:
            draw_help(pixels, config.controls)
        if paused is not None:
            paused.draw(pixels, others=len(session.people()))
        del pixels  # unlock the surface
        # 8-bit frame -> window format, then nearest-neighbour scale into
        # the picture's place in the window (it may have been resized).
        view = display.show(frame)
        feedback.draw_pain(view, now)
        hud.draw(view, session.passes())
        console.draw(view, console_font)
        pygame.display.flip()


TOGGLES = ("help", "scoreboard", "stats", "automap", "console")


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


def view_rect(window: tuple[int, int], frame: tuple[int, int], integer: bool = True) -> pygame.Rect:
    """Where the scaled-up picture goes in a window: as large as fits keeping
    its shape, centred. `integer`: by a whole-number factor (at least 1), so
    every game pixel is the same size; else exactly as large as fits."""
    (ww, wh), (fw, fh) = window, frame
    scale = min(ww / fw, wh / fh)
    if integer:
        scale = max(1, math.floor(scale + 1e-9))
    w, h = min(ww, round(fw * scale)), min(wh, round(fh * scale))
    return pygame.Rect((ww - w) // 2, (wh - h) // 2, w, h)


def _is_fullscreen_toggle(event: pygame.event.Event) -> bool:
    """F11, or Alt+Enter."""
    alt = bool(event.mod & pygame.KMOD_ALT)
    return bool(event.key == pygame.K_F11 or (alt and event.key == pygame.K_RETURN))


def _open_window(size: tuple[int, int], vsync: bool, fullscreen: bool = False) -> pygame.Surface:
    """A resizable window of `size`, or the whole screen at its own resolution."""
    flags, mode = (pygame.FULLSCREEN, (0, 0)) if fullscreen else (pygame.RESIZABLE, size)
    if vsync:
        try:
            return pygame.display.set_mode(mode, flags, vsync=1)
        except pygame.error as e:
            log.warning("vsync unavailable (%s); continuing without it", e)
    return pygame.display.set_mode(mode, flags)
