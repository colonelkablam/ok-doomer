"""The plant room: the main breaker (shared/switches.py has its state) and
the minicomputer server cabinets, their lamps blinking once there's power.

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

from collections.abc import Iterable

from ok_doomer.client.boxes.core import Box, PlacedBox, _centred, _texture
from ok_doomer.client.palette import BLUE, BRICK, CREAM, GREEN, GREY, OCHRE, ORANGE, WOOD
from ok_doomer.client.pixelart import BoolArray, Canvas
from ok_doomer.shared.switches import Switch

# --- The plant room's breaker (ok_doomer/shared/switches.py has its state) ---------
# An industrial isolator in a hazardous area: a heavy steel box mounted on
# a solid wall at chest height, a yellow and black hazard border, bolts at
# its corners, a DANGER 415V plate; a big red lever in a slot on a yellow
# backplate (down at OFF, thrown up to ON), a padlock hasp; two lamps, red
# blinking until it's thrown, then steady green (its own battery).
# Galvanised conduit runs up through a junction box into the ceiling and
# down into the floor; a hazard-striped keep-clear mat lies in front.
# Drawn from the switch's state each frame, like doors. Model x points out
# of the wall; the thing stands at the wall's face. Sizes match its
# footprint in ok_doomer/shared/things.py.

BREAKER_DEPTH, BREAKER_HALF_WIDTH = 0.16, 0.22
BREAKER_Z = (0.26, 0.8)  # walls: its foot and top
_PIVOT, _LEVER = 0.46, 0.1  # walls: the lever's pivot height and length
# The front, in texels: a left column (lamps, red over green; the padlock
# hasp), the yellow backplate and its slot in the middle, the ON and OFF
# labels in a right column, each level with its end of the slot.
_LAMP_U = 12  # the lamps' column
_LAMP_V = {"red": (26, 31), "green": (34, 39)}
_PLATE_U = (22, 42)
_LABEL_U = 46
_CONDUIT_HALF = 0.03
_JUNCTION_Z = (0.88, 0.95)
BREAKER_BLINK = 1.0  # seconds per blink of its red lamp


def _front_v(z: float, z0: float, z1: float) -> int:
    """The texel row (v) of height z on a front face from z0 up to z1."""
    return round((z1 - z) / (z1 - z0) * 64)


def _front_u(y: float, half: float) -> int:
    """The texel column (u) of y across a front face -half..half (mirrored
    on the box: keep layouts symmetric, or place by u)."""
    return round((y + half) / (2 * half) * 64)


def _z_of_v(v: float, z0: float, z1: float) -> float:
    return z1 - v / 64 * (z1 - z0)


def _y_of_u(u: float, half: float) -> float:
    """Model y of texel column u on a box's front face: u runs from +y to
    -y (left to right as you face it)."""
    return half - (u + 0.5) / 64 * (2 * half)


def _hazard(c: Canvas, mask: BoolArray, step: int = 8) -> None:
    """Yellow and black diagonal stripes."""
    c.paint(mask, OCHRE, 12.5)
    c.paint(mask & ((c.u + c.v) % step < step // 2), GREY, 1.0)


def switchgear_front() -> int:
    z0, z1 = BREAKER_Z
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 6.0)
    _hazard(c, ~c.rect(4, 60, 4, 60))  # the hazard border
    c.paint(c.rect(4, 60, 4, 5) | c.rect(4, 5, 4, 60), GREY, 8.0)  # its lit inner edge
    for v, u in ((6, 6), (6, 56), (56, 6), (56, 56)):
        c.paint(c.rect(v, v + 2, u, u + 2), GREY, 11.0)  # bolts
    c.paint(c.rect(7, 18, 9, 55), CREAM, 15.0)  # the danger plate
    c.paint(c.rect(7, 12, 9, 55), BRICK, 10.0)
    _centred(c, "DANGER", 7, CREAM, 15.0)
    _centred(c, "415V", 13, BRICK, 10.0)
    for v0, v1 in _LAMP_V.values():  # the lamps' dark sockets (lit lamps sit proud of them)
        c.paint(c.rect(v0, v1, _LAMP_U - 3, _LAMP_U + 3), GREY, 0.5)
    top = _front_v(_PIVOT + _LEVER + 0.03, z0, z1)
    bottom = _front_v(_PIVOT - _LEVER - 0.03, z0, z1)
    c.paint(c.rect(top - 2, bottom + 2, *_PLATE_U), OCHRE, 12.5)  # the yellow backplate
    c.paint(c.rect(top, bottom, 30, 34), GREY, 0.0)  # the slot the lever runs in
    c.text("ON", top, _LABEL_U, CREAM, 14.0)  # level with the slot's ends, on the grey
    c.text("OFF", bottom - 5, _LABEL_U, CREAM, 14.0)
    c.paint(c.rect(bottom - 6, bottom - 1, _LAMP_U - 2, _LAMP_U + 3), GREY, 11.0)  # padlock hasp
    return _texture(c)


def switchgear_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 5.5)
    _hazard(c, ~c.rect(6, 58, 0, 64))
    return _texture(c)


def conduit() -> int:
    """Galvanised conduit: a lit side, couplings every half storey."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 10.5)
    c.paint(c.rect(0, 64, 0, 16), GREY, 12.5)
    c.paint(c.rect(0, 64, 0, 64) & (c.v % 32 < 4), GREY, 7.0)
    return _texture(c)


