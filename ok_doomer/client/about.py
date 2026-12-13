"""Who made the game, under what terms, and where it lives: the start
screen's ABOUT page and the pause menu's line. One place for the names and
addresses, so a donations page, when there is one, is a change here."""

from ok_doomer.version import VERSION

STUDIO = "Umwelt Studio"
HOME = "GITHUB.COM/COLONELKABLAM/OK-DOOMER"  # source, licence, releases
# Where to give: nowhere yet. Until there's a page for it, the game's home
# (its README's "Support" section says the same) stands in.
DONATE: str | None = None

Line = tuple[str, bool]  # the words, and whether they're lit up


def credit() -> str:
    """One line: the game, its version, its makers (the pause menu's)."""
    return f"OK DOOMER V{VERSION.upper()} - {STUDIO}"  # (a version in work: .DEV0)


def about_lines(newer: str | None = None) -> list[Line]:
    """The ABOUT page, a line at a time ("": a gap). `newer`: a version
    that's out and isn't this one (client/updates.py)."""
    # One line either way: with a newer one out, the page also has its button.
    version = f"VERSION {VERSION.upper()}" + (f" - {newer} IS OUT" if newer is not None else "")
    donations = (
        f"DONATIONS: {DONATE}" if DONATE else "DONATIONS: NOT OPEN YET. THEY'LL BE THERE TOO."
    )
    return [
        (version, True),
        (f"BUILT BY {STUDIO}", True),
        ("", False),
        ("FREE SOFTWARE: THE GNU GPL, VERSION 3 OR LATER.", False),
        ("SHARE IT AND CHANGE IT. IT HAS NO WARRANTY.", False),
        ("", False),
        ("SOURCE, LICENCE AND NEW VERSIONS:", False),
        (HOME, True),
        ("", False),
        (donations, False),
    ]
