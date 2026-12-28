"""The scoreboard (F2, and between deathmatch rounds): a small list in the top
right corner, over the game but out of its way, so you can play with it up.

Everyone in the game, best first (deathmatch: frags; the campaign: in the
order they joined, no frags), you marked with a >; over them the target
("FIRST TO 10"), all on one dark panel, so it reads over anything.
"""

import math

from ok_doomer.client import hud
from ok_doomer.client.hud import (
    DIM_COLOUR,
    NAME_COLOUR,
    TextStack,
    draw_panel,
    draw_text,
    text_width,
)
from ok_doomer.client.palette import U8Array
from ok_doomer.client.pixelart import FONT_5X7
from ok_doomer.shared.player import PlayerState

NAME_FITS = 10  # characters of a name
MARGIN = 4  # pixels from the frame's edges
LINE = 9  # pixels a line
PAD = 3  # pixels of panel round the words
GAP = 8  # pixels between the longest name and the frags


def score_lines(players: list[PlayerState], me: int, deathmatch: bool) -> list[tuple[str, str]]:
    """(name, frags) for everyone: deathmatch best first; you marked > ."""
    if deathmatch:
        players = sorted(players, key=lambda p: (-p.frags, p.id))
    out = []
    for p in players:
        mark = ">" if p.id == me else " "
        out.append((mark + p.name.upper()[:NAME_FITS], str(p.frags) if deathmatch else ""))
    return out


def draw_scoreboard(
    pixels: U8Array, players: list[PlayerState], me: int, deathmatch: bool, frag_limit: int
) -> None:
    """Top right, on one dark panel: the target, then a line a player."""
    w, _ = pixels.shape
    lines = score_lines(players, me, deathmatch)
    title = f"FIRST TO {frag_limit}" if deathmatch else "PLAYERS"
    names = max((text_width(n, FONT_5X7, 1) for n, _ in lines), default=0)
    frags = max((text_width(f, FONT_5X7, 1) for _, f in lines), default=0)
    inner = max(text_width(title, FONT_5X7, 1), names + (frags + GAP if frags else 0))
    right = w - MARGIN - PAD
    left = right - inner
    bottom = MARGIN + PAD + 6 + LINE + 2 + LINE * (len(lines) - 1)
    draw_panel(pixels, left - PAD, MARGIN, w - MARGIN, bottom + PAD + 1)
    row = MARGIN + PAD + 6

    outlined = hud.PANEL_STYLE != "solid"

    def text(words: str, x: float, colour: int) -> None:
        draw_text(pixels, words, FONT_5X7, x, row, panel=False, outline=outlined, centre=False,
                  colour=colour)  # fmt: skip

    text(title, right - text_width(title, FONT_5X7, 1), DIM_COLOUR)
    row += LINE + 2
    for name, score in lines:
        colour = NAME_COLOUR if name.startswith(">") else DIM_COLOUR
        text(name, left, colour)
        if score:
            text(score, right - text_width(score, FONT_5X7, 1), colour)
        row += LINE


def winner(players: list[PlayerState]) -> PlayerState | None:
    """Who won the round just over: the most frags (the first in, on a tie,
    as the server picks)."""
    return max(players, key=lambda p: (p.frags, -p.id), default=None)


def draw_run_over(pixels: U8Array, won: bool, over_in: float, scale: int = 1) -> None:
    """The campaign, the run over: lost (the team's lives gone), said across
    the middle; won, the HUD's banner says so (Hud.complete); and under
    either, when the next run starts."""
    w, h = pixels.shape
    line = 7 * scale
    again = f"NEW RUN IN {max(1, math.ceil(over_in))}"
    if won:
        draw_text(pixels, again, FONT_5X7, w / 2, h // 2 + 2 * line + 2, scale)
        return
    stack = TextStack(pixels)
    mid = h // 2 - 12
    mid += stack.text("NO LIVES LEFT", w / 2, mid, 2 * scale) + 1
    stack.text(again, w / 2, mid, scale)


def draw_round_over(
    pixels: U8Array, players: list[PlayerState], me: int, over_in: float, scale: int = 1
) -> None:
    """Between rounds, across the middle: who won, and when the next starts."""
    w, h = pixels.shape
    best = winner(players)
    if best is None:
        return
    title = "YOU WIN" if best.id == me else f"{best.name.upper()[:NAME_FITS]} WINS"
    mid = h // 2 - 12  # above the crosshair
    stack = TextStack(pixels)
    stack.text(title, w / 2, mid, 2 * scale)
    stack.text(f"NEXT ROUND IN {max(1, math.ceil(over_in))}", w / 2, mid + 7 * scale + 6, scale)
