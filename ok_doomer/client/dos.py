"""The boss's PC's DOS: a pretend one, just enough to poke about in.

No emulator: a prompt, a few commands and a small disk of files (DISK),
kept as text. `Dos` is the machine: keys go in (`key`), time passes
(`tick`, for the boot's lines), and `screen` is what's on the glass, ROWS
lines of COLUMNS characters. No pygame display, clock or game in here;
client/deskpc.py sits you at it and draws it.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pygame

COLUMNS, ROWS = 48, 21
TYPED_MAX = 38  # characters on the command line: it never wraps
BOOT_LINE = 0.22  # seconds a line, booting (a key skips to the prompt)
DRIVE = "C:\\"
VERSION = "BOOMER DOS VERSION 3.30"

BOOT = (
    "BOOMER INDUSTRIES PERSONAL COMPUTER",
    "640K MEMORY OK",
    "FIXED DISK 20MB OK",
    "",
    VERSION,
    "TYPE HELP FOR COMMANDS.",
    "FOR ANYTHING ELSE, ASK MANAGEMENT.",
    "",
)


@dataclass(frozen=True, slots=True)
class File:
    date: str  # DD-MM-YY
    text: str = ""  # what TYPE shows; none: a program
    size: int = 0  # a program's; a text's is its length

    @property
    def bytes(self) -> int:
        return self.size or len(self.text)


# Directory -> its files ("": the root). One level deep.
DISK: dict[str, dict[str, File]] = {
    "": {
        "COMMAND.COM": File("24-07-87", size=25307),
        "AUTOEXEC.BAT": File(
            "03-05-88", "@ECHO OFF\nPROMPT $P$G\nREM IT: PLEASE STOP EDITING THIS"
        ),
        "PASSWORD.TXT": File(
            "11-01-88",
            "PASSWORD: PASSWORD\n\nIT SAY THIS IS NOT SECURE.\nCHANGED TO: PASSWORD1",
        ),
    },
    "MEMOS": {
        "SMOKING.TXT": File(
            "19-02-88",
            "TO: ALL STAFF\nRE: SMOKING\n\n"
            "FROM MONDAY, SMOKING AT YOUR DESK IS LIMITED\n"
            "TO ONE CIGARETTE AT A TIME.",
        ),
        "SYNERGY.TXT": File(
            "06-06-88",
            "TO: ALL MANAGERS\nRE: SYNERGY\n\n"
            "SEVERAL OF YOU HAVE ASKED WHAT IT MEANS.\n"
            "PLEASE STOP ASKING.",
        ),
        "DRONES.TXT": File(
            "12-10-88",
            "TO: PERSONNEL\nRE: THE THIRD FLOOR\n\n"
            "THEY HAVE NOT GONE HOME SINCE TUESDAY.\n"
            "THEY DO NOT BLINK. OUTPUT IS UP 40%.\n\n"
            "RECOMMEND WE DO NOTHING.",
        ),
    },
    "GAMES": {
        "README.TXT": File(
            "13-10-88",
            "FOUND THIS ON A FLOPPY IN THE CAR PARK.\n"
            "THE FILE IS DATED 1993. CLOCK FAULT?\n\n"
            "IT WANTS MORE MEMORY THAN THE BUILDING HAS.\n\n"
            "- IT",
        ),
        "DOOM.EXE": File("10-12-93", size=709905),
    },
}
DOOM_REFUSES = ("DOOM NEEDS 4096K OF MEMORY.", "THIS COMPUTER HAS 640K.", "ASK YOUR MANAGER.")


class Dos:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.typed = ""
        self.last = ""  # the last command: Up or F3 brings it back, as F3 did
        self.cwd = ""  # a DISK directory
        self.left = False  # EXIT typed: get up from the desk
        self._boot = list(BOOT)
        self._next = BOOT_LINE

    @property
    def booting(self) -> bool:
        return bool(self._boot)

    @property
    def prompt(self) -> str:
        return f"{DRIVE}{self.cwd}>"

    def tick(self, dt: float) -> None:
        """`dt` seconds go by: the boot's next lines."""
        self._next -= dt
        while self._boot and self._next <= 0.0:
            self._print(self._boot.pop(0))
            self._next += BOOT_LINE

    def key(self, key: int, unicode: str = "") -> None:
        if self.booting:  # any key: straight to the prompt
            self._print(*self._boot)
            self._boot.clear()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            line, self.typed = self.typed.strip(), ""
            self._print(self.prompt + line)
            if line:
                self.last = line
                self._run(line)
                if self.lines:  # (not after CLS)
                    self._print("")
        elif key == pygame.K_BACKSPACE:
            self.typed = self.typed[:-1]
        elif key in (pygame.K_UP, pygame.K_F3):
            self.typed = self.last
        elif len(unicode) == 1 and " " <= unicode <= "~" and len(self.typed) < TYPED_MAX:
            self.typed += unicode.upper()

    def screen(self, cursor: bool = True) -> list[str]:
        """What's on the glass, from the top."""
        if self.booting:
            return self.lines[-ROWS:]
        return [*self.lines, self.prompt + self.typed + ("_" if cursor else "")][-ROWS:]

    def _print(self, *lines: str) -> None:
        self.lines = [*self.lines, *lines][-ROWS:]

    def _run(self, line: str) -> None:
        name, _, rest = line.partition(" ")
        if name.startswith("CD") and name[2:3] in ("\\", "."):  # CD\ and CD..: no space
            name, rest = "CD", name[2:]
        command = COMMANDS.get(name)
        if command is not None:
            command(self, rest.strip())
        elif name in ("DOOM", "DOOM.EXE") and self.cwd == "GAMES":
            self._print(*DOOM_REFUSES)
        else:
            self._print("BAD COMMAND OR FILE NAME")

    # -- commands: each takes what followed its name ------------------------

    def _find(self, path: str) -> tuple[str, str]:
        """A path as (directory, file name), from where you are."""
        path = path.removeprefix("C:")
        directory, slash, name = path.rpartition("\\")
        return (directory.strip("\\") if slash else self.cwd), name

    def _dir(self, path: str) -> None:
        where = self._directory(path)
        if where is None:
            self._print("FILE NOT FOUND")
            return
        folders = [f"{d:<14}<DIR>" for d in DISK if d] if not where else []
        files = [
            f"{stem:<9}{ext:<5}{f.bytes:>8}  {f.date}"
            for (stem, _, ext), f in ((n.partition("."), f) for n, f in DISK[where].items())
        ]
        count = len(folders) + len(files)
        self._print(f" DIRECTORY OF {DRIVE}{where}", "", *folders, *files)
        self._print(f"{count:>6} FILE(S)   1024 BYTES FREE")

    def _directory(self, path: str) -> str | None:
        """The directory `path` names ("": the one you're in); None, none."""
        if not path or path == ".":
            return self.cwd
        where = path.removeprefix("C:").strip("\\")
        if where == "..":
            return ""
        return where if where in DISK else None

    def _cd(self, path: str) -> None:
        where = self._directory(path)
        if where is None:
            self._print("INVALID DIRECTORY")
        elif path:
            self.cwd = where
        else:
            self._print(DRIVE + self.cwd)

    def _type(self, path: str) -> None:
        directory, name = self._find(path)
        file = DISK.get(directory, {}).get(name)
        if file is None:
            self._print("FILE NOT FOUND")
        elif not file.text:
            self._print("MZ*!?**  (THAT IS A PROGRAM, NOT A LETTER)")
        else:
            self._print(*file.text.split("\n"))

    def _cls(self, _: str) -> None:
        self.lines.clear()

    def _help(self, _: str) -> None:
        self._print(
            "DIR           LIST THE FILES HERE",
            "CD GAMES      GO TO A DIRECTORY (CD .. BACK)",
            "TYPE A.TXT    READ A FILE",
            "DOOM          RUN A PROGRAM (.EXE) BY NAME",
            "CLS DATE VER  WHAT THEY SOUND LIKE",
            "EXIT          BACK TO WORK",
        )

    def _refuse(self, _: str) -> None:
        self._print("ACCESS DENIED. IT HAS BEEN INFORMED.")

    def _exit(self, _: str) -> None:
        self.left = True


COMMANDS: dict[str, Callable[[Dos, str], None]] = {
    "DIR": Dos._dir,
    "CD": Dos._cd,
    "TYPE": Dos._type,
    "CLS": Dos._cls,
    "HELP": Dos._help,
    "VER": lambda dos, _: dos._print(VERSION),
    "DATE": lambda dos, _: dos._print("CURRENT DATE IS FRI 14-10-1988"),
    "ECHO": lambda dos, words: dos._print(words or "ECHO IS ON"),
    "DEL": Dos._refuse,
    "FORMAT": Dos._refuse,
    "EXIT": Dos._exit,
}
