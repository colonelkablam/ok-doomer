"""Tips: what the game tells a new player once, at the moment it matters
(the user, 22 Dec 2026), in the message stack:

- the power's off (on arriving): turn it on to take the lift up; once a
  floor;
- a Newb near the class weapons (the store cupboard): pick a class (not alone:
  no classes there);
  once a game, as the next is;
- holding a weapon with a right-click: what it does (block, shove), once
  for each;
- there's a temp's contract on this floor (lives); once a floor;
- you have a token to spend: the upgrade key; once a game;
- beside a PC you can use (client/deskpc.py): tap E; once a game;
- a class with enough charge to go berserk: press Q (your binding).

`Tips.update` is a pure decision on what's known each frame, so it's
tested without a display; the game loop says what it returns.
"""

import math
from dataclasses import dataclass, field

from ok_doomer.client.deskpc import pc_at
from ok_doomer.shared.mapfile import GameMap
from ok_doomer.shared.player import PlayerState
from ok_doomer.shared.roles import NEWB, ROLES, role_of
from ok_doomer.shared.specials import BOOST_MIN
from ok_doomer.shared.weapons import WEAPONS

TIP_SECONDS = 6.0
CHOOSE_RANGE = 3.0  # cells from a class weapon's place: in the store cupboard


@dataclass(slots=True)
class Tips:
    special_keys: str  # "Q": how the help names the special's binding
    use_keys: str = "E"
    classes: bool = True  # are there classes (GameMode.classes)?
    upgrade_keys: str = "U"
    said: set[str] = field(default_factory=set)  # by kind

    def arrive(self) -> None:
        """A new floor: what's said once a floor may be again."""
        self.said -= {"power", "contract"}

    def update(
        self, game_map: GameMap, you: PlayerState | None, power: bool, contract: bool = False
    ) -> list[str]:
        """The tips to say now, each once (see above); `contract`: a
        temp's contract is still lying on this floor. The campaign's:
        the game loop asks only there."""
        out: list[str] = []

        def say(kind: str, text: str) -> None:
            if kind not in self.said:
                self.said.add(kind)
                out.append(text)

        if not power:
            say("power", "POWER'S OFF: TURN IT ON TO USE THE LIFT")
        if you is None or you.dead:
            return out
        if contract:
            say("contract", "FIND THE TEMP'S CONTRACT ON THIS FLOOR FOR MORE LIVES")
        if you.tokens:
            say("token", f"{self.upgrade_keys}: UPGRADE THE WEAPON IN YOUR HAND")
        if self.classes and you.role == NEWB and _near_class_weapon(game_map, you):
            weapons = (w for role in ROLES.values() for w in role.weapons[:1])
            names = " OR THE ".join(w.upper() for w in weapons)  # the signs name the classes
            say("class", f"PICK A CLASS: TAKE THE {names}")
        if pc_at(game_map, you, power) is not None:
            say("pc", f"TAP {self.use_keys}: USE THE PC")
        weapon = WEAPONS.get(you.weapon)
        if weapon is not None and weapon.alt:
            say(
                f"alt {weapon.name}",
                f"RIGHT CLICK: {weapon.alt.upper()} WITH {weapon.title.upper()}",
            )
        if you.role in ROLES and you.charge >= BOOST_MIN and not you.boosting:
            special = ROLES[you.role].special or "BERSERK"
            say("special", f"CHARGED: PRESS {self.special_keys} FOR {special}")
        return out


def _near_class_weapon(game_map: GameMap, you: PlayerState) -> bool:
    return any(
        role_of(t.type) is not None and math.hypot(t.x - you.x, t.y - you.y) < CHOOSE_RANGE
        for t in game_map.things
    )
