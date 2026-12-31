"""The heads-up display: messages about what just happened, and the ID passes
the team holds. Drawn on the window, over the scaled-up 3D view.

What to say about an event (`message_for`) is a pure function, so it's tested
without a display; Hud only keeps messages on screen for a while and draws.
"""

import dataclasses
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from ok_doomer.client.palette import (
    BRICK,
    COLORMAP,
    CREAM,
    GREEN,
    GREY,
    LIGHT_LEVELS,
    OCHRE,
    ORANGE,
    U8Array,
    colour_index,
)
from ok_doomer.client.pixelart import FONT_3X5, FONT_5X7
from ok_doomer.client.render import Renderer
from ok_doomer.client.text import Font as Font
from ok_doomer.client.text import blit as _blit
from ok_doomer.client.text import drawable as _drawable
from ok_doomer.client.text import placed as _placed
from ok_doomer.client.text import text_mask as text_mask
from ok_doomer.client.text import text_width as text_width
from ok_doomer.shared.building import floor_name
from ok_doomer.shared.dispensers import DISPENSERS
from ok_doomer.shared.enemies import Enemy
from ok_doomer.shared.events import (
    BoostEnded,
    BoostRefused,
    BoostStarted,
    Chat,
    CubicleDoorUsed,
    Died,
    Dispensed,
    DoorLocked,
    Event,
    LevelComplete,
    LifeGained,
    LiftCalled,
    LiftNoPower,
    LiftWaiting,
    PassPickedUp,
    PlayerJoined,
    PlayerLeft,
    PlayersHere,
    Refreshed,
    SwitchThrown,
    TokensGained,
    Upgraded,
    WeaponPickedUp,
)
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.roles import ROLES
from ok_doomer.shared.specials import BOOST_MIN
from ok_doomer.shared.weapons import at_level, called

MESSAGE_SECONDS = 3.0
CHAT_SECONDS = 8.0  # chat stays longer: it's read, not glanced at
MAX_MESSAGES = 6  # shown at once, stacked (the default: RenderConfig.max_messages)
MESSAGE_WIDTH = 0.42  # of the view: short of the crosshair and the middle
TITLE_SECONDS = 3.0  # a floor's name, as you arrive on it
# What happens to you alone: your HUD tells you, nobody else's does (the
# console tells everyone everything).
PERSONAL = (
    Dispensed,
    Refreshed,
    BoostStarted,
    BoostEnded,
    BoostRefused,
    DoorLocked,
    CubicleDoorUsed,
    LiftNoPower,
    LiftCalled,
    WeaponPickedUp,
    Upgraded,
)


def news_for(event: Event, me: int, names: Mapping[int, str]) -> str | None:
    """What your HUD says of an event: yours, or the team's. Another
    player's use of a door or the cooler isn't news to you; their finding
    a pass is (the team holds it), by name; joining, leaving and the power
    are everyone's."""
    who = getattr(event, "player_id", None)
    if isinstance(event, PassPickedUp) and who != me:
        return f"{names.get(event.player_id, 'Someone')} got the {event.colour} pass"
    if isinstance(event, LifeGained) and who != me:
        name = names.get(event.player_id, "Someone")
        return f"{name} got a temp's contract: {_more(event)}"
    if isinstance(event, PERSONAL) and who != me:
        return None
    if isinstance(event, PlayerLeft) and event.reason == "reconnected":
        return None  # "rejoined" follows at once: that's the news
    if isinstance(event, Died):
        return death_news(event, me)
    return message_for(event)


def _more(event: LifeGained) -> str:
    lives = "life" if event.gained == 1 else "lives"
    return f"{event.gained} more {lives}, {event.lives} left"


def death_news(event: Died, me: int) -> str:
    """A death, as you hear it: yours, by you, or someone else's."""
    if event.player_id == me:
        if event.by == me:
            return "You killed yourself"
        return f"{_killer(event)} killed you" if event.by_name else "You died"
    if event.by == me:
        return f"You killed {event.name}"
    if event.by == event.player_id:
        return f"{event.name} killed themselves"
    return f"{_killer(event)} killed {event.name}" if event.by_name else f"{event.name} died"


