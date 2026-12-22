from orion.battle import Fighter
from orion.motion import BODY, Shot, miss_distance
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


def survives(hero, move, shots, speed=350):
    """Czy bohater ominie wszystkie pociski, ruszając od razu w kierunku move."""
    dx, dy, _ = move
    return all(miss_distance(s, hero.x, hero.y + BODY, dx * speed, dy * speed)[0] > 38 for s in shots)


def test_dodges_shot_sideways():
    hero = Bar(360, 900, 90)
    shot = Shot(360, 500, 0, 500, 15)
    move = Fighter(CFG).step(hero, [Bar(360, 250, 60)], H, 0.1, shots=[shot])
    assert abs(move[0]) > 0.6 and survives(hero, move, [shot])


def test_does_not_dodge_into_second_shot():
    hero = Bar(360, 900, 90)
    aimed, left = Shot(360, 600, 0, 500, 15), Shot(280, 600, 0, 500, 15)
    move = Fighter(CFG).step(hero, [], H, 0.1, shots=[aimed, left])
    assert move[0] > 0.3 and survives(hero, move, [aimed, left])


def test_ignores_shot_that_misses():
    f = Fighter(CFG)
    assert f.step(Bar(360, 900, 90), [Bar(360, 250, 60)], H, 0.1, shots=[Shot(600, 500, 0, 500, 15)]) is None


def test_dodges_other_way_when_blocked_by_wall():
    f, hero = Fighter(CFG), Bar(360, 900, 90)
    shot = Shot(360, 500, 0, 500, 15)
    first = f.step(hero, [], H, 0.1, shots=[shot])
    second = f.step(hero, [], H, 0.6, shots=[shot], moved=(0, 0))
    assert first[0] * second[0] + first[1] * second[1] < 0.7


def test_walks_to_center_line_then_up():
    f = Fighter(CFG)
    dx, dy, ms = f.step(Bar(560, 900, 90), [], H, 6)
    assert (dx, dy) == (-1, 0) and 400 < ms < 800
    assert f.step(Bar(365, 900, 90), [], H, 7, moved=(-195, 0))[:2] == (0, -1)


def test_turns_back_down_when_top_is_blocked():
    f, hero, moves = Fighter(CFG), Bar(360, 900, 90), []
    for i in range(12):
        move = f.step(hero, [], H, 6 + i, moved=(0, 0))
        moves.append(move[:2])
    assert moves[0] == (0, -1)
    assert any(dx for dx, _ in moves) and (0, 1) in moves


def test_does_not_leave_boss_fight():
    f = Fighter(CFG)
    f.step(Bar(360, 900, 90), [], H, 6, boss=True)
    assert f.step(Bar(360, 900, 90), [], H, 6.5) is None


def test_slow_device_looks_past_unavoidable_shot():
    f, hero = Fighter(CFG), Bar(360, 900, 90)
    f.lag = 0.5
    unavoidable = Shot(360, 800, 0, 600, 15)
    later = Shot(560, 945, -230, 0, 15)
    move = f.step(hero, [], H, 0.1, shots=[unavoidable, later])
    assert abs(move[1]) > 0.6


def test_side_step_avoids_shots_passing_by():
    hero = Bar(360, 900, 90)
    for x, side in ((430, -1), (290, 1)):
        passing = Shot(x, 700, 0, 400, 15)
        f = Fighter(CFG)
        for start in (1, -1):
            f.side = start
            f.last_move = 0
            assert f.step(hero, [Bar(360, 250, 60)], H, 1.5, shots=[passing])[0] == side


def test_stands_still_when_both_sides_are_dangerous():
    shots = [Shot(x, 700, 0, 400, 15) for x in (290, 430)]
    assert Fighter(CFG).step(Bar(360, 900, 90), [Bar(360, 250, 60)], H, 1.5, shots=shots) is None
