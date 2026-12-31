# OK Doomer

A Doom-style LAN shooter set in a 1980s office block: fight haywire
photocopiers and angry bosses among beige PCs and water coolers, as the IT
Guy, the Caretaker or the Temp. Python, raycast rendering with pygame-ce, an
authoritative server on a Raspberry Pi, co-op and deathmatch, and a level
editor.

- Setting, characters, enemies, furniture: [docs/GAME.md](docs/GAME.md)
- Engine, code design and milestones: [docs/DESIGN.md](docs/DESIGN.md)

Current state: single-player on the ground floor: a two-storey glazed lobby
with the main doors, a reception desk and stairs up to a railed balcony; desk
pods you can jump onto; look up/down, jump and crouch. Multiplayer: a server,
the game joining it, and bots.

## Play (download)

No Python or git needed. Once there's a release, get the archive for your
machine from the [releases page](https://github.com/colonelkablam/ok-doomer/releases),
unpack it, and run the game inside it. The first start takes a few seconds
longer than later ones (the loading screen says so); the start screen shows
the version, and says when a newer one is out.

- **Windows** (`ok-doomer-windows-x86_64.zip`): unpack it and run
  `ok-doomer.exe` in the `ok-doomer` folder. Windows may say "Windows
  protected your PC": choose *More info*, then *Run anyway*. To host a
  game, allow it through the firewall on *Private* networks when asked.
- **Mac** (`ok-doomer-macos-arm64.zip`, Apple silicon): unpack it,
  right-click *OK Doomer* and choose *Open*, then *Open* again. If macOS
  still refuses: System Settings, Privacy & Security, *Open Anyway*.
- **Linux** (`ok-doomer-linux-x86_64.tar.gz`): `tar xzf` it and run
  `ok-doomer/ok-doomer`.

The warnings are because the builds aren't signed: signing is a yearly
fee to Microsoft's and Apple's certificate schemes, which a free game
doesn't yet pay. The source of every build is this repository, at the
release's tag. Players on a download and players on a checkout (below) can
share a game when they're on the same version.

An installed game asks GitHub once as it starts whether a newer release is
out (nothing else is sent); `[updates] check = false` in a settings file
(`--config`) turns that off.

## Play (Linux)

```bash
git clone https://github.com/colonelkablam/ok-doomer.git ~/ok-doomer && ~/ok-doomer/play.sh
```

`play.sh` is the Linux twin of `play.bat`: the first run sets up Python's
environment and adds *OK Doomer*, with its icon, to the applications menu
(once: delete `.shortcut-made` to have it added again); every run updates
the game first (from the branch the folder is on: keep a folder for playing
on `main`), then starts it. From the menu, its output goes to
`play.log` in the game's data folder (`~/.local/share/ok-doomer`). By hand instead:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m ok_doomer.client
```

That opens the start screen: single player, host a game (others on your
network can then join you: no separate server needed), join a game on
your network (or type an address), YOU (your name and how you look,
remembered) and ABOUT (the version, the licence, where the game lives).
Arrow keys and Enter or the mouse; Esc goes back.

Controls: mouse to look around (including up and down), WASD to move, arrow
keys also work, Space to jump (you can get onto desks), Ctrl or C to crouch.
Esc opens the menu: RESUME (or Esc again), or leave the game (single-player
pauses; on a server the game goes on while you're in the menu). F11 (or Alt+Enter)
toggles full screen; the window can be resized too. Tab shows the map; F2 the
scoreboard (deathmatch: first to 10 frags); F3 the fps and network stats; the
backquote key (`) a console of everything that happens. F1 lists the controls;
all these keys can be rebound (`[controls]` in `client.example.toml`).
Tap E at the boss's PC, once the power's on, to use it (Esc gets you up).
R swaps between two weapons: hold it to put the one in your hand on it, tap
it to switch. Beating a boss gives everyone an upgrade token: U shows what
one would do for the weapon in your hand, U again spends it.
T to chat: type, Enter sends it to everyone (Esc drops it). Dropped out of
a game you joined, or left it? REJOIN on the start screen, under LAST GAME,
puts you back where you were, for as long as its countdown runs (30 s), or in
the campaign, once the lift's left the ground floor, for as long as that run
lasts. Nobody new can join a run: they wait for the next.