def _killer(event: Died) -> str:
    """Who did it, starting a sentence: a player's name as they typed it;
    no player's (`by` 0: an enemy, "an Office Drone") capitalised."""
    if event.by:
        return event.by_name
    return event.by_name[:1].upper() + event.by_name[1:]


def console_line(event: Event, names: Mapping[int, str]) -> str:
    """An event for the console (debugging): everyone's, with who did it,
    and the ones the HUD never shows too."""
    text = message_for(event)
    if text is None:
        fields = {f.name: getattr(event, f.name) for f in dataclasses.fields(event)}
        fields.pop("tick")
        fields.pop("player_id", None)
        text = type(event).__name__ + "".join(f" {k}={v}" for k, v in fields.items())
    who = getattr(event, "player_id", None)
    if who is None or isinstance(event, PlayerJoined | PlayerLeft | Chat | Died):
        return f"[{event.tick}] {text}"
    return f"[{event.tick}] {names.get(who, f'player {who}')}: {text}"


def message_colour(event: Event) -> int:
    if refusal(event):
        return NO_COLOUR
    people = isinstance(event, Chat | PlayerJoined | PlayerLeft | PlayersHere | Died)
    return PEOPLE_COLOUR if people else NAME_COLOUR


CROSSHAIR = 3  # pixels from the middle to each arm's end


def draw_crosshair(pixels: U8Array) -> None:
    """A small cross in the middle of the view: four arms, the centre left
    clear (so what you aim at shows), in the HUD's green."""
    w, h = pixels.shape
    cx, cy = w // 2, h // 2
    for d in range(2, CROSSHAIR + 1):
        for x, y in ((cx + d, cy), (cx - d, cy), (cx, cy + d), (cx, cy - d)):
            pixels[x, y] = NAME_COLOUR


def draw_recharge(pixels: U8Array, done: float | None, scale: int = 1) -> None:
    """Under the crosshair, a thin strip filling (0 to 1) until right-click's
    shove is ready again, then gone (None)."""
    if done is None:
        return
    w, h = pixels.shape
    width, row = 20 * scale, h // 2 + CROSSHAIR + 3
    left = w // 2 - width // 2
    pixels[left - 1 : left + width + 1, row - 1 : row + scale + 1] = NAME_BACK
    pixels[left : left + round(width * min(1.0, done)), row : row + scale] = NAME_COLOUR


def message_for(event: Event) -> str | None:
    if isinstance(event, Dispensed):
        name = DISPENSERS[event.dispenser].name
        name = name[0].upper() + name[1:]
        if event.amount:
            return f"+{event.amount} {event.meter}"
        if event.reason == "no power":
            return f"{name} has no power"
        if event.reason == "empty":
            return f"{name} has nothing left for you"
        return f"{event.meter.capitalize()} full"
    if isinstance(event, BoostStarted):
        return f"{ROLES[event.role].special}! Double damage"
    if isinstance(event, BoostEnded):
        return f"{ROLES[event.role].special} is over"
    if isinstance(event, BoostRefused):
        return f"Not enough charge: {event.charge} of {BOOST_MIN}"
    if isinstance(event, Refreshed):  # a meter, or ammo (staples)
        return f"+{event.amount} {event.meter}" if event.amount else None
    if isinstance(event, PassPickedUp):
        return f"{event.colour.capitalize()} pass"
    if isinstance(event, WeaponPickedUp):
        if event.became:
            return f"You're {ROLES[event.became].title} now"
        name = called(event.weapon, 1)
        return name[0].upper() + name[1:]
    if isinstance(event, Upgraded):  # Nail gun II: goes through one into the next
        name = called(event.weapon, event.level)
        about = at_level(event.weapon, event.level).blurb.lower()
        return f"{name[0].upper()}{name[1:]}: {about}"
    if isinstance(event, TokensGained):
        return "The boss is beaten: an upgrade token each"
    if isinstance(event, DoorLocked):
        return f"You need the {event.lock} pass"
    if isinstance(event, LifeGained):
        return f"A temp's contract: {_more(event)}"
    if isinstance(event, SwitchThrown) and event.flag == "power":
        return "The power is back on"
    if isinstance(event, CubicleDoorUsed) and event.engaged:
        return "Engaged: someone's in there"
    if isinstance(event, LiftNoPower):
        return "The lift has no power"
    if isinstance(event, LiftWaiting):
        need = "needs" if len(event.names) == 1 else "need"
        return f"The lift's waiting: {', '.join(event.names)} {need} a class"
    if isinstance(event, LiftCalled):
        return "The lift's on its way"
    if isinstance(event, Chat):
        return f"{event.name}: {event.text}"
    if isinstance(event, Died):
        return death_news(event, 0)  # nobody's point of view: names all round
    if isinstance(event, PlayerJoined):
        return f"{event.name} {'rejoined' if event.rejoined else 'joined'}"
    if isinstance(event, PlayersHere):
        return "Here: " + ", ".join(event.names)
    if isinstance(event, PlayerLeft):
        return f"{event.name} {_LEFT.get(event.reason, 'left')}"
    return None


