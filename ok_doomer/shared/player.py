from dataclasses import dataclass, field


@dataclass(slots=True)
class PlayerState:
    id: int
    name: str
    x: float
    y: float
    angle: float  # radians, 0 = east, clockwise on the top-down view
    z: float = 0.0  # feet height, in walls
    z_velocity: float = 0.0  # walls per second, up is positive
    on_ground: bool = True
    crouching: bool = False
    pitch: float = 0.0  # radians, up is positive (for aiming)
    health: int = 100
    coffee: int = 0  # the armour meter, 0..MAX_COFFEE (GAME.md, Pickups)
    use_held: bool = False  # last tick's use button, so one press is one use
    weapon_held: int = 0  # last tick's weapon key (its slot): one press, one switch
    frags: int = 0  # deathmatch score: kills, less suicides
    respawn_at: int = -1  # dead: the world tick they come back; -1 alive
    # Weapons (shared/weapons.py): those held (names, comma-separated), the
    # one in hand ("" none), and the world tick it can next be used. Everyone
    # has their fists (weapons.BARE_HANDS), from the start and after dying.
    weapons: str = "fists"
    weapon: str = "fists"
    ready_at: int = 0
    ammo: dict[str, int] = field(default_factory=dict)  # by type: {"staples": 30}
    # The levels of those past their first (weapons.LEVELS): {"mop": 2}.
    levels: dict[str, int] = field(default_factory=dict)
    tokens: int = 0  # to spend on levels (shared/tokens.py)
    upgrade_held: bool = False  # last tick's upgrade key: one press, one level
    look: str = ""  # how they look (shared/looks.py: a code; "": the default)
    role: str = ""  # their class (shared/roles.py; "": the Newb, none yet)
    # Their class's special (shared/specials.py): charge, 0..MAX_CHARGE;
    # berserk (boosting) while it drains; the charge source they're holding
    # E at (a dispenser's id; -1 none) and the tick they started.
    charge: int = 0
    boosting: bool = False
    boost_held: bool = False  # last tick's boost key: one press, one go
    rummaging: int = -1
    rummage_at: int = 0
    # Right-click (shared/weapons.py, GUARD_ARC): blocking now; last tick's
    # button (a shove is a press); the tick the next shove's ready.
    guarding: bool = False
    alt_held: bool = False
    alt_ready_at: int = 0

    @property
    def dead(self) -> bool:
        return self.respawn_at >= 0


@dataclass(frozen=True, slots=True)
class PlayerInput:
    """One tick's worth of intent from a player.

    The client owns its view direction, so `angle` and `pitch` are absolute
    rather than deltas. forward/strafe are in [-1, 1]; positive strafe is to the
    right. `jump`, `crouch`, `use` and `fire` are held buttons; `weapon` a
    number key pressed (its slot; 0: none).
    """

    forward: float = 0.0
    strafe: float = 0.0
    angle: float = 0.0
    pitch: float = 0.0
    jump: bool = False
    crouch: bool = False
    use: bool = False  # open/close a door in front of you
    fire: bool = False  # use the weapon in hand, as often as it allows
    weapon: int = 0  # switch to the weapon in this slot
    boost: bool = False  # go berserk (Q), held: a press counts
    alt: bool = False  # right-click, held: block (the keyboard), shove (the mop: a press)
    upgrade: bool = False  # spend tokens on the weapon in hand (a press)
    take: str = ""  # take this weapon in hand, by name, if held (quick swap)