Options: a map path as the first argument plays it straight away (no start
screen), as does `--connect HOST:PORT`; `--mode solo|coop|deathmatch`, `--name`,
`--config client.toml` (see `client.example.toml`). For testing, with a map:
`--loadout caretaker|it_guy|newb` starts you as that class with every weapon
you may hold and full ammo, health, coffee and charge (e.g.
`maps/floor1.map --loadout caretaker`; `newb` plays it as SINGLE PLAYER
does, no classes and every weapon yours); `--level 2` or `3` with it
starts every weapon at that level.

## Play (Windows)

Install [Python](https://www.python.org/downloads/) 3.11 or newer (3.13
is fine; the installer's defaults are right) and
[Git for Windows](https://git-scm.com/download/win), then in PowerShell:

```powershell
git clone https://github.com/colonelkablam/ok-doomer.git $HOME\ok-doomer
```

Then double-click `play.bat` in that folder. The first run sets itself up
(a minute or two) and puts an *OK Doomer* shortcut, with the game's icon,
on the desktop (once: delete `.shortcut-made` to have it made again); every
run updates the game first, so everyone's on the same version. The icon is
made from the player sprite: `python -m ok_doomer.client.icon` remakes
`ok-doomer.ico` (and `ok-doomer.png`, Linux's). Hosting a game: when Windows Defender Firewall asks,
allow Python on *Private* networks, and make sure your Wi-Fi is a Private
network (Settings, Network & internet, its properties), not Public.

## Installable builds

`packaging/` builds the game into one folder (or a Mac app) with Python
inside it, nothing to install: `pip install -r requirements-build.txt`,
then `pyinstaller packaging/ok-doomer.spec` gives `dist/ok-doomer/`. A
version tag (`v0.1.0`) has GitHub Actions build it for Windows, macOS and
Linux and attach the archives to a release. Details and what's still to
do: `docs/DESIGN.md`, "Packaging".

## Server and bots

Run a server, then join it from the game (and add bots to have company):

```bash
.venv/bin/python -m ok_doomer.server --port 5029
```

```bash
.venv/bin/python -m ok_doomer.client --connect 127.0.0.1:5029 --name ann
```

```bash
.venv/bin/python -m ok_doomer.bot --connect 127.0.0.1:5029 --count 3
```

From another machine, use the server's IP address instead of 127.0.0.1. To see
the games running on your network (servers answer on UDP port 5028):

```bash
.venv/bin/python -m ok_doomer.client --find
```

To feel a slower network on one machine, put the lag proxy in between and
join its port instead (here 30 ms each way, up to 10 ms of jitter, 1% of
data stalled as a lost packet would be):

```bash
.venv/bin/python -m ok_doomer.server.lagproxy --to 127.0.0.1:5029 --listen 5030 --lag 30 --jitter 10 --loss 1
```

```bash
.venv/bin/python -m ok_doomer.client --connect 127.0.0.1:5030 --name ann
```

In the game, F3 shows the connection's round trip, jitter, updates a
second and prediction corrections; `--no-predict` turns prediction off to
compare.

The server starts on the ground floor in co-op; `--map maps/x.map` plays a
map instead, `--config server.toml` reads settings (`ServerConfig` in
`ok_doomer/server/config.py`). Ctrl+C (or SIGTERM) stops it, telling
everyone. It needs only Python: no install step on the Pi.

To need a password to join, give it in the environment (a command line's
`--password` works too, but other users of the machine can see it). The
game asks for it when you join; bots and `--connect` read the same
variable:

```bash
OK_DOOMER_PASSWORD='something' .venv/bin/python -m ok_doomer.server --port 5029
```

## Develop

```bash
.venv/bin/pip install -r requirements-dev.txt
```

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy && .venv/bin/pytest -q
```

Render a frame without a display:

```bash
.venv/bin/python -m ok_doomer.client.screenshot maps/office.map --at 20.5,11.2,90 --out out/frame.png
```

## Support

OK Doomer is built by Umwelt Studio and is free to play, share and change.
Donations aren't open yet; when they are, the link will be here and on the
game's ABOUT page.

## Licence

OK Doomer is free software: copyright (C) 2026 Nick Harding, released under
the GNU General Public License, version 3 or (at your option) any later
version. You may play it, copy it, change it and share it, changed or not,
so long as what you share stays under the same licence with its source.
It comes with no warranty. The full text is in `LICENSE`.
