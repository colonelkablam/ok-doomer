"""Play: python -m ok_doomer.client for the start screen (single player,
join a game, your name). Straight in, for testing: a map path for
single-player on it (--mode solo|coop|deathmatch; --loadout caretaker|it_guy|newb
to start fully armed,
--level 2 or 3 with it), a generated floor (--storey 1, --seed 41327 for that
run's), or --connect HOST:PORT."""

import argparse
import logging
import os
import sys
from pathlib import Path

from ok_doomer.client.config import ClientConfig
from ok_doomer.client.discovery import find
from ok_doomer.shared.config import ConfigError, load_toml
from ok_doomer.shared.password import ENVIRONMENT
from ok_doomer.shared.weapons import MAX_LEVEL

# The rest of the game is imported inside main(), after the window's open:
# importing it bakes sprites and paints textures (seconds, the first run),
# and the loading screen (client/loading.py) should be up to say so.


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ok_doomer.client", description=__doc__)
    parser.add_argument("map", nargs="?", type=Path, help="play this map, no start screen")
    parser.add_argument(
        "--mode",
        help="solo, coop (alone, with classes) or deathmatch "
        "(default: solo; coop with a class's --loadout)",
    )
    parser.add_argument("--storey", help="play this generated floor (1 or 2), no start screen")
    parser.add_argument("--name", help="your name (default: the last you used)")
    parser.add_argument("--config", type=Path, help="TOML file overriding client settings")
    parser.add_argument(
        "--seed",
        type=int,
        help="with a map or --storey, the run's number, to play it again (default: by chance)",
    )
    parser.add_argument(
        "--loadout",
        metavar="CLASS",
        help="with a map, for testing: start as caretaker, it_guy or newb, "
        "with every weapon you may hold, full ammo, health, coffee and charge",
    )
    parser.add_argument(
        "--level",
        type=int,
        choices=range(1, MAX_LEVEL + 1),
        default=1,
        help="with --loadout, the level of every weapon",
    )
    parser.add_argument(
        "--tokens", type=int, default=0, help="with --loadout, upgrade tokens to spend"
    )
    parser.add_argument("--connect", metavar="HOST:PORT", help="join a server instead")
    parser.add_argument(
        "--password",
        help="with --connect, the server's password (better in the environment, "
        f"{ENVIRONMENT}: other users can see a command line)",
    )
    parser.add_argument("--find", action="store_true", help="list games on the LAN, and stop")
    parser.add_argument(
        "--check",
        action="store_true",
        help="start up as far as the start screen (load everything), and stop: tests a build",
    )
    parser.add_argument(
        "--no-predict", action="store_true", help="on a server: wait for it to move you"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.find:
        games = find()
        for game in games:
            print(game.describe())
        if not games:
            print("No games found on this network. (Is a server running? Wi-Fi guest")
            print("networks block this: join by address with --connect HOST:PORT.)")
        return 0

    try:
        config = load_toml(ClientConfig, args.config) if args.config else ClientConfig()
    except (OSError, ConfigError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if args.map is None and args.storey is None and not args.connect:
        from ok_doomer.client.loading import boot

        display = boot(config)  # the window, and everything slow, a line for each
        if display is None:
            return 0  # closed while loading
        if args.check:  # it all loaded: that's the test
            import pygame

            display.close()
            pygame.quit()
            return 0
        from ok_doomer.client.menu import start

        start(config, args.name, not args.no_predict, display)
        return 0

    from ok_doomer.client.app import run
    from ok_doomer.client.local import LocalSession
    from ok_doomer.client.network import JoinFailed, NetworkSession
    from ok_doomer.client.session import GameSession
    from ok_doomer.client.settings import load_name
    from ok_doomer.shared.mapfile import MapError, parse_map
    from ok_doomer.shared.modes import COOP, GAME_MODES, SOLO, supported_modes
    from ok_doomer.shared.roles import ROLES
    from ok_doomer.shared.seeds import new_seed
    from ok_doomer.shared.world import ModeNotSupported

    name = args.name or load_name()
    session: GameSession
    try:
        if args.connect:
            host, _, port = args.connect.rpartition(":")
            if not host or not port.isdigit():
                raise ConfigError("--connect wants HOST:PORT, e.g. 192.168.1.20:5029")
            password = args.password or os.environ.get(ENVIRONMENT) or None
            session = NetworkSession.join(host, int(port), name, not args.no_predict, password)
        else:
            seed = new_seed() if args.seed is None else args.seed
            if args.map:
                map_text = args.map.read_text(encoding="utf-8")
            else:
                role = args.loadout if args.loadout in ROLES else None
                map_text = _generated(seed, args.storey, args.mode, role)
            modes = supported_modes(parse_map(map_text))
            mode = args.mode or (modes[0] if modes else COOP.name)
            if not args.mode and mode == COOP.name and args.loadout in (None, "newb"):
                mode = SOLO.name  # alone, there are no classes: unless asked for
            session = LocalSession(map_text, name, mode, seed)
            if args.loadout is not None:
                from ok_doomer.shared.roles import loadout

                role = "" if args.loadout == "newb" else args.loadout
                loadout(session.player, role, GAME_MODES[mode].classes, args.level, args.tokens)
    except (OSError, MapError, ConfigError, ModeNotSupported, JoinFailed, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    try:
        run(session, config, session.spawn_angle())
    finally:
        session.close()
    return 0


def _generated(seed: int, storey: str, mode: str | None, role: str | None) -> str:
    """Run `seed`'s floor `storey`, stocked for playing it as `role` (None:
    alone, or with --mode coop, for both classes)."""
    from ok_doomer.shared.generator.floor import generate
    from ok_doomer.shared.generator.schedule import SCHEDULE, Team
    from ok_doomer.shared.mapfile import format_map

    if storey not in SCHEDULE:
        raise ValueError(f"no generated floor {storey!r} (there's {', '.join(SCHEDULE)})")
    team = Team((role,)) if role else Team() if mode == "coop" else Team(())
    logging.getLogger(__name__).info("run %d, floor %s", seed, storey)
    return format_map(generate(seed, storey, team).game_map)


if __name__ == "__main__":
    sys.exit(main())
