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


def _enemy_bars(red, dark):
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
        right = _run_length(dark[cy] > 0, end + 1, 1)
        if left >= 3 and 48 <= left + right <= 92:
            bar = Bar(end - left + (left + right) / 2, float(cy), left + right)
            if all(abs(bar.x - o.x) > 20 or abs(bar.y - o.y) > 8 for o in bars):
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
        Bar(x + w / 2, y + h / 2, w)
        for x, y, w, h, area in _boxes(green, 9)
        if 20 <= w <= 115 and 5 <= h <= 24 and area > 0.5 * w * h and _dark_frame(gray, x, y, w, h)
    ]
    return max(heroes, key=lambda b: b.w, default=None), _enemy_bars(red, dark)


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
