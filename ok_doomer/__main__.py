"""One door in, for installed builds (packaging/): `ok-doomer` is the
game, `ok-doomer server ...` the dedicated server, `ok-doomer bot ...`
a bot client. From a checkout, `python -m ok_doomer.client` and the rest
still work as they always have; this is the same thing with a word first."""

import sys
from collections.abc import Callable

Main = Callable[[list[str] | None], int]
COMMANDS = ("client", "server", "bot")


def pick(argv: list[str]) -> tuple[str, list[str]]:
    """Which program, and its arguments: the first word if it names one,
    else the client with everything."""
    if argv and argv[0] in COMMANDS:
        return argv[0], argv[1:]
    return "client", argv


def main(argv: list[str] | None = None) -> int:
    command, rest = pick(sys.argv[1:] if argv is None else argv)
    program: Main
    if command == "server":
        from ok_doomer.server.__main__ import main as program
    elif command == "bot":
        from ok_doomer.bot.__main__ import main as program
    else:
        from ok_doomer.client.__main__ import main as program
    return program(rest)


if __name__ == "__main__":
    sys.exit(main())
