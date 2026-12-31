"""Your own shots, shown the moment you fire: weapon prediction.

As Quake III and Half-Life did: what you see of your own firing (the
swing, later the kick and the sound) plays on the click, without waiting
the round trip to the server; what it hit is never predicted (damage,
deaths and frags come only from the server). Other players' firing waits
for the server, as everything about them does.

The guess uses the server's own rules, so it's rarely wrong: a local
cooldown (the weapon's, from shared/weapons.py), never ahead of the
server's (`ready_in`: how long its last snapshot says until your weapon's
ready, which covers a switch or a weapon just picked up, and keeps held
fire in step with the server's). Each predicted shot waits for your
`Fired` from the server: that one isn't shown again. A `Fired` nothing
predicted (the guess said not yet) is shown when it comes; a predicted
shot the server never confirms (you died that tick) is forgotten after
CONFIRM_SECONDS. Right-click's shove is predicted the same way (a second
FirePrediction in the game loop, fed the presses and `alt_ready_in`).
"""

import math

CONFIRM_SECONDS = 0.5  # a predicted shot unconfirmed this long: the guess was wrong


class FirePrediction:
    def __init__(self) -> None:
        self.ready_at = -math.inf  # local time: when your weapon can next fire
        self.pending: list[float] = []  # predicted shots, oldest first: when

    def fire(self, now: float, held: bool, cooldown: float, ready_in: float) -> bool:
        """This frame: the fire button `held` with a weapon whose `cooldown`
        is this (seconds; 0: no weapon in hand), the server saying it's
        ready in `ready_in` seconds. True: show a shot now."""
        self.pending = [t for t in self.pending if now - t < CONFIRM_SECONDS]
        ready = max(self.ready_at, now + ready_in)
        if not held or cooldown <= 0.0 or now < ready:
            return False
        self.ready_at = now + cooldown
        self.pending.append(now)
        return True

    def recharge(self, now: float, cooldown: float, ready_in: float) -> float | None:
        """How far (0..1) to when it's ready again; None: it is."""
        left = max(self.ready_at - now, ready_in)
        return None if left <= 0.0 or cooldown <= 0.0 else max(0.0, 1.0 - left / cooldown)

    def confirmed(self) -> bool:
        """Your `Fired` came from the server. True: it was predicted (and
        shown); False: show it now."""
        if self.pending:
            self.pending.pop(0)
            return True
        return False
