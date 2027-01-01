"""Long work done a slice at a time, in a game that mustn't pause for it: a
floor made and checked while the one below is played (DESIGN.md, Runs).

Such work is a generator: it yields after each slice (half a millisecond or
so), and returns its answer. `yield from` one in another; `finish` does it
all at once. No threads: Python runs one at a time, and a busy one holds the
game up by several milliseconds at a go; nor another process: that would be
one more thing to start, in an installed game on three systems.
"""

from collections.abc import Generator
from typing import TypeVar

T = TypeVar("T")
Work = Generator[None, None, T]


def finish(work: Work[T]) -> T:
    """All that's left of `work`, now."""
    while True:
        try:
            next(work)
        except StopIteration as done:
            answer: T = done.value
            return answer
