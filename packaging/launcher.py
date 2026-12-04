"""The installed build's entry point (PyInstaller, packaging/ok-doomer.spec):
the dispatcher in ok_doomer/__main__.py (the game; `server` and `bot`)."""

import sys

from ok_doomer.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