def refusal(event: Event) -> bool:
    """Is it the game telling you no (locked, empty, full, no power)?"""
    if isinstance(event, Dispensed):
        return not event.amount
    return isinstance(event, DoorLocked | LiftNoPower | LiftWaiting | BoostRefused)


# How someone left, as the HUD says it.
_LEFT = {
    "left": "left",
    "quit": "left",
    "timed out": "timed out",
    "disconnected": "lost connection",
    "too far behind": "lost connection",
}


NAME_DISTANCE = 12.0  # cells: further off, no name over their head
NAME_GAP = 2  # frame pixels between the name and the top of what's seen of them
MIN_SEEN = 6  # frame pixels of someone showing before they get a name


@dataclass(frozen=True, slots=True)
class NameTag:
    """A name to draw over someone's head: (column, row) in the frame, the
    bottom middle of the text."""

    name: str
    column: float
    row: float


def name_tags(renderer: Renderer, people: list[tuple[str, float, float]]) -> list[NameTag]:
    """Names for the people the frame just rendered shows (name, x, y): over
    the top of what's seen of them, if enough is, and they're near enough.
    The renderer knows what it drew of each (Renderer.seen), after walls and
    desks hid their parts: so someone behind a counter gets a name only if
    their head shows over it, and the name sits on it."""
    tags = []
    for name, x, y in people:
        seen = renderer.seen.get((x, y))
        if seen is None or seen.pixels < MIN_SEEN or seen.depth > NAME_DISTANCE:
            continue
        tags.append(NameTag(name, seen.column, seen.top - NAME_GAP))
    return tags


NAME_COLOUR = colour_index(GREEN, 15)  # phosphor green, the brightest the palette has
DIM_COLOUR = colour_index(GREEN, 9)  # green, not lit up: menu items not selected
# Messages by what they are (the user, 27 Dec 2026): what you got and what
# happened, green; no, red; people (chat, who's here, deaths), cream; what
# to do next, amber, on a line of its own.
NO_COLOUR = colour_index(BRICK, 14)
PEOPLE_COLOUR = colour_index(CREAM, 14)
HINT_COLOUR = colour_index(OCHRE, 14)
NAME_BACK = colour_index(GREY, 0)  # black: an outline, or a panel behind

# What's behind the words: "shade" (the game darkened, seen through, and
# each letter outlined in black), "outline" (just the outline), "solid"
# (black).
PANEL_STYLE = "shade"
SHADE = LIGHT_LEVELS * 15 // 32  # a shaded panel: the game this far towards black


BOSS_BAR = colour_index(BRICK, 12)  # a boss's health: red
BOSS_RAGE = colour_index(ORANGE, 14)  # enraged: hotter
BOSS_FREEZE = colour_index(GREEN, 13)  # until it can be frozen again
BOSS_BAR_EMPTY = colour_index(GREY, 3)
BOSS_BAR_WIDTH = 160  # pixels, before scaling