def junction_box() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 9.0)
    c.paint(c.rect(6, 58, 6, 58), GREY, 10.5)
    for v, u in ((8, 8), (8, 54), (54, 8), (54, 54)):
        c.paint(c.rect(v, v + 3, u, u + 3), GREY, 5.0)
    return _texture(c)


def keep_clear_mat() -> int:
    c = Canvas()
    _hazard(c, c.rect(0, 64, 0, 64), step=16)
    c.paint(~c.rect(3, 61, 3, 61), GREY, 1.0)
    return _texture(c)


def lever_arm() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 12.0)
    return _texture(c)


def lever_handle() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), BRICK, 11.0)
    c.paint(c.rect(0, 20, 0, 64), BRICK, 13.0)
    return _texture(c)


def lamp(ramp: int) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, 15.0)
    return _texture(c)


def _plain(ramp: int, shade: float) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    return _texture(c)


_GEAR_FRONT, _GEAR_SIDE, _GEAR_TOP = switchgear_front(), switchgear_side(), _plain(GREY, 7.0)
_CONDUIT, _JUNCTION, _MAT = conduit(), junction_box(), keep_clear_mat()
_ARM, _HANDLE = lever_arm(), lever_handle()
_LAMP_OFF, _LAMP_ON = lamp(BRICK), lamp(GREEN)


def _breaker_fixed() -> list[Box]:
    """The parts that don't move: the box, its conduit, the mat."""
    z0, z1 = BREAKER_Z
    h, c = BREAKER_HALF_WIDTH, _CONDUIT_HALF
    pipe = (_CONDUIT,) * 5
    return [
        Box((0.0, BREAKER_DEPTH), (-h, h), (z0, z1), (_GEAR_FRONT, *(_GEAR_SIDE,) * 3, _GEAR_TOP)),
        Box((0.0, 0.07), (-c, c), (z1, _JUNCTION_Z[0]), pipe),  # up to the junction box
        Box((0.0, 0.1), (-0.07, 0.07), _JUNCTION_Z, (_JUNCTION,) * 5),
        Box((0.0, 0.07), (-c, c), (_JUNCTION_Z[1], 1.0), pipe),  # on into the ceiling
        Box((0.0, 0.07), (-c, c), (0.0, z0), pipe),  # down into the floor
        Box((0.02, 0.62), (-0.32, 0.32), (0.0, 0.004), (_MAT,) * 5),  # keep clear
    ]


_BREAKER_FIXED = _breaker_fixed()


def switch_boxes(switches: Iterable[Switch]) -> list[PlacedBox]:
    """Boxes for switches (the breaker) in their current state."""
    out = []
    d = BREAKER_DEPTH
    for sw in switches:
        # The lever in its slot: hangs down at OFF, thrown up to ON.
        z = (_PIVOT, _PIVOT + _LEVER) if sw.on else (_PIVOT - _LEVER, _PIVOT)
        end = z[1] if sw.on else z[0]
        arm = Box((d, d + 0.04), (-0.014, 0.014), z, (_ARM,) * 5)
        grip = Box((d + 0.015, d + 0.08), (-0.07, 0.07), (end - 0.025, end + 0.025), (_HANDLE,) * 5)
        # One lamp lit: red, blinking, until it's thrown; then green, steady.
        v0, v1 = _LAMP_V["green" if sw.on else "red"]
        y = _y_of_u(_LAMP_U, BREAKER_HALF_WIDTH)
        light = Box(
            (d, d + 0.01),
            (y - 0.022, y + 0.022),
            (_z_of_v(v1, *BREAKER_Z), _z_of_v(v0, *BREAKER_Z)),
            ((_LAMP_ON if sw.on else _LAMP_OFF),) * 5,
            glow=True,
            indicator=True,
            blink=0.0 if sw.on else BREAKER_BLINK,
        )
        for box in (*_BREAKER_FIXED, arm, grip, light):
            out.append(PlacedBox(sw.x, sw.y, 0.0, sw.facing, box))
    return out


