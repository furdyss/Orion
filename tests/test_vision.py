import cv2
import numpy as np

from orion.vision import find_bars


def arena():
    return np.full((1560, 720, 3), (150, 130, 120), np.uint8)


def bar(img, x, y, fill, color, w=64, h=11):
    cv2.rectangle(img, (x, y), (x + w, y + h), (25, 25, 25), -1)
    cv2.rectangle(img, (x + 2, y + 2), (x + 2 + int((w - 4) * fill), y + h - 2), color, -1)


def test_finds_hero_and_enemies():
    img = arena()
    bar(img, 300, 900, 1.0, (40, 235, 50), w=95, h=14)
    bar(img, 100, 400, 0.6, (35, 35, 230))
    bar(img, 500, 500, 0.15, (35, 35, 230))
    hero, enemies = find_bars(img)
    assert abs(hero.x - 347) < 5 and abs(hero.y - 907) < 4
    assert sorted(round(e.x / 10) for e in enemies) == [13, 53]


def test_ignores_blobs_and_empty_screen():
    img = arena()
    cv2.circle(img, (200, 600), 40, (30, 30, 230), -1)
    cv2.circle(img, (500, 700), 40, (40, 235, 50), -1)
    assert find_bars(img) == (None, [])
    assert find_bars(np.zeros((1280, 720, 3), np.uint8)) == (None, [])
