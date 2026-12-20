"""Hit markers and flinching (client/feedback.py), from Hurt events."""

import numpy as np
import pygame

from ok_doomer.client.feedback import HIT_SECONDS, JOLT_SECONDS, PAIN_SECONDS, Feedback
from ok_doomer.client.hud import NAME_COLOUR
from ok_doomer.shared.events import Hurt

ME = 1


def _marked(f: Feedback, now: float) -> bool:
    pixels = np.zeros((320, 200), np.uint8)
    f.draw_marker(pixels, now)
    return bool((pixels == NAME_COLOUR).any())


def test_a_marker_when_you_hurt_someone_briefly() -> None:
    f = Feedback()
    f.handle([Hurt(5, 2, 10, 0, ME, 90)], ME, now=10.0)
    assert _marked(f, 10.0) and _marked(f, 10.0 + HIT_SECONDS * 0.9)
    assert not _marked(f, 10.0 + HIT_SECONDS * 1.1)


def test_no_marker_for_others_hits_or_hurting_yourself() -> None:
    f = Feedback()
    f.handle([Hurt(5, 2, 10, 0, 3, 90), Hurt(5, ME, 10, 0, ME, 90)], ME, now=1.0)
    assert not _marked(f, 1.0)


def test_hurt_you_flinch_by_how_hard_then_settle() -> None:
    f, g = Feedback(), Feedback()
    f.handle([Hurt(5, ME, 30, 0, 2, 70)], ME, now=2.0)
    g.handle([Hurt(5, ME, 10, 0, 2, 90)], ME, now=2.0)
    hard, soft = f.jolt(2.0), g.jolt(2.0)
    assert hard[1] > soft[1] > 0.0  # jerked up, harder by more
    assert f.jolt(2.0 + JOLT_SECONDS) == (0.0, 0.0)  # settled
    assert Feedback().jolt(2.0) == (0.0, 0.0)  # unhurt: nothing


def test_the_red_wash_fades() -> None:
    pygame.init()
    f = Feedback()
    f.handle([Hurt(5, ME, 30, 0, 2, 70)], ME, now=0.0)

    def red(now: float) -> int:
        view = pygame.Surface((40, 30))
        view.fill((0, 0, 0))
        f.draw_pain(view, now)
        return int(view.get_at((5, 5)).r)

    assert red(0.0) > red(PAIN_SECONDS / 2) > red(PAIN_SECONDS * 1.01) == 0


def test_a_marker_when_you_hurt_an_enemy() -> None:
    from ok_doomer.shared.events import EnemyHurt

    f = Feedback()
    f.handle([EnemyHurt(5, 7, "drone", 10, 3, 20)], ME, now=1.0)
    assert not _marked(f, 1.0)  # someone else's hit
    f.handle([EnemyHurt(5, 7, "drone", 10, ME, 20)], ME, now=1.0)
    assert _marked(f, 1.0)


def test_firing_the_staple_gun_kicks_the_view_up_then_settles() -> None:
    from ok_doomer.client.feedback import RECOIL, RECOIL_RISE, RECOIL_SECONDS

    f = Feedback()
    assert f.jolt(1.0) == (0.0, 0.0)
    f.fired("staple_gun", 1.0)
    kick = RECOIL["staple_gun"]
    assert f.jolt(1.0 + RECOIL_RISE) == (0.0, kick)  # at its top
    assert 0.0 < f.jolt(1.0 + RECOIL_RISE + RECOIL_SECONDS / 2)[1] < kick
    assert f.jolt(1.0 + RECOIL_RISE + RECOIL_SECONDS) == (0.0, 0.0)  # back before the next shot
    f.fired("mop", 3.0)
    assert f.jolt(3.0 + RECOIL_RISE) == (0.0, 0.0)  # a swing doesn't kick
