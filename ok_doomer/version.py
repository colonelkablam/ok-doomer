"""The game's version, one place: pyproject.toml must say the same (a test
checks). Shown on the start screen, ABOUT and the pause menu; it keys the
bake cache in an installed copy (client/bakecache.py) and names release
builds (packaging/).

The rule (decided 11 Dec 2026; docs/DESIGN.md, Packaging, "Versions"):
0.MINOR.PATCH until 1.0. A milestone merged into main bumps MINOR,
anything merged between milestones bumps PATCH, in its own pull request.
While a milestone's branch is in work it says the next number with
".dev0" (0.2.0.dev0), dropped by the pull request's last commit, so every
version main holds is a plain one and a checkout off main says it's
unfinished. 1.0.0: the full game loop."""

VERSION = "0.2.0.dev0"