def draw_boss_bar(
    pixels: U8Array, boss: Enemy | None, scale: int = 1, recharge: float | None = None
) -> None:
    """The boss you're fighting, across the top of the view: its title, and
    under it its health as a long bar (red; orange once enraged). Under
    that, once a floppy's frozen it, a thin green strip filling (`recharge`,
    0 to 1) until it can be frozen again, then gone (None)."""
    if boss is None:
        return
    w, _ = pixels.shape
    title = boss.kind.title.removeprefix("the ").upper()
    line = 7 * scale
    draw_text(pixels, title, FONT_5X7, w / 2, 3 * scale + line, scale)
    width = min(w - 16, BOSS_BAR_WIDTH * scale)
    left, row, tall = (w - width) // 2, 5 * scale + line, 3 * scale
    pixels[left - 1 : left + width + 1, row - 1 : row + tall + 1] = NAME_BACK
    pixels[left : left + width, row : row + tall] = BOSS_BAR_EMPTY
    share = max(0.0, boss.health / max(1, boss.max_health))
    pixels[left : left + round(width * share), row : row + tall] = (
        BOSS_RAGE if boss.enraged else BOSS_BAR
    )
    if recharge is None:
        return
    row += tall + 1
    pixels[left - 1 : left + width + 1, row : row + scale + 1] = NAME_BACK
    pixels[left : left + width, row : row + scale] = BOSS_BAR_EMPTY
    pixels[left : left + round(width * min(1.0, recharge)), row : row + scale] = BOSS_FREEZE


