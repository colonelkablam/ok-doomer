"""Does a release's tag match the game's version? The release workflow runs
this on a tag before building anything:

    python packaging/check_version.py v0.2.0

An installed build knows its version only from ok_doomer/version.py, and
the start screen's "a newer version is out" compares that with the latest
release's tag. If they differ, the notice is wrong for good: a v0.2.0
build that thinks it's 0.1.0 tells everyone who has 0.2.0 that 0.2.0 is
out. So a tag must be v + the version, and pyproject.toml must agree; if
not, this says what to change and fails the build, before anything's
published. Standard library only: it runs before anything is installed.
"""

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TAG = re.compile(r"v\d+\.\d+\.\d+")
_VERSION = re.compile(r'^VERSION = "([^"]+)"', re.MULTILINE)


def problems(tag: str, root: Path = ROOT) -> list[str]:
    """What's wrong with releasing `tag` from the code at `root` (nothing:
    an empty list)."""
    found = _VERSION.search((root / "ok_doomer" / "version.py").read_text(encoding="utf-8"))
    if found is None:
        return ['ok_doomer/version.py has no VERSION = "x.y.z" line']
    code = found[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    listed = project.get("project", {}).get("version")
    out = []
    if not _TAG.fullmatch(tag):
        out.append(f"tag {tag!r} isn't a version: tags are v1.2.3")
    elif ".dev" in code:  # a milestone's branch (version.py): not for release
        out.append(
            f"the code says {code}, a version in work: drop {code[code.index('.dev') :]} "
            "(the milestone's pull request does, on main) before tagging"
        )
    elif tag != f"v{code}":
        out.append(
            f"tag {tag} but the code says {code}: set VERSION in ok_doomer/version.py "
            f"(and pyproject.toml) to {tag[1:]}, or tag v{code}"
        )
    if listed != code:
        out.append(f"pyproject.toml says {listed} but ok_doomer/version.py says {code}")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: check_version.py TAG (e.g. v0.2.0)", file=sys.stderr)
        return 2
    found = problems(argv[0], ROOT)
    for problem in found:
        print(f"error: {problem}", file=sys.stderr)
    if not found:
        print(f"{argv[0]} matches the code's version")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