# --- Server cabinets (the plant room) ------------------------------------------------
# Late-80s minicomputer cabinets: tall, cream steel, a blue band at the top;
# a tape drive (two reels behind a smoked glass door) or a disk cabinet
# (three drive drawers). A row of lamps on a panel blinks away, each on its
# own timer, while there's power; dark without (indicators on the mains).
# Five boxes each: the cabinet and four lamps. Model x out of the wall, the
# thing at the wall's face; sizes match its footprint (shared/things.py).

SERVER_DEPTH, SERVER_HALF_WIDTH, SERVER_TOP = 0.36, 0.19, 0.74
_SERVER_LAMPS = (  # (y across, blink seconds, phase, colour ramp): symmetric in y
    (-0.11, 0.7, 0.0, GREEN),
    (-0.04, 1.3, 0.4, ORANGE),
    (0.04, 0.45, 0.2, GREEN),
    (0.11, 2.1, 0.7, BRICK),
)
_SERVER_LAMP_Z = {"tape": (0.36, 0.38), "disk": (0.62, 0.64)}


def server_front(kind: str) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 12.0)
    c.paint(c.rect(0, 64, 0, 2) | c.rect(0, 64, 62, 64), CREAM, 9.0)  # its edges
    c.paint(c.rect(0, 6, 0, 64), BLUE, 7.0)  # the band at the top
    lamp_z = _SERVER_LAMP_Z[kind]
    v0, v1 = _front_v(lamp_z[1], 0.0, SERVER_TOP), _front_v(lamp_z[0], 0.0, SERVER_TOP)
    c.paint(c.rect(v0 - 2, v1 + 2, 6, 58), GREY, 3.0)  # the lamp panel
    for y, _, _, _ in _SERVER_LAMPS:
        u = _front_u(y, SERVER_HALF_WIDTH)
        c.paint(c.rect(v0, v1, u - 2, u + 2), GREY, 1.0)  # dark sockets
    if kind == "tape":
        glass = c.rect(8, 26, 6, 58)
        c.paint(glass, GREY, 2.5)  # smoked glass
        for cu in (20, 44):  # two reels (texels are tall here: ellipses wide)
            c.paint(c.ellipse(17, cu, 7, 11), WOOD, 3.0)  # tape on them
            c.paint(c.ellipse(17, cu, 3.5, 5), GREY, 9.0)  # the hubs
            c.paint(c.ellipse(17, cu, 1.2, 1.8), GREY, 2.0)
        c.paint(c.rect(8, 9, 6, 58), GREY, 6.0)  # a glint along the top
        for v in range(40, 60, 3):  # vents below
            c.paint(c.rect(v, v + 1, 10, 54), CREAM, 8.0)
    else:
        for top in (26, 38, 50):  # three drive drawers, each with a handle
            c.paint(c.rect(top, top + 10, 6, 58), CREAM, 10.5)
            c.paint(c.rect(top, top + 1, 6, 58), CREAM, 14.0)
            c.paint(c.rect(top + 4, top + 6, 26, 38), GREY, 4.0)
    c.paint(c.rect(61, 64, 2, 62), GREY, 2.0)  # the plinth
    return _texture(c)


def server_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 10.5)
    c.paint(c.rect(0, 6, 0, 64), BLUE, 6.0)
    for v in range(14, 50, 4):  # vents
        c.paint(c.rect(v, v + 1, 12, 52), CREAM, 7.0)
    return _texture(c)


def server_top() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), CREAM, 11.0)
    return _texture(c)


def _server(kind: str) -> tuple[Box, ...]:
    side, top = server_side(), server_top()
    cabinet = Box(
        (0.0, SERVER_DEPTH),
        (-SERVER_HALF_WIDTH, SERVER_HALF_WIDTH),
        (0.0, SERVER_TOP),
        (server_front(kind), side, side, side, top),
    )
    lamps = tuple(
        Box(
            (SERVER_DEPTH, SERVER_DEPTH + 0.005),
            (y - 0.012, y + 0.012),
            _SERVER_LAMP_Z[kind],
            (_SERVER_LAMP_TEXTURES[ramp],) * 5,
            glow=True,
            mains=True,
            indicator=True,
            blink=period,
            blink_phase=phase,
        )
        for y, period, phase, ramp in _SERVER_LAMPS
    )
    return (cabinet, *lamps)


_SERVER_LAMP_TEXTURES = {ramp: lamp(ramp) for ramp in (GREEN, ORANGE, BRICK)}
SERVER_MODELS = {f"server:{kind}": _server(kind) for kind in _SERVER_LAMP_Z}
