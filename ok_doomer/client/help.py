"""F1 in a game: the controls.

Over the game, darkened: CONTROLS (from your key bindings, so it's right
when they're changed; the keys the game loop fixes, F1, Tab and so on,
too). Who's playing is the scoreboard's (F3, client/scoreboard.py). The
game goes on behind it (it's not a pause); F1 again puts it away. A game starts by saying it's
there (`hint`).
"""

from ok_doomer.client.config import ControlsConfig
from ok_doomer.client.hud import DIM_COLOUR, NAME_COLOUR, draw_text
from ok_doomer.client.palette import COLORMAP, LIGHT_LEVELS, U8Array
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.shared.specials import BOOST_MIN

HINT_SECONDS = 6.0
DARKEN = LIGHT_LEVELS * 5 // 8  # the game behind, this far towards black
_KEY_NAMES = {"left ctrl": "CTRL", "space": "SPACE", "up": "UP", "down": "DOWN", "`": "BACKQUOTE"}


def key_name(name: str) -> str:
    """A key binding as the help shows it (the font has capitals only)."""
    return _KEY_NAMES.get(name, name.upper())


def _keys(names: tuple[str, ...]) -> str:
    return " / ".join(key_name(n) for n in names)


def hint(c: ControlsConfig) -> str:
    """What a game starts by saying: how to see the controls."""
    return f"PRESS {_keys(c.help)} FOR CONTROLS" if c.help else ""


def control_lines(c: ControlsConfig) -> list[tuple[str, str]]:
    """(what, keys) for each control, in the order they matter."""
    move = " ".join(key_name(k[0]) for k in (c.forward, c.strafe_left, c.back, c.strafe_right))
    weapons = f"{key_name(c.weapons[0])}-{key_name(c.weapons[-1])}" if c.weapons else "-"
    fire = " / ".join(["LEFT MOUSE", *(key_name(k) for k in c.fire)])
    return [
        ("MOVE", move),
        ("LOOK", "MOUSE"),
        ("TURN", _keys((*c.turn_left, *c.turn_right)) or "-"),
        ("FIRE", fire),
        ("BLOCK / SHOVE", " / ".join(["RIGHT MOUSE", *(key_name(k) for k in c.alt)])),
        ("WEAPON", weapons),
        ("QUICK SWAP", f"{_keys(c.swap) or '-'}  (HOLD: PUT WEAPON ON IT)"),
        ("UPGRADE", f"{_keys(c.upgrade) or '-'}  (WITH A TOKEN)"),
        ("USE", _keys(c.use)),
        ("SPECIAL", f"{_keys(c.boost) or '-'}  (WITH {BOOST_MIN} CHARGE)"),
        ("CHARGE", f"HOLD {_keys(c.use) or '-'} AT A TAGGED THING"),
        ("JUMP", _keys(c.jump)),
        ("CROUCH", _keys(c.crouch)),
        ("CHAT", _keys(c.chat)),
        ("MAP", f"{_keys(c.automap) or '-'}  (ZOOM - +)"),
        ("MENU", "ESC"),
        ("FULL SCREEN", "F11"),
        ("SCOREBOARD", _keys(c.scoreboard) or "-"),
        ("STATS", _keys(c.stats) or "-"),
        ("CONSOLE", _keys(c.console) or "-"),
        ("ENEMY AI", _keys(c.ai) or "-"),
        ("THIS HELP", _keys(c.help) or "-"),
    ]


LINE = 8  # rows a line: they must all fit (tests/test_help.py)
KEYS = 84  # columns from what it is to its keys


def draw_help(pixels: U8Array, controls: ControlsConfig) -> None:
    """The game darkened; CONTROLS down the middle."""
    pixels[:] = COLORMAP[DARKEN][pixels]
    w, _ = pixels.shape
    left = w // 2 - 124

    def text(words: str, x: float, bottom: int, colour: int = NAME_COLOUR) -> None:
        draw_text(pixels, words, FONT_5X7, x, bottom, 1, panel=False, centre=False, colour=colour)

    row = 14
    text("CONTROLS", left, row)
    for what, keys in control_lines(controls):
        row += LINE
        text(what, left, row, DIM_COLOUR)
        text(keys, left + KEYS, row)
