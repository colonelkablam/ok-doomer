"""The tips (client/tips.py): what's said once, and when."""

from ok_doomer.client.tips import Tips
from ok_doomer.shared.mapfile import load_map
from ok_doomer.shared.player import PlayerState

OFFICE = load_map("maps/office.map")
MOP = next(t for t in OFFICE.things if t.type == "mop")


def player(x: float, y: float, **kw: object) -> PlayerState:
    return PlayerState(1, "p", x, y, 0.0, **kw)  # type: ignore[arg-type]


def test_power_tip_once_a_floor() -> None:
    tips = Tips("Q")
    far = player(5.0, 20.0)
    assert tips.update(OFFICE, far, power=False) == [
        "THE POWER'S OFF: TURN IT ON TO TAKE THE LIFT UP"
    ]
    assert tips.update(OFFICE, far, power=False) == []
    tips.arrive()
    assert len(tips.update(OFFICE, far, power=False)) == 1
    tips.arrive()
    assert tips.update(OFFICE, far, power=True) == []


def test_class_tip_near_the_class_weapons_as_a_newb() -> None:
    tips = Tips("Q")
    assert tips.update(OFFICE, player(5.0, 20.0), power=True) == []
    near = player(MOP.x - 1.5, MOP.y + 1.0)
    assert tips.update(OFFICE, near, power=True) == ["PICK A CLASS: TAKE THE MOP OR THE KEYBOARD"]
    assert tips.update(OFFICE, near, power=True) == []
    tips.arrive()  # once a game
    assert tips.update(OFFICE, near, power=True) == []
    chosen = Tips("Q")
    assert chosen.update(OFFICE, player(near.x, near.y, role="caretaker"), power=True) == []


def test_special_tip_when_charged_enough() -> None:
    tips = Tips("Q")
    it = player(5.0, 20.0, role="it_guy", charge=49)
    assert tips.update(OFFICE, it, power=True) == []
    it.charge = 50
    assert tips.update(OFFICE, it, power=True) == ["CHARGED: PRESS Q FOR TURBO"]
    assert tips.update(OFFICE, it, power=True) == []
    newb = player(5.0, 20.0, charge=100)
    assert Tips("Q").update(OFFICE, newb, power=True) == []


def test_nothing_said_to_the_dead_but_the_power() -> None:
    dead = player(MOP.x, MOP.y, respawn_at=10)
    assert Tips("Q").update(OFFICE, dead, power=False) == [
        "THE POWER'S OFF: TURN IT ON TO TAKE THE LIFT UP"
    ]
