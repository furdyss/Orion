"""Ruch między klatkami: przesunięcie kamery i pociski lecące w bohatera.

Kolorem nie da się odróżnić pocisku wroga od własnego, dlatego liczy się tylko tor lotu:
zagrożeniem jest to, co za chwilę przetnie pozycję bohatera.
"""
import math
from dataclasses import dataclass

import cv2
import numpy as np

from .vision import WIDTH

SCALE = 2             # analiza w połowie rozdzielczości
BODY = 45             # o tyle px pod paskiem HP jest środek postaci
HERO_R = 38           # promień trafienia bohatera
MIN_SPEED, MAX_SPEED = 90, 1500  # px/s przy szerokości WIDTH
HORIZON = 1.1         # tyle sekund naprzód patrzymy
NEAR = 110            # bliżej są zwierzaki i własne strzały bohatera; na unik i tak za późno
BEAM = 260            # dłuższe plamy to promienie, nie pociski


@dataclass(frozen=True)
class Shot:
    x: float   # px przy szerokości WIDTH
    y: float
    vx: float  # px/s względem podłoża
    vy: float
    r: float   # promień


def _small(frame):
    return cv2.resize(frame, None, fx=1 / SCALE, fy=1 / SCALE, interpolation=cv2.INTER_AREA)


def camera_shift(prev, cur):
    """O ile px (dx, dy) przesunęło się tło od prev do cur. None, gdy obraz się nie zgadza."""
    h = prev.shape[0]
    a, b = (
        cv2.resize(cv2.cvtColor(f[int(h * 0.15) : int(h * 0.7)], cv2.COLOR_BGR2GRAY), None, fx=0.25, fy=0.25,
                   interpolation=cv2.INTER_AREA).astype(np.float32)
        for f in (prev, cur)
    )
    a, b = cv2.Laplacian(a, cv2.CV_32F), cv2.Laplacian(b, cv2.CV_32F)
    window = cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F)
    (dx, dy), response = cv2.phaseCorrelate(np.clip(a, -20, 20), np.clip(b, -20, 20), window)
    return (dx * 4, dy * 4) if response > 0.08 else None


def _shifted(img, shift):
    m = np.float32([[1, 0, shift[0] / SCALE], [0, 1, shift[1] / SCALE]])
    return cv2.warpAffine(img, m, img.shape[1::-1], borderMode=cv2.BORDER_REPLICATE)


