"""Flood limits: what the transport (server/net.py) holds a connection to
before and after it's joined. No sockets here, and the clock is passed
in, so all of it's tested without a network or waiting.

- `Bucket`: messages a second from one client. A token per message,
  refilled at the rate, up to a burst. Past it, messages are dropped
  quietly (a hitch, a backlog TCP delivers at once); past it by a second
  burst's worth, sending far over the rate for seconds, it's a flood and
  the client's disconnected.
- `Doorman`: connections. So many open from one address, so many still
  handshaking from anyone, and an address that's got the password wrong
  too often waits.
- `Quiet`: a refusal logged once a minute per address and reason, not
  once per attempt (a flood mustn't fill the disk with its log).

docs/DESIGN.md, Networking, "Password and flood limits".
"""

import math
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Literal

from ok_doomer.server.config import ServerConfig

Verdict = Literal["take", "drop", "flood"]


@dataclass(slots=True)
class Bucket:
    rate: float  # tokens a second
    burst: float  # tokens it holds, full
    now: float
    tokens: float = math.nan  # starts full

    def __post_init__(self) -> None:
        if math.isnan(self.tokens):
            self.tokens = self.burst

    def take(self, now: float) -> Verdict:
        """A message at time `now`: keep it, drop it, or it's a flood."""
        self.tokens = min(self.burst, self.tokens + (now - self.now) * self.rate)
        self.now = now
        self.tokens -= 1
        if self.tokens >= 0:
            return "take"
        if self.tokens < -self.burst:
            return "flood"
        return "drop"


@dataclass(slots=True)
class Doorman:
    config: ServerConfig
    open: Counter[str] = field(default_factory=Counter)  # connections by address
    pending: int = 0  # connections not yet joined (or refused)
    wrong: dict[str, deque[float]] = field(default_factory=dict)  # when, by address

    def admit(self, address: str) -> str | None:
        """A new connection from `address`: None, it's let in (and counted:
        `joined`, `closed`), or why not."""
        if self.open[address] >= self.config.per_address:
            return f"too many connections from your address ({self.config.per_address})"
        if self.pending >= self.config.max_pending:
            return "too many joining at once: try again in a moment"
        self.open[address] += 1
        self.pending += 1
        return None

    def joined(self) -> None:
        """An admitted connection's past the handshake (in, or refused)."""
        self.pending -= 1

    def closed(self, address: str, handshaking: bool) -> None:
        """An admitted connection's closed (`handshaking`: before `joined`)."""
        self.open[address] -= 1
        if self.open[address] <= 0:
            del self.open[address]
        if handshaking:
            self.pending -= 1

    def wrong_password(self, address: str, now: float) -> None:
        if len(self.wrong) > 1024:  # forget the stale (an address-hopping flood)
            for stale in list(self.wrong):
                self.locked_for(stale, now)
        self.wrong.setdefault(address, deque()).append(now)

    def locked_for(self, address: str, now: float) -> float:
        """Seconds until `address` may try a password again (0: now)."""
        times = self.wrong.get(address)
        if times is None:
            return 0.0
        window = self.config.wrong_password_window_seconds
        while times and now - times[0] >= window:
            times.popleft()
        if not times:
            del self.wrong[address]
            return 0.0
        if len(times) < self.config.wrong_passwords:
            return 0.0
        return times[-self.config.wrong_passwords] + window - now


@dataclass(slots=True)
class Quiet:
    """Has this (address, reason) been logged in the last `seconds`?"""

    seconds: float = 60.0
    last: dict[tuple[str, str], float] = field(default_factory=dict)

    def first(self, address: str, reason: str, now: float) -> bool:
        """True (and noted) if it's not been logged lately: log it."""
        if len(self.last) > 1024:  # forget the stale (an address-hopping flood)
            self.last = {k: t for k, t in self.last.items() if now - t < self.seconds}
        key = (address, reason)
        if now - self.last.get(key, -math.inf) < self.seconds:
            return False
        self.last[key] = now
        return True
