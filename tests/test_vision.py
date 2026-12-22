import cv2
import numpy as np
import pytest

from orion.vision import boss_alive, find_bars, has_pause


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


@pytest.mark.parametrize("fill,color", [(0.5, (40, 235, 50)), (0.12, (35, 35, 230))])
@pytest.mark.parametrize("floor", [120, 60])  # na ciemnej mapie tło zlewa się z pustą częścią paska
def test_hero_position_does_not_depend_on_hp(fill, color, floor):
    img = np.full((1560, 720, 3), floor, np.uint8)
    bar(img, 300, 900, fill, color, w=90, h=14)
    hero, enemies = find_bars(img)
    assert abs(hero.x - 345) < 6 and abs(hero.hp - fill) < 0.1
    assert enemies == []


def test_red_damage_number_is_not_an_enemy():
    img = arena()
    cv2.rectangle(img, (300, 500), (330, 511), (35, 35, 230), -1)
    cv2.rectangle(img, (331, 500), (365, 511), (25, 25, 25), -1)
    assert find_bars(img)[1] == []


def hud(color, fill):
    img = arena()
    bar(img, 148, 155, fill, color, w=424, h=24)
    return img


def test_boss_bar():
    assert boss_alive(hud((25, 25, 225), 0.8)) and boss_alive(hud((25, 25, 225), 0.05))
    assert not boss_alive(hud((50, 200, 250), 0.8))  # żółty pasek doświadczenia
    assert not boss_alive(arena())


def test_pause_icon_means_battle():
    img = arena()
    assert not has_pause(img)
    for x in (27, 52):
        cv2.rectangle(img, (x, 140), (x + 16, 178), (255, 255, 255), -1)
    assert has_pause(img)
    assert not has_pause((img * 0.4).astype(np.uint8))  # przygaszona = zasłania ją okno
