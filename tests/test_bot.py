import numpy as np
import yaml
from pathlib import Path

from orion.bot import Bot
from orion.vision import Text as T

CFG = yaml.safe_load((Path(__file__).parent.parent / "config.yaml").read_text(encoding="utf-8"))
MENU = [T("30/30", 0.5, 0.05), T("Start", 0.5, 0.82), T("Campaign", 0.5, 0.98)]
BATTLE = [T("Lv.3", 0.5, 0.1)]
SKILL = [T("Rare", 0.2, 0.36), T("Foo", 0.2, 0.39), T("Epic", 0.5, 0.36), T("Multishot", 0.5, 0.39)]
END = [T("Victory", 0.5, 0.2)]


class FakeDevice:
    width, height = 1080, 2340

    def __init__(self, app="com.xq.archeroii"):
        self.app, self.calls = app, []

    def screenshot(self):
        return np.zeros((self.height, self.width, 3), np.uint8)

    def foreground(self):
        return self.app

    def launch(self, package):
        self.calls.append(("launch", package))
        self.app = package

    def tap(self, x, y):
        self.calls.append(("tap", round(x), round(y)))

    def swipe(self, *a):
        self.calls.append(("swipe", *a))

    def back(self):
        self.calls.append(("back",))


class FakeReader:
    def __init__(self, screens):
        self.screens = iter(screens)

    def read(self, frame):
        return next(self.screens)


def make(screens, dev=None, runs=1, dry=False, tmp="debug"):
    t = [0.0]
    cfg = {**CFG, "limits": {"max_runs": runs, "max_minutes": 0, "wait_for_energy": False}}
    logs = []

    def clock():
        t[0] += 0.5
        return t[0]

    dev = dev or FakeDevice()
    bot = Bot(dev, FakeReader(screens), cfg, dry, clock, lambda s: t.__setitem__(0, t[0] + s), logs.append, tmp)
    return bot, dev, logs


def test_full_run():
    bot, dev, logs = make([MENU, BATTLE, SKILL, BATTLE, END, MENU])
    bot.run()
    assert bot.runs == 1 and "limit gier" in logs[-1]
    taps = [c for c in dev.calls if c[0] == "tap"]
    assert taps[0] == ("tap", 540, round(0.82 * 2340))
    assert taps[1] == ("tap", 540, round(0.51 * 2340))


def test_dry_run_touches_nothing():
    bot, dev, _ = make([MENU, BATTLE, SKILL, END, MENU], dry=True)
    bot.run()
    assert dev.calls == []


def test_returns_to_game_from_play_store():
    bot, dev, _ = make([], FakeDevice("com.android.vending"))
    bot.tick()
    assert dev.calls == [("back",), ("launch", "com.xq.archeroii")]


def test_gives_up_when_start_does_nothing():
    bot, _, logs = make([MENU] * 10)
    bot.run()
    assert "nie startuje" in logs[-1]


def test_gives_up_on_unknown_screen(tmp_path):
    bot, dev, logs = make([[]] * 500, tmp=tmp_path)
    bot.run()
    assert "nie rozpoznaję" in logs[-1] and dev.calls.count(("back",)) == 10
