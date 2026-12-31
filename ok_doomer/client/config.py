from dataclasses import dataclass, field, replace

Colour = tuple[int, ...]


@dataclass(frozen=True, slots=True)
class RenderConfig:
    width: int = 320  # internal resolution; scaled up to the window
    height: int = 200
    window_scale: int = 4  # the window starts at width x height times this (resizable)
    fullscreen: bool = False  # start full screen (F11 or Alt+Enter toggles it)
    # Scale the picture by a whole number (every game pixel the same size,
    # crisp; black borders fill the rest), or as large as fits (fills more of
    # the screen, but pixels come out unevenly sized).
    integer_scaling: bool = True
    fov_degrees: float = 75.0  # horizontal
    max_fps: int = 144  # 0 = uncapped
    vsync: bool = True
    shade_distance: float = 14.0  # walls fade to their darkest at this distance
    # Floors and ceilings are textured by area (ok_doomer/client/areas.py). Set
    # both colours to draw them flat instead (mapped to the nearest palette
    # entry): cheaper, and tests use it to tell floor from ceiling.
    ceiling_colour: Colour | None = None
    floor_colour: Colour | None = None
    show_fps: bool = False  # always (the stats toggle shows it too)
    # The view bobbing as you walk and dipping as you land, and the held
    # weapon's sway (client/bob.py): 1 as made, 0 none (bobs make some
    # people queasy), anything between.
    bob: float = 1.0
    # Other players' names over their heads: the terminals' green pixel font,
    # `name_scale` frame pixels a font pixel (1: 3x5 letters), on a black
    # panel (False: a black outline round the letters).
    name_scale: int = 1
    name_panel: bool = True
    # HUD messages ("Bob joined", "Blue pass"): the 5x7 pixel
    # font, green on black, this many frame pixels a font pixel.
    message_scale: int = 1
    max_messages: int = 6  # stacked at once; each shows for 3 s
    # The status bar (client/statusbar.py): this many rows across the bottom
    # of the frame, the 3D view in the rows above (Doom's layout: the
    # crosshair stays in the middle of what you see, and fewer rows to
    # render). 0: no bar, the view fills the frame.
    status_bar: int = 32

    def view(self) -> "RenderConfig":
        """The 3D view's config: the frame less the status bar. The view's
        scale comes from its width (fov_degrees is across), so a shorter
        view shows the same picture with less above and below."""
        return replace(self, height=self.height - self.status_bar, status_bar=0)


@dataclass(frozen=True, slots=True)
class LightingConfig:
    """The baked light map (ok_doomer/client/lighting.py). Light values are
    brightness factors: 1 = full brightness, before distance fade."""

    enabled: bool = True  # False: distance fade only (as before lighting; slow machines)
    ambient: float = 0.3  # light everywhere, with no panel in reach
    # With the power off (a floor whose breaker isn't thrown yet): the ambient,
    # and only the emergency lights: exit signs and `circuit=emergency` panels.
    unpowered_ambient: float = 0.1
    panel_intensity: float = 1.0  # one ceiling panel, at distance 0
    exit_sign_intensity: float = 0.7  # an exit sign's glow, as a fraction of a panel's
    # A display spotlight (a `spotlight` thing): a pool straight down, as
    # bright as a panel's at its middle and falling away fast (a Gaussian,
    # `spotlight_pool` cells to 1/e), lit without power: an exhibit in the dark.
    spotlight_intensity: float = 1.6
    spotlight_pool: float = 0.35
    # Light is raised to this power (1 = as baked): below 1 lifts the dim
    # end, where the palette's 16 shades are far apart (shade 2 -> 3 is a
    # third brighter), so dark rooms are less blotchy. Bright light hardly
    # changes (0.9^0.8 = 0.92).
    lift: float = 0.65
    falloff_radius: float = 1.2  # cells: a panel's light halves at this distance
    cutoff: float = 6.0  # cells: panels light nothing further away than this
    samples_per_cell: int = 4  # light map resolution
    # Distance fade with lighting on, replacing RenderConfig.shade_distance:
    # gentler, since the light map does the local darkening and the two
    # multiply (at 14 cells, lit rooms go murky in the distance).
    shade_distance: float = 20.0
    # Ceilings lower than a storey (the soffit over a doorway) sit in shadow:
    # they take the plain light times this, not the square root ceilings get.
    soffit_shade: float = 0.85


@dataclass(frozen=True, slots=True)
class ControlsConfig:
    mouse_sensitivity: float = 0.0025  # radians per pixel of mouse movement
    invert_mouse_y: bool = False  # True: push the mouse forward to look down
    turn_speed: float = 2.6  # radians per second for keyboard turning
    # Key names as understood by pygame.key.key_code().
    forward: tuple[str, ...] = ("w", "up")
    back: tuple[str, ...] = ("s", "down")
    strafe_left: tuple[str, ...] = ("a",)
    strafe_right: tuple[str, ...] = ("d",)
    turn_left: tuple[str, ...] = ("left",)
    turn_right: tuple[str, ...] = ("right",)
    jump: tuple[str, ...] = ("space",)
    crouch: tuple[str, ...] = ("left ctrl", "c")
    use: tuple[str, ...] = ("e",)  # open and close doors; held, charge your special
    boost: tuple[str, ...] = ("q",)  # go berserk: your class's special
    swap: tuple[str, ...] = ("r",)  # quick swap: tapped; held, puts the weapon in hand on it
    upgrade: tuple[str, ...] = ("u",)  # what a token would do; again, spend it
    fire: tuple[str, ...] = ()  # keys that fire, as well as the left mouse button
    alt: tuple[str, ...] = ()  # keys for right-click's (block, shove), as well as the button
    # Weapon keys: the first picks the weapon in slot 1 (the mop, or your
    # fists: pressed again, the other), and so on.
    weapons: tuple[str, ...] = ("1", "2", "3", "4", "5")
    chat: tuple[str, ...] = ("t",)  # type a message to everyone; Enter sends it
    # Toggles in the game (F11 / Alt+Enter, full screen, is fixed: it works
    # in the menus too).
    help: tuple[str, ...] = ("f1",)  # the controls
    scoreboard: tuple[str, ...] = ("f2",)  # who's playing, top right
    stats: tuple[str, ...] = ("f3",)  # fps and the connection's stats, top left
    automap: tuple[str, ...] = ("tab",)
    console: tuple[str, ...] = ("`",)  # every event, everyone's
    ai: tuple[str, ...] = ("f4",)  # the enemies' debug overlay, on the map


@dataclass(frozen=True, slots=True)
class UpdatesConfig:
    # An installed build asks GitHub, once as it starts, whether a newer
    # release is out, and says so on the start screen (client/updates.py).
    # A checkout never asks: it's updated by git.
    check: bool = True


@dataclass(frozen=True, slots=True)
class AudioConfig:
    enabled: bool = True  # False: no sound at all (the mixer isn't started)
    volume: float = 0.8  # everything, 0..1
    hearing: float = 20.0  # cells: nothing further away is heard


@dataclass(frozen=True, slots=True)
class ClientConfig:
    render: RenderConfig = field(default_factory=RenderConfig)
    controls: ControlsConfig = field(default_factory=ControlsConfig)
    lighting: LightingConfig = field(default_factory=LightingConfig)
    updates: UpdatesConfig = field(default_factory=UpdatesConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
