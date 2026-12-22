"""Exit signs: green, always lit (the emergency lights), over the doors;
and display spotlights (the store cupboard's).

Part of the box models (ok_doomer/client/boxes/__init__.py says how
they work)."""

from ok_doomer.client.boxes.core import Box, _texture
from ok_doomer.client.palette import CREAM, GREEN, GREY
from ok_doomer.client.pixelart import FONT_3X5, Canvas

# --- Exit signs: the emergency lights ---------------------------------------------
# A green box over a main door, "EXIT" in white, lit from inside: on its own
# battery, so lit with or without power. It's also what lights the floor in
# a power cut (ok_doomer/client/lighting.py: a dim emergency light at the sign).
# Model x points out of the wall; the thing stands at the wall's face.

EXIT_SIGN_HALF_HEIGHT = 0.045  # walls: centred on EXIT_SIGN_HEIGHTS (shared/things.py)
EXIT_SIGN_HALF_WIDTH = 0.09  # cells (~49 cm wide, ~24 cm high)


def exit_sign_face() -> int:
    """White EXIT on green, a white border. Stretched over a box face about
    twice as wide as it is high, so texels are ~2:1 and the letters read
    wide (as real exit signs' do)."""
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREEN, 11.0)
    edge = c.rect(0, 64, 0, 64) & ~c.rect(4, 60, 2, 62)
    c.paint(edge, GREY, 15.0)
    # The tiny font, each of its pixels 3 texels across and 8 down: with the
    # face's stretch that's bold letters ~15 cm tall, like a real sign's.
    for i, ch in enumerate("EXIT"):
        for gy, row in enumerate(FONT_3X5[ch]):
            for gx, bit in enumerate(row):
                if bit == "#":
                    u0, v0 = 8 + i * 13 + gx * 3, 12 + gy * 8
                    c.paint(c.rect(v0, v0 + 8, u0, u0 + 3), GREY, 15.0)
    return _texture(c)


def exit_sign_side() -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), GREY, 12.0)
    return _texture(c)


def _exit_sign(middle: float) -> tuple[Box, ...]:
    face, side = _EXIT_FACE, _EXIT_SIDE
    w, h = EXIT_SIGN_HALF_WIDTH, EXIT_SIGN_HALF_HEIGHT
    z = (middle - h, middle + h)
    return (Box((0.0, 0.03), (-w, w), z, (face, side, side, side, side), glow=True),)


_EXIT_FACE, _EXIT_SIDE = exit_sign_face(), exit_sign_side()


# --- A display spotlight: a small black can on the ceiling ------------------------
# Its light is the light map's (client/lighting.py, Panel.pool); this is the
# lamp, a black can hanging just under the ceiling, its lens a glowing rim
# round its bottom (a box has no underside to light). The thing stands
# under it, on the floor: the can is drawn at the ceiling's height.
SPOT_HALF = 0.035  # cells: the can's half-width
SPOT_DROP = 0.08  # walls: how far it hangs below the ceiling


def _spotlight(ceiling: float) -> tuple[Box, ...]:
    can = _plain(GREY, 1.5)
    lens = _plain(CREAM, 15.0)
    h = (-SPOT_HALF, SPOT_HALF)
    rim = (-SPOT_HALF - 0.004, SPOT_HALF + 0.004)
    bottom = ceiling - SPOT_DROP
    return (
        Box(h, h, (bottom + 0.012, ceiling), (can,) * 5),
        Box(rim, rim, (bottom, bottom + 0.012), (lens,) * 5, glow=True),
    )


def _plain(ramp: int, shade: float) -> int:
    c = Canvas()
    c.paint(c.rect(0, 64, 0, 64), ramp, shade)
    return _texture(c)
