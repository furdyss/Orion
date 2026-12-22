"""Odczyt ekranu: paski HP (kolor) i napisy (OCR)."""
from dataclasses import dataclass

import cv2
import numpy as np

WIDTH = 720  # każdy zrzut jest skalowany do tej szerokości


@dataclass(frozen=True)
class Text:
    text: str
    x: float  # środek napisu, ułamek szerokości ekranu
    y: float  # środek napisu, ułamek wysokości ekranu


@dataclass(frozen=True)
class Bar:
    x: float  # piksele po przeskalowaniu do WIDTH
    y: float
    w: int
    hp: float = 1.0  # wypełnienie paska 0-1


def normalize(img):
    scale = WIDTH / img.shape[1]
    return cv2.resize(img, (WIDTH, round(img.shape[0] * scale)), interpolation=cv2.INTER_AREA)


def _boxes(mask, gap):
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((1, gap), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    return [tuple(int(v) for v in stats[i]) for i in range(1, n)]


def _dark_frame(gray, x, y, w, h):
    """Paski HP mają ciemną ramkę nad i pod wypełnieniem; efekty i postacie zwykle nie."""
    if y < 3 or y + h + 3 > gray.shape[0]:
        return False
    above = gray[y - 3 : y, x : x + w].min(axis=0).mean()
    below = gray[y + h : y + h + 3, x : x + w].min(axis=0).mean()
    return above < 95 and below < 95


def _run_length(row, start, step):
    """Długość ciągu True od pozycji start (dopuszcza przerwy do 2 px)."""
    pos, last = start, start - step
    while 0 <= pos < len(row) and abs(pos - last) <= 3:
        if row[pos]:
            last = pos
        pos += step
    return abs(last - start) + 1 if last != start - step else 0


def _empty(gray, dark, y, start, used, lo, hi):
    """Długość pustej (ciemnej) części paska od start. used = długość wypełnienia, lo-hi = dopuszczalna całość.

    Na ciemnych mapach próg nie wystarcza, bo tło też jest ciemne. Wtedy szukamy końca paska
    jako skoku jasności w odległości, w której pasek powinien się kończyć.
    """
    run = _run_length(dark[y] > 0, start, 1)
    if used + run <= hi:
        return run
    row = gray[y].astype(np.int32)
    best, jump = 0, 11
    for end in range(max(start + lo - used, start + 1, 6), min(start + hi - used, len(row) - 5) + 1):
        step = int(row[end + 1 : end + 5].min()) - int(np.median(row[end - 6 : end - 1]))
        if step > jump:
            best, jump = end - start, step
    return best if best and np.median(row[start : start + best]) < 50 else 0


def _framed(gray, x, y, w, h):
    """Czarna linia nad i pod całym paskiem. Odrzuca czerwone liczby obrażeń."""
    x = max(x, 0)
    if y < 4:
        return False
    above = gray[y - 4 : y + 1, x : x + w].min(axis=0)
    below = gray[y + h - 1 : y + h + 4, x : x + w].min(axis=0)
    return min((above < 50).mean(), (below < 50).mean()) > 0.8


def _enemy_bars(gray, red, dark):
    """Pasek wroga: czerwień, zaraz po niej ciemna reszta, razem ok. 64 px szerokości.

    Pełnych pasków gra nie rysuje, więc wróg pojawia się tu dopiero po pierwszym trafieniu.
    """
    dark_run = cv2.erode(dark, np.ones((1, 5), np.uint8), anchor=(0, 0))
    red_left = cv2.dilate(red, np.ones((1, 5), np.uint8), anchor=(4, 0))
    edge = cv2.dilate(dark_run & red_left, np.ones((1, 3), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(edge, connectivity=8)
    bars = []
    for x, y, w, h, _ in stats[1:n]:
        if not (4 <= h <= 16 and w <= 14):
            continue
        cx, cy = int(x + w // 2), int(y + h // 2)
        reds = np.flatnonzero(red[cy, max(0, cx - 8) : cx + 4])
        if not len(reds):
            continue
        end = max(0, cx - 8) + int(reds[-1])
        left = _run_length(red[cy] > 0, end, -1)
        right = _empty(gray, dark, cy, end + 1, left, 56, 77)
        if left >= 3 and 48 <= left + right <= 77:
            bar = Bar(end - left + (left + right) / 2, float(cy), left + right, left / (left + right))
            if _framed(gray, end - left + 1, y, left + right, h) and all(abs(bar.x - o.x) > 20 or abs(bar.y - o.y) > 8 for o in bars):
                bars.append(bar)
    return bars


def find_bars(frame):
    """Zwraca (pasek bohatera lub None, lista pasków wrogów)."""
    height = frame.shape[0]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    green = cv2.inRange(hsv, (50, 150, 145), (82, 255, 255))
    red = cv2.inRange(hsv, (0, 150, 120), (8, 255, 255)) | cv2.inRange(hsv, (172, 150, 120), (180, 255, 255))
    dark = cv2.inRange(gray, 0, 75) & ~red
    for mask in (green, red):  # bez górnego paska poziomu i dolnej krawędzi
        mask[: int(height * 0.13)] = 0
        mask[int(height * 0.90) :] = 0

    heroes = [
        _hero_bar(gray, dark, x, y, w, h)
        for x, y, w, h, area in _boxes(green, 9)
        if 20 <= w <= 115 and 5 <= h <= 24 and area > 0.5 * w * h and _dark_frame(gray, x, y, w, h)
    ]
    if not heroes:  # poniżej ok. 1/3 HP pasek bohatera robi się czerwony; jest dłuższy niż paski wrogów
        heroes = [
            bar
            for x, y, w, h, area in _boxes(red, 3)
            if 3 <= w <= 45 and 7 <= h <= 20 and area > 0.6 * w * h and _dark_frame(gray, x, y, w, h)
            for bar in [_hero_bar(gray, dark, x, y, w, h)]
            if 78 <= bar.w <= 112
        ]
    hero = max(heroes, key=lambda b: b.w, default=None)
    enemies = [e for e in _enemy_bars(gray, red, dark)
               if hero is None or abs(e.x - hero.x) > hero.w * 0.7 or abs(e.y - hero.y) > 14]
    return hero, enemies


def _hero_bar(gray, dark, x, y, w, h):
    """Dolicza ciemną, pustą część paska. Mierzy u dołu, bo górę zasłania liczba HP."""
    row, start = min(y + int(h * 0.8), gray.shape[0] - 1), min(x + w, gray.shape[1] - 1)
    empty = _empty(gray, dark, row, start, w, 78, 112)
    total = w + empty if 78 <= w + empty <= 112 else w
    return Bar(x + total / 2, y + h / 2, total, w / total)


def boss_alive(frame):
    """Czerwony pasek HP bossa u góry ekranu (zwykle jest tam żółty pasek doświadczenia)."""
    top = cv2.cvtColor(frame[: int(frame.shape[0] * 0.13)], cv2.COLOR_BGR2HSV)
    red = cv2.inRange(top, (0, 170, 130), (6, 255, 255)) | cv2.inRange(top, (174, 170, 130), (180, 255, 255))
    x = int(0.215 * WIDTH)  # lewy koniec paska
    return any(
        bx - 14 <= x <= bx + w and bx > 0.18 * WIDTH and 14 <= h <= 30 and area > 0.8 * w * h
        for bx, y, w, h, area in _boxes(red, 60)
    )


def has_pause(frame):
    """Jasna ikona pauzy w lewym górnym rogu: trwa walka i nie zasłania jej żadne okno."""
    corner = frame[: int(frame.shape[0] * 0.13), : int(0.17 * WIDTH)].min(axis=2)
    bars = [b for b in _boxes(cv2.inRange(corner, 225, 255), 1)
            if 9 <= b[2] <= 25 and 24 <= b[3] <= 52 and b[4] > 0.75 * b[2] * b[3]]
    return any(abs(a[1] - b[1]) < 5 and abs(a[3] - b[3]) < 6 and 12 < b[0] - a[0] < 40 for a in bars for b in bars)


class Reader:
    def __init__(self):
        from rapidocr import RapidOCR

        self._ocr = RapidOCR(params={"Global.log_level": "error"})

    def read(self, frame, min_score=0.7):
        r = self._ocr(frame, use_cls=False)
        if r.boxes is None:
            return []
        h, w = frame.shape[:2]
        return [
            Text(t.strip(), float(b[:, 0].mean() / w), float(b[:, 1].mean() / h))
            for b, t, s in zip(r.boxes, r.txts, r.scores)
            if s >= min_score and t.strip()
        ]
