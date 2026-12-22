"""Decyzje w walce: stój i strzelaj, uciekaj od bliskich wrogów, szukaj wyjścia."""
import math

from .vision import WIDTH


class Fighter:
    """step() zwraca (dx, dy, ms): kierunek joysticka i czas, albo None = stój i strzelaj."""

    def __init__(self, cfg, now=0.0):
        self.cfg = cfg
        self.side = 1
        self.last_enemy = now
        self.last_move = now
        self.explored = 0
        self.prev_hero = None

    def step(self, hero, enemies, height, now):
        if enemies:
            self.last_enemy = now
            self.explored = 0
        if hero is None:
            # Bohatera zasłaniają efekty: ruszaj się na przemian, żeby nie stać w ogniu.
            return self._strafe(now)

        radius = self.cfg["danger_radius"] * WIDTH
        near = [e for e in enemies if math.hypot(e.x - hero.x, e.y - hero.y) < radius]
        if near:
            self.last_move = now
            return self._flee(hero, near, height, radius)
        if now - self.last_enemy > self.cfg["explore_after"]:
            return self._explore(hero, now)
        return self._strafe(now, hero)

    def _flee(self, hero, near, height, radius):
        """Z 16 kierunków wybiera ten, który najbardziej oddala od wrogów i nie wpycha w ścianę."""
        reach = radius * 0.6

        def score(a):
            x, y = hero.x + math.cos(a) * reach, hero.y + math.sin(a) * reach
            gap = min(math.hypot(e.x - x, e.y - y) for e in near)
            wall = min(x - 0.1 * WIDTH, 0.9 * WIDTH - x, y - 0.2 * height, 0.72 * height - y)
            return gap + 3 * min(0, wall)

        a = max((i * math.pi / 8 for i in range(16)), key=score)
        return math.cos(a), math.sin(a), self.cfg["dodge_ms"]

    def _strafe(self, now, hero=None):
        if now - self.last_move < self.cfg["stand_seconds"]:
            return None
        self.last_move = now
        self.side = -self.side
        if hero is not None and hero.x < 0.25 * WIDTH:
            self.side = 1
        elif hero is not None and hero.x > 0.75 * WIDTH:
            self.side = -1
        return self.side, 0.0, self.cfg["strafe_ms"]

    def _explore(self, hero, now):
        """Najpierw w górę (tam są przejścia); gdy bohater utknął, obejdź przeszkodę bokiem."""
        stuck = self.prev_hero and math.hypot(hero.x - self.prev_hero.x, hero.y - self.prev_hero.y) < 12
        self.prev_hero = hero
        self.last_move = now
        self.explored = self.explored + 1 if stuck else 0
        moves = [(0, -1), (0.7, -0.7), (-1, 0), (-0.7, -0.7), (1, 0), (0, 1)]
        dx, dy = moves[self.explored % len(moves)]
        return dx, dy, 700