def _objects(img):
    """Maska jasnych rzeczy wyraźnie innych niż podłoże wokół nich."""
    h, w = img.shape[:2]
    ground = cv2.medianBlur(cv2.resize(img, (w // 6, h // 6), interpolation=cv2.INTER_AREA), 15)
    ground = cv2.resize(ground, (w, h), interpolation=cv2.INTER_LINEAR)
    return (cv2.absdiff(img, ground).max(axis=2) > 60) & (img.max(axis=2) > 150)


def find_shots(a, b, c, dt, hero, mask_circle=None):
    """Lecące obiekty w klatce c. Klatki a, b, c dzieli po dt sekund; hero to pasek HP bohatera."""
    sab, sbc = camera_shift(a, b), camera_shift(b, c)
    if sab is None or sbc is None:
        return []
    c2 = _small(c)
    b2 = _shifted(_small(b), sbc)
    a2 = _shifted(_small(a), (sab[0] + sbc[0], sab[1] + sbc[1]))
    moved = np.minimum(cv2.absdiff(c2, b2).max(axis=2), cv2.absdiff(c2, a2).max(axis=2)) > 35
    mask = _objects(c2).astype(np.uint8)
    h, w = mask.shape
    mask[: int(h * 0.12)] = 0
    mask[int(h * 0.93) :] = 0
    hx, hy = hero.x / SCALE, (hero.y + BODY) / SCALE
    cv2.circle(mask, (int(hx), int(hy)), NEAR // SCALE, 0, -1)
    if mask_circle:
        x, y, r = mask_circle
        cv2.circle(mask, (int(x / SCALE), int(y / SCALE)), int(r / SCALE), 0, -1)

    n, labels, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    moving = np.bincount(labels[moved], minlength=n)
    order = [i for i in range(1, n)
             if 10 <= stats[i][4] <= 2500 and moving[i] > 0.25 * stats[i][4]
             and max(stats[i][2:4]) * SCALE <= BEAM]
    order.sort(key=lambda i: math.hypot(centers[i][0] - hx, centers[i][1] - hy))

    pad = 24  # żeby śledzić też obiekty przy krawędzi ekranu
    a2, b2, c2 = (cv2.copyMakeBorder(i, pad, pad, pad, pad, cv2.BORDER_REPLICATE) for i in (a2, b2, c2))
    h, w = c2.shape[:2]
    reach = int(MAX_SPEED * dt / SCALE) + 1
    shots = []
    for i in order[:40]:
        x0, y0, bw, bh = stats[i][:4]
        # Smuga ciągnie się za pociskiem, więc przy długiej plamie bierzemy koniec bliższy bohaterowi.
        px = float(np.clip(hx, x0, x0 + bw - 1)) if bw > 40 else float(centers[i][0])
        py = float(np.clip(hy, y0, y0 + bh - 1)) if bh > 40 else float(centers[i][1])
        s = int(np.clip(max(bw, bh) * 0.7, 8, 20))
        x1, y1 = int(px) + pad - s, int(py) + pad - s
        x2, y2 = x1 + 2 * s, y1 + 2 * s
        patch = c2[y1:y2, x1:x2]
        sx1, sy1, sx2, sy2 = max(0, x1 - reach), max(0, y1 - reach), min(w, x2 + reach), min(h, y2 + reach)
        if patch.shape[:2] != (2 * s, 2 * s):
            continue
        _, score, _, (mx, my) = cv2.minMaxLoc(cv2.matchTemplate(b2[sy1:sy2, sx1:sx2], patch, cv2.TM_CCOEFF_NORMED))
        if score < 0.6:
            continue
        # Prawdziwy pocisk był klatkę wcześniej o drugie tyle dalej na tym samym torze.
        ox, oy = x1 - sx1 - mx, y1 - sy1 - my
        ax1, ay1, ax2, ay2 = x1 - 2 * ox - 6, y1 - 2 * oy - 6, x2 - 2 * ox + 6, y2 - 2 * oy + 6
        if ax1 < 0 or ay1 < 0 or ax2 > w or ay2 > h:
            continue
        if cv2.matchTemplate(a2[ay1:ay2, ax1:ax2], patch, cv2.TM_CCOEFF_NORMED).max() < 0.5:
            continue
        vx, vy = ox * SCALE / dt, oy * SCALE / dt
        if MIN_SPEED <= math.hypot(vx, vy) <= MAX_SPEED:
            shots.append(Shot(px * SCALE, py * SCALE, vx, vy, min(26.0, max(6.0, min(bw, bh) * SCALE / 2))))
    return shots


def miss_distance(shot, x, y, vx=0.0, vy=0.0, horizon=HORIZON):
    """(najmniejszy odstęp od punktu poruszającego się z prędkością vx, vy; kiedy to nastąpi)."""
    rx, ry = shot.x - x, shot.y - y
    ux, uy = shot.vx - vx, shot.vy - vy
    t = -(rx * ux + ry * uy) / max(ux * ux + uy * uy, 1e-6)
    t = min(max(t, 0.0), horizon)
    return math.hypot(rx + ux * t, ry + uy * t) - shot.r, t


def threats(shots, hero, velocity=(0.0, 0.0)):
    """Pociski, które trafią stojącego bohatera. velocity = jego obecna prędkość.

    Smuga i zwierzaki biegnące za bohaterem nie zbliżają się do niego, więc odpadają.
    """
    out = []
    for s in shots:
        rx, ry = hero.x - s.x, hero.y + BODY - s.y
        closing = ((s.vx - velocity[0]) * rx + (s.vy - velocity[1]) * ry) / max(math.hypot(rx, ry), 1.0)
        gap, t = miss_distance(s, hero.x, hero.y + BODY)
        if closing > 80 and gap < HERO_R and 0 < t < HORIZON:
            out.append(s)
    return out
