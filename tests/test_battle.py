from orion.battle import Fighter
from orion.vision import Bar

CFG = dict(danger_radius=0.27, dodge_ms=380, stand_seconds=1.3, strafe_ms=220, explore_after=5.0)
H = 1560


def test_flees_from_close_enemy():
    dx, dy, ms = Fighter(CFG).step(Bar(360, 700, 90), [Bar(460, 700, 60)], H, 0.1)
    assert dx < -0.5 and ms == 380


def test_does_not_flee_into_wall():
    dx, dy, _ = Fighter(CFG).step(Bar(80, 700, 90), [Bar(180, 700, 60)], H, 0.1)
    assert dx > -0.4 and abs(dy) > 0.5


def test_stands_then_strafes():
    f, far = Fighter(CFG), [Bar(360, 250, 60)]
    assert f.step(Bar(360, 900, 90), far, H, 0.5) is None
    assert f.step(Bar(360, 900, 90), far, H, 1.5) is not None
    assert f.step(Bar(360, 900, 90), far, H, 1.6) is None


def test_explores_up_and_sidesteps_when_stuck():
    f, hero = Fighter(CFG), Bar(360, 900, 90)
    assert f.step(hero, [], H, 6)[:2] == (0, -1)
    assert f.step(hero, [], H, 7)[:2] != (0, -1)
