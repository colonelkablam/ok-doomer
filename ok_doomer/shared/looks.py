"""How a player looks: chosen on the menu, kept in your settings, sent to the
server as a few bytes (not pictures), passed to everyone in your player's
state. Each machine bakes the sprites for each look it meets (the client's
people.py turns a look's names into voxels and colours).

A look is a choice from each list in OPTIONS, packed as one string (`code`)
in OPTIONS' order, dot-separated: "1.quiff.dark.light.white.navy". Anything
not in a list (a typo, an older or newer client's option) reads as that
list's first, so a look can't break anyone's game.
"""

import random
from dataclasses import dataclass

# Each choice, in the order they're shown (the first is the default).
OPTIONS: dict[str, tuple[str, ...]] = {
    "body": ("1", "2"),  # body type: broader shoulders and a tie, or narrower and an open collar
    "hair": ("quiff", "short", "long", "bob", "bald"),
    "hair_colour": ("dark", "brown", "fair", "red", "grey"),
    "skin": ("light", "pale", "tan", "brown", "dark"),
    "top": ("white", "blue", "pink", "cream", "green", "grey"),
    "trousers": ("navy", "grey", "black", "brown"),
}


@dataclass(frozen=True, slots=True)
class Look:
    body: str = OPTIONS["body"][0]
    hair: str = OPTIONS["hair"][0]
    hair_colour: str = OPTIONS["hair_colour"][0]
    skin: str = OPTIONS["skin"][0]
    top: str = OPTIONS["top"][0]
    trousers: str = OPTIONS["trousers"][0]

    @property
    def code(self) -> str:
        return ".".join(getattr(self, name) for name in OPTIONS)

    def changed(self, name: str, step: int) -> "Look":
        """This look with choice `name` moved `step` along its list (round)."""
        choices = OPTIONS[name]
        now = choices.index(getattr(self, name))
        values = {n: getattr(self, n) for n in OPTIONS}
        values[name] = choices[(now + step) % len(choices)]
        return Look(**values)


DEFAULT = Look()


def parse(code: str) -> Look:
    """A look from its code; what's missing or unknown, the first choice."""
    parts = code.split(".") if isinstance(code, str) else []
    values = {}
    for i, (name, choices) in enumerate(OPTIONS.items()):
        given = parts[i] if i < len(parts) else ""
        values[name] = given if given in choices else choices[0]
    return Look(**values)


def random_look(rng: random.Random) -> Look:
    return Look(**{name: rng.choice(choices) for name, choices in OPTIONS.items()})
