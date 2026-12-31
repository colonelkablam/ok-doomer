"""Spending an upgrade token (GAME.md, "Upgrade tokens"): the first press of
the key shows what the weapon in hand would become and what it costs; a
second, while that's up, buys it. The server does the buying
(shared/tokens.py): this only decides when to ask.
"""

from dataclasses import dataclass

from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.tokens import COST, next_level
from ok_doomer.shared.weapons import at_level, called

SHOWN_SECONDS = 5.0


@dataclass(slots=True)
class Upgrading:
    keys: str = "U"  # how the binding's written
    until: float = 0.0
    about: tuple[str, int | None] = ("", None)  # the weapon and level it's showing
    held: bool = False  # last frame's key
    buying: bool = False  # this press is a yes, till it's let go

    def update(self, now: float, key: bool, you: PlayerState | None) -> bool:
        """The key (held or not) this frame: does the server hear of it?"""
        pressed, self.held = key and not self.held, key
        if you is None or you.dead:
            self.until, self.buying = 0.0, False
            return False
        now_about = (you.weapon, next_level(you))
        if now_about != self.about:  # bought, or another weapon in hand
            self.until = 0.0
        if pressed:
            level = now_about[1]
            afford = level is not None and you.tokens >= COST[level]
            self.buying = now < self.until and afford
            if not self.buying:
                self.until, self.about = now + SHOWN_SECONDS, now_about
        self.buying = self.buying and key
        return self.buying

    def lines(self, now: float, you: PlayerState | None) -> list[str]:
        """What to show over the view (nothing: [])."""
        if you is None or now >= self.until:
            return []
        weapon, level = self.about
        if level is None:
            name = called(weapon, you.levels.get(weapon, 1)).upper()
            return [name, "CAN'T BE UPGRADED" if weapon == "fists" else "FULLY UPGRADED"]
        cost = COST[level]
        price = f"{cost} TOKEN" + "S" * (cost > 1)
        offer = f"{self.keys} AGAIN: {price} OF YOUR {you.tokens}"
        if you.tokens < cost:
            offer = f"COSTS {price}: YOU HAVE {you.tokens or 'NONE'}"
        return [called(weapon, level).upper(), at_level(weapon, level).blurb, offer]
