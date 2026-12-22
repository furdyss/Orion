"""Decyzje w walce: omijaj pociski, uciekaj od bliskich wrogów, stój i strzelaj, szukaj przejścia."""
import math

import numpy as np

from .motion import BODY, HORIZON, threats
from .vision import WIDTH

SPEED = 350       # px/s bohatera przy szerokości WIDTH (zmierzone na nagraniach)
LAG = 0.25        # tyle sekund mija od zrobienia obrazu do ruchu bohatera
BLOCKED_FOR = 1.5  # tak długo pamiętamy, że w danym kierunku jest ściana
DIRECTIONS = [(math.cos(i * math.pi / 8), math.sin(i * math.pi / 8)) for i in range(16)]


class Fighter:
    """step() zwraca (dx, dy, ms): kierunek joysticka i czas, albo None = stój i strzelaj."""

    def __init__(self, cfg, now=0.0):
        self.cfg = cfg
        self.side = 1
        self.last_enemy = now
        self.last_move = now
        self.last = None      # ostatni ruch
        self.blocked = []     # (dx, dy, do kiedy)
        self._reset_search()

    def step(self, hero, enemies, height, now, shots=(), velocity=(0.0, 0.0), moved=None, boss=False):
        """moved = o ile px bohater naprawdę się przesunął od ostatniego ruchu (None = nie wiadomo)."""
        stuck = self._check_wall(moved, now)
        if enemies or boss:
            self.last_enemy = now
            self._reset_search()
        self.last = self._choose(hero, enemies, height, now, shots, velocity, stuck)
        if self.last:
            self.last_move = now
        return self.last

    def _choose(self, hero, enemies, height, now, shots, velocity, stuck):
        if hero is None:
            # Bohatera zasłaniają efekty: ruszaj się na przemian, żeby nie stać w ogniu.
            return self._strafe(now)
        radius = self.cfg["danger_radius"] * WIDTH
        if threats(shots, hero, velocity) or any(math.hypot(e.x - hero.x, e.y - hero.y) < radius for e in enemies):
            return self._escape(hero, enemies, shots, height, radius)
        if now - self.last_enemy > self.cfg["explore_after"]:
            return self._explore(hero, stuck)
        return self._strafe(now, hero)

    def _check_wall(self, moved, now):
        self.blocked = [b for b in self.blocked if b[2] > now]
        if self.last is None or moved is None:
            return False
        dx, dy, ms = self.last
        stuck = math.hypot(*moved) < 0.3 * SPEED * ms / 1000
        if stuck:
            self.blocked.append((dx, dy, now + BLOCKED_FOR))
        return stuck

    def _escape(self, hero, enemies, shots, height, radius):
        """Sprawdza 16 kierunków i wybiera ten, który omija pociski, wrogów i ściany."""
        t = np.arange(0, HORIZON + LAG, 0.05)
        run = np.clip(t - LAG, 0, self.cfg["dodge_ms"] / 1000) * SPEED
        reach = radius * 0.6

        def score(d):
            clear = 80.0
            for s in shots:
                gap = np.hypot(s.x + s.vx * t - hero.x - d[0] * run, s.y + s.vy * t - hero.y - BODY - d[1] * run)
                clear = min(clear, float(gap.min()) - s.r)
            x, y = hero.x + d[0] * reach, hero.y + d[1] * reach
            far = min([radius * 1.5] + [math.hypot(e.x - x, e.y - y) for e in enemies])
            wall = min(x - 0.1 * WIDTH, 0.9 * WIDTH - x, y - 0.2 * height, 0.72 * height - y)
            hit_wall = any(d[0] * bx + d[1] * by > 0.7 for bx, by, _ in self.blocked)
            return 4 * clear + far + 3 * min(0, wall) - 400 * hit_wall

        return (*max(DIRECTIONS, key=score), self.cfg["dodge_ms"])

    def _strafe(self, now, hero=None):
        if now - self.last_move < self.cfg["stand_seconds"]:
            return None
        self.side = -self.side
        if hero is not None and hero.x < 0.25 * WIDTH:
            self.side = 1
        elif hero is not None and hero.x > 0.75 * WIDTH:
            self.side = -1
        return self.side, 0.0, self.cfg["strafe_ms"]

    # --- pusta arena: dojdź do drzwi albo do postaci, która czeka na środku ---

    def _reset_search(self):
        self.heading = -1     # najpierw w górę
        self.walked = 0       # kroki w obecnym kierunku
        self.detours = 0
        self.sidestep = False

    def _explore(self, hero, stuck):
        """Drzwi i postacie są na środkowej linii: idź nią w górę, a gdy się nie da, w dół."""
        if self.sidestep:
            self.sidestep = False
        elif stuck:
            self.detours += 1
            if self.detours <= 2:  # obejdź przeszkodę: najpierw z prawej, potem z lewej
                self.sidestep = True
                return (1.0, 0.0, 350) if self.detours == 1 else (-1.0, 0.0, 700)
            self._turn()
        elif self.last and self.last[1]:
            self.detours = 0
        off = hero.x - WIDTH / 2
        if not self.detours and abs(off) > 0.06 * WIDTH:
            return -math.copysign(1.0, off), 0.0, int(min(900, abs(off) / SPEED * 1000))
        self.walked += 1
        if self.walked > 12:
            self._turn()
        return 0, self.heading, 600

    def _turn(self):
        self.heading, self.walked, self.detours = -self.heading, 0, 0
