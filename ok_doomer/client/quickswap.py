"""Quick swap (GAME.md, "Quick swap"; the user, 31 Dec 2026): hold the key to
put the weapon in hand on it, up to two (a third takes the older one's
place); tap it to switch between them. Until two are chosen, a tap goes to
the one that is, or back to the weapon last in hand.

A tap counts as the key's let go: till then it may be a hold. The weapon's
asked for by name (PlayerInput.take) until it's in hand, so a slow
connection can't lose it or do it twice.
"""

from dataclasses import dataclass, field

from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.weapons import WEAPONS, held

HOLD_SECONDS = 0.6  # (0.35 was too quick: the user, 31 Dec 2026)
BAR_AFTER = 0.2  # held this long, its bar shows: a tap's gone by then
ASK_SECONDS = 1.0  # then give up: the server won't


@dataclass(slots=True)
class QuickSwap:
    chosen: list[str] = field(default_factory=list)  # the older first
    before: str = ""  # the weapon in hand before this one
    in_hand: str = ""
    down_at: float | None = None  # the key went down (None: up, or it's been a hold)
    held: bool = False
    want: str = ""
    want_until: float = 0.0
    said: str = ""  # news for the HUD: taken by `news`

    def update(self, now: float, key: bool, you: PlayerState | None, other: bool = False) -> str:
        """The key (held or not) this frame; `other`: a weapon key's pressed
        (it wins). The weapon to ask the server for ("" none)."""
        pressed, released, self.held = key and not self.held, self.held and not key, key
        if you is None or you.dead:
            self.down_at, self.want = None, ""
            return ""
        have = held(you.weapons)
        self.chosen = [w for w in self.chosen if w in have]  # (a new run: all gone)
        if you.weapon != self.in_hand:
            self.before, self.in_hand = self.in_hand, you.weapon
        if pressed:
            self.down_at = now
        if self.down_at is not None and key and now - self.down_at >= HOLD_SECONDS:
            self.down_at = None
            self._choose(you.weapon)
        if released and self.down_at is not None:
            self.down_at = None
            self.want, self.want_until = self._target(have), now + ASK_SECONDS
        if other or self.want == you.weapon or now >= self.want_until:
            self.want = ""
        return self.want

    def cancel(self) -> None:
        """The keyboard's gone elsewhere (chat, a menu): not a tap."""
        self.down_at, self.held, self.want = None, False, ""

    def holding(self, now: float) -> tuple[str, float] | None:
        """How far a hold has got, for its bar: (what, 0 to 1); None: no bar."""
        if self.down_at is None or now - self.down_at < BAR_AFTER:
            return None
        return "QUICK SWAP", min(1.0, (now - self.down_at) / HOLD_SECONDS)

    def news(self) -> str:
        said, self.said = self.said, ""
        return said

    def _choose(self, weapon: str) -> None:
        if weapon and weapon not in self.chosen:
            self.chosen = [*self.chosen, weapon][-2:]
        names = " + ".join(WEAPONS[w].title.removeprefix("the ").upper() for w in self.chosen)
        self.said = f"QUICK SWAP: {names}"

    def _target(self, have: list[str]) -> str:
        others = [w for w in self.chosen if w != self.in_hand]
        if self.before in others:
            return self.before
        if others:
            return others[0]
        return self.before if self.before in have else ""