def draw_offer(pixels: U8Array, lines: Sequence[str], scale: int = 1) -> None:
    """What a token would do (client/upgrade.py), over the middle of the view."""
    w, h = pixels.shape
    for i, line in enumerate(reversed(lines)):
        draw_text(pixels, line, FONT_5X7, w / 2, h * 2 // 5 - i * 9 * scale, scale)


def draw_panel(pixels: U8Array, left: int, top: int, right: int, bottom: int) -> None:
    """A panel behind words, [left, right) x [top, bottom), clipped to the
    frame, in PANEL_STYLE ("outline": nothing)."""
    w, h = pixels.shape
    left, top, right, bottom = max(0, left), max(0, top), min(w, right), min(h, bottom)
    if left >= right or top >= bottom or PANEL_STYLE == "outline":
        return
    region = pixels[left:right, top:bottom]
    region[:] = NAME_BACK if PANEL_STYLE == "solid" else COLORMAP[SHADE][region]


def draw_name_tags(
    pixels: U8Array, tags: list[NameTag], scale: int = 1, panel: bool = True
) -> None:
    """Names into the frame (palette indices, [column][row]), before it's
    scaled up, so they're chunky pixels like the rest: the 3x5 font in
    phosphor green, on a black panel (or outlined), the bottom middle of
    each at its tag's (column, row)."""
    for tag in tags:
        draw_text(pixels, tag.name, FONT_3X5, tag.column, round(tag.row) - 1, scale, panel)


def draw_text(
    pixels: U8Array,
    text: str,
    font: Font,
    column: float,
    bottom: int,
    scale: int = 1,
    panel: bool = True,
    centre: bool = True,
    colour: int = NAME_COLOUR,
    outline: bool = True,
) -> int:
    """`text` into the frame in `font` (capitals; what it can't draw, a
    space), phosphor green on a black panel (or outlined, or bare): centred on
    `column` (or starting at it), its last row at `bottom`. How tall it
    came out, panel and all (0: nothing)."""
    text = _drawable(text, font)
    if not text:
        return 0
    w, h = pixels.shape
    glyphs = text_mask(text, font, scale)
    tw, th = glyphs.shape
    left, top = _placed(tw, th, column, bottom, centre)
    border = 1
    back = np.ones((tw + 2 * border, th + 2 * border), dtype=bool)
    if not panel and not outline:  # just the letters
        _blit(pixels, glyphs, left, top, colour, w, h)
        return int(th)
    if panel and PANEL_STYLE != "solid":
        draw_panel(pixels, left - border, top - border, left + tw + border, top + th + border)
        panel = False  # and the letters outlined, over it
    if not panel:  # just round the letters: grow them by a pixel
        back = np.zeros_like(back)
        for du in (0, 1, 2):
            for dv in (0, 1, 2):
                back[du : du + tw, dv : dv + th] |= glyphs
    _blit(pixels, back, left - border, top - border, NAME_BACK, w, h)
    _blit(pixels, glyphs, left, top, colour, w, h)
    return int(th) + 2 * border


Box = tuple[int, int, int, int]  # left, top, right, bottom: [left, right) x [top, bottom)


def text_box(
    text: str, font: Font, column: float, bottom: int, scale: int = 1, centre: bool = True
) -> Box | None:
    """Where draw_text's panel for `text` goes (None: nothing to draw)."""
    text = _drawable(text, font)
    if not text:
        return None
    tw, th = text_width(text, font, scale), len(next(iter(font.values()))) * scale
    left, top = _placed(tw, th, column, bottom, centre)
    return left - 1, top - 1, left + tw + 1, top + th + 1


class TextStack:
    """Lines of words one over another whose panels join: the gap between a
    line's panel and the one before is shaded too, as wide as both span, so
    a stack of messages reads as one shaded block (the spacing kept)."""

    def __init__(self, pixels: U8Array) -> None:
        self.pixels = pixels
        self._last: Box | None = None

    def text(
        self,
        text: str,
        column: float,
        bottom: int,
        scale: int = 1,
        centre: bool = True,
        colour: int = NAME_COLOUR,
        font: Font = FONT_5X7,
    ) -> int:
        """draw_text, joined to the line before. How tall it came out."""
        box = text_box(text, font, column, bottom, scale, centre)
        if box is not None and self._last is not None:
            left, right = max(box[0], self._last[0]), min(box[2], self._last[2])
            if box[1] >= self._last[3]:  # under the last
                draw_panel(self.pixels, left, self._last[3], right, box[1])
            elif box[3] <= self._last[1]:  # over it
                draw_panel(self.pixels, left, box[3], right, self._last[1])
        drawn = draw_text(self.pixels, text, font, column, bottom, scale, centre=centre,
                          colour=colour)  # fmt: skip
        if box is not None:
            self._last = box
        return drawn


def wrap(text: str, font: Font, width: int, scale: int = 1) -> list[str]:
    """Lines of `text`, broken between words, each no wider than `width`
    pixels (a word longer than that goes alone)."""
    lines: list[str] = []
    for word in text.split():
        if lines and text_width(f"{lines[-1]} {word}", font, scale) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


class Hud:
    def __init__(self, max_messages: int = MAX_MESSAGES) -> None:
        self.max_messages = max_messages
        self._messages: list[tuple[str, float, int]] = []  # (text, until, colour), oldest first
        self._hints: list[tuple[str, float]] = []  # what to do: (text, until)
        self.complete = False  # the top floor built is done: a banner until the next run
        self._storey = "G"
        self._title: tuple[str, str] | None = None  # a floor's name, on arrival
        self._title_until = 0.0
        self.killed_by = ""  # your last death: who did it ("" nobody, or yourself)

    def arrive(self, game_map: GameMap, now: float) -> None:
        """A floor's begun: its name for a few seconds."""
        self._storey = game_map.storey
        self._title = (floor_name(game_map.storey), game_map.name)
        self._title_until = now + TITLE_SECONDS
        self._messages, self._hints = [], []
        self.complete = False

    def handle(
        self,
        events: Iterable[Event],
        now: float,
        me: int | None = None,
        names: Mapping[int, str] | None = None,
    ) -> None:
        """Take this frame's events: each message shows for MESSAGE_SECONDS,
        the latest `max_messages` stacked (two players joining at once: both).
        `me`: you, so others' doings aren't your news (`news_for`); None:
        every message."""
        for event in events:
            if isinstance(event, LevelComplete) and event.next_floor is None:
                self.complete = True  # the top of what's built
            if isinstance(event, Died) and event.player_id == me:
                self.killed_by = event.by_name if event.by != me else ""
            text = message_for(event) if me is None else news_for(event, me, names or {})
            if text is not None:
                seconds = CHAT_SECONDS if isinstance(event, Chat) else MESSAGE_SECONDS
                self._messages.append((text, now + seconds, message_colour(event)))
        self._messages = [m for m in self._messages if m[1] > now][-self.max_messages :]

    def say(self, text: str, now: float, seconds: float = MESSAGE_SECONDS) -> None:
        """A hint: the game's own words (not an event's), for `seconds`, on
        a line of its own that no message can push off."""
        self._hints = [h for h in self._hints if h[1] > now and h[0] != text]
        self._hints.append((text, now + seconds))

    def messages(self, now: float) -> list[str]:
        """What's showing, oldest first (`hints`, apart)."""
        return [text for text, until, _ in self._messages if now < until]

    def hints(self, now: float) -> list[str]:
        return [text for text, until in self._hints if now < until]

    def draw_frame(self, pixels: U8Array, now: float, scale: int = 1) -> None:
        """All the HUD's words, into the frame before it's scaled up, in the
        5x7 font, green on shaded panels, joined (`scale`: messages and small lines;
        titles twice that): the "complete" banner across the middle, or a
        floor's name on arrival; the messages down the left, clear of what
        you're fighting."""
        w, h = pixels.shape
        big = 2 * scale
        line = 7 * scale  # rows of a line of small text
        if self.complete:
            mid = h // 2
            pixels[:, mid - 3 * line : mid + 3 * line] = NAME_BACK  # a black band
            done = f"{floor_name(self._storey)} COMPLETE"
            draw_text(pixels, done, FONT_5X7, w / 2, mid - line // 2, big)
            draw_text(pixels, "More floors to come", FONT_5X7, w / 2, mid + line, scale)
        row = h // 6  # the top of what's next
        stack = TextStack(pixels)  # the title and messages: one shaded block
        if not self.complete and self._title is not None and now < self._title_until:
            storey, name = self._title
            row += stack.text(storey, w / 2, row + 2 * line, big) + 1
            if name.upper() != storey.upper():  # "FLOOR 1", "SALES FLOOR"; not twice
                stack.text(name, w / 2, row + line, scale)
        # Bottom left, over the line where chat's typed: the hints, staying
        # put, and the messages stacked over them, the newest lowest.
        shown = [(text, colour) for text, until, colour in self._messages if now < until]
        row = h - 4 - (line + 5)
        for block in ([(text, HINT_COLOUR) for text in self.hints(now)], shown):
            stack = TextStack(pixels)
            for text, colour in reversed(block):
                for part in reversed(wrap(text, FONT_5X7, round(w * MESSAGE_WIDTH), scale)):
                    row -= stack.text(part, 4, row, scale, centre=False, colour=colour) + 1
            row -= 3 * scale if block else 0

    def draw_status(
        self,
        pixels: U8Array,
        you: PlayerState | None,
        respawn_in: float | None,
        scale: int = 1,
        rummaging: tuple[str, float] | None = None,
        lives: int | None = None,
    ) -> None:
        """Over the 3D view (`pixels`): alive, a crosshair; dead, who
        killed you, the countdown to coming back, and the team's lives left
        (None: not counted), across the middle.
        Your meters are on the status bar (client/statusbar.py)."""
        if you is None:
            return
        w, h = pixels.shape
        line = 7 * scale
        if respawn_in is None:
            draw_crosshair(pixels)
        if respawn_in is None and rummaging is not None:  # holding E: how far it's got
            doing, done = rummaging
            top = h // 2 + 12 * scale
            TextStack(pixels).text(f"{doing}...", w / 2, top, scale)
            width, row = 40 * scale, top + line // 2 + 3
            left = w // 2 - width // 2
            pixels[left - 1 : left + width + 1, row - 1 : row + 2 * scale + 1] = NAME_BACK
            pixels[left : left + round(width * done), row : row + 2 * scale] = NAME_COLOUR
        if respawn_in is not None:
            mid = h // 2
            title = f"KILLED BY {self.killed_by}" if self.killed_by else "YOU DIED"
            stack = TextStack(pixels)
            fits = text_width(title, FONT_5X7, 2 * scale) <= w  # (else it's cut at both ends)
            stack.text(title, w / 2, mid, 2 * scale if fits else scale)
            row = mid + line + 6
            row += stack.text(f"BACK IN {max(1, math.ceil(respawn_in))}", w / 2, row, scale) + 1
            if lives is not None:
                left = "LAST LIFE" if lives == 1 else f"{lives} LIVES LEFT"
                stack.text(left, w / 2, row, scale)
