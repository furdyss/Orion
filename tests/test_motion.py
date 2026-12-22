import cv2
import numpy as np
import pytest

from orion.motion import BODY, Shot, camera_shift, find_shots, miss_distance, threats
from orion.vision import Bar

HERO = Bar(360, 900, 90)
rng = np.random.default_rng(3)
FLOOR = cv2.GaussianBlur(cv2.resize(rng.integers(50, 110, (130, 60, 3), np.uint8), (960, 2080), interpolation=cv2.INTER_NEAREST), (0, 0), 2)  # kafelki


def frame(balls=(), cam=(0, 0)):
    img = FLOOR[200 - cam[1] : 1760 - cam[1], 100 - cam[0] : 820 - cam[0]].copy()
    for x, y in balls:
        cv2.circle(img, (x + cam[0], y + cam[1]), 16, (255, 120, 255), -1)
        cv2.circle(img, (x + cam[0], y + cam[1]), 7, (255, 255, 255), -1)
    return img


def test_camera_shift():
    dx, dy = camera_shift(frame(), frame(cam=(12, -40)))
    assert abs(dx - 12) < 5 and abs(dy + 40) < 5


@pytest.mark.parametrize("cam", [0, 24])
def test_measures_shot_despite_moving_camera(cam):
    frames = [frame([(360, 500 + 40 * i)], (0, cam * i)) for i in range(3)]
    shots = find_shots(*frames, 0.1, HERO)
    assert len(shots) == 1
    s = shots[0]
    assert abs(s.vx) < 60 and abs(s.vy - 400) < 60 and abs(s.y - (580 + 2 * cam)) < 12


def test_still_objects_are_not_shots():
    assert find_shots(*[frame([(200, 500), (500, 700)])] * 3, 0.1, HERO) == []


def test_miss_distance():
    gap, t = miss_distance(Shot(360, 500, 0, 400, 10), 400, 700)
    assert (round(gap), round(t, 2)) == (30, 0.5)


def test_threats():
    aimed, passing = Shot(360, 600, 0, 500, 10), Shot(100, 600, 0, 500, 10)
    leaving = Shot(360, 1100, 0, 500, 10)
    assert threats([aimed, passing, leaving], HERO) == [aimed]


def test_pet_following_the_hero_is_not_a_threat():
    pet = Shot(360, 1100 + BODY, 0, -300, 10)
    assert threats([pet], HERO, velocity=(0, -300)) == []
