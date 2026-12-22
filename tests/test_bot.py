import av
import cv2
import numpy as np
import yaml
from pathlib import Path

from orion.bot import Bot
from orion.device import DeviceError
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

    def recent(self, now):
        return None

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


FLOOR = cv2.resize(np.random.default_rng(3).integers(60, 110, (98, 45, 3), np.uint8), (720, 1560),
                   interpolation=cv2.INTER_NEAREST)


def battle_frame(balls=(), pause=True, hero_y=900):
    img = FLOOR.copy()
    for x in (27, 52) if pause else ():
        cv2.rectangle(img, (x, 140), (x + 16, 178), (255, 255, 255), -1)
    cv2.rectangle(img, (315, hero_y), (405, hero_y + 14), (25, 25, 25), -1)
    cv2.rectangle(img, (317, hero_y + 2), (403, hero_y + 12), (40, 235, 50), -1)
    for x, y in balls:
        cv2.circle(img, (x, y), 16, (255, 120, 255), -1)
        cv2.circle(img, (x, y), 7, (255, 255, 255), -1)
    return img


class StreamingDevice(FakeDevice):
    width, height = 720, 1560
    trio = None

    def recent(self, now):
        return self.trio


def test_dodges_shot_seen_in_stream():
    dev = StreamingDevice()
    dev.trio = (*[battle_frame([(360, 480 + 40 * i)]) for i in range(3)], 0.1)
    bot, _, _ = make([BATTLE] * 9, dev)
    bot.tick()
    assert dev.calls == []  # po czytaniu napisów obraz jest nieaktualny, najpierw spójrz jeszcze raz
    bot.tick()
    kind, x1, y1, x2, y2, ms = dev.calls[0]
    assert kind == "swipe" and abs(x2 - x1) > 50


def test_pause_icon_means_battle_when_text_is_unreadable():
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([[]] * 9, dev)
    bot.tick()
    assert bot.in_battle


def test_reads_screen_when_window_covers_battle():
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([BATTLE, SKILL], dev)
    bot.tick()
    dev.trio = (*[battle_frame(pause=False)] * 3, 0.1)
    bot.tick()
    assert not any(c[0] == "tap" for c in dev.calls)  # jedna klatka bez ikony to może być błysk
    bot.tick()
    assert dev.calls[-1][0] == "tap"


def test_picks_card_even_if_names_stay_unreadable():
    bot, dev, _ = make([[T("Rare", 0.2, 0.36), T("Epic", 0.5, 0.36)]] * 99)
    for _ in range(20):
        bot.tick()
    assert any(c[0] == "tap" for c in dev.calls)


def test_plays_next_chapter_and_logs_waves():
    wave = [T("Lv.3", 0.5, 0.1), T("12", 0.53, 0.14)]
    end = [T("Challenge has ended", 0.5, 0.2)]
    bot, _, logs = make([MENU, wave, end, MENU, BATTLE, end, MENU], runs=2)
    bot.run()
    assert bot.runs == 2 and "Fala 12" in logs


def test_does_not_stop_to_read_while_battle_is_visible():
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([BATTLE], dev)  # drugie czytanie napisów rzuciłoby wyjątek
    for _ in range(12):
        bot.tick()


def test_learns_touch_delay_of_device():
    dev = StreamingDevice()
    bot, _, _ = make([BATTLE] * 99, dev)
    dev.trio = (*[battle_frame([(360, 480 + 40 * i)]) for i in range(3)], 0.1)
    dev.swipe = lambda *a: bot.sleep(a[-1] / 1000)
    before = bot.fighter.lag
    for _ in range(8):
        bot.tick()
    assert bot.fighter.lag > before


def test_records_what_bot_sees(tmp_path):
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([BATTLE], dev, tmp=tmp_path)
    bot.record = True
    for _ in range(6):
        bot.tick()
    bot.close()
    video = cv2.VideoCapture(str(next(tmp_path.glob("gra-*.mp4"))))
    assert video.read()[0]


def test_leaves_unknown_window_covering_battle():
    """Poziom widać też spod okna, więc sam napis Lv nie może oznaczać walki."""
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([BATTLE] * 99, dev)
    bot.tick()
    dev.trio = (*[battle_frame(pause=False)] * 3, 0.1)
    for _ in range(40):
        bot.tick()
    assert ("back",) in dev.calls


def test_old_unknown_screen_does_not_trigger_back(tmp_path):
    dev = StreamingDevice()
    clear, covered = [(*[battle_frame(pause=p)] * 3, 0.1) for p in (True, False)]
    bot, _, _ = make([BATTLE] + [[]] * 99, dev, tmp=tmp_path)
    for trio, count in ((clear, 2), (covered, 3), (clear, 20), (covered, 3)):
        dev.trio = trio
        for _ in range(count):
            bot.tick()
    assert ("back",) not in dev.calls


def test_stops_when_same_click_changes_nothing(tmp_path):
    bot, dev, logs = make([SKILL] * 500, tmp=tmp_path)
    bot.run()
    assert "nic nie zmienia" in logs[-1] and len(dev.calls) < 60


def test_does_not_check_foreground_app_during_visible_battle():
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([BATTLE] * 9, dev)
    bot.tick()
    dev.foreground = lambda: 1 / 0  # trwa ułamek sekundy, w którym bot nie unika
    for _ in range(25):
        bot.tick()


def test_last_error_is_in_the_reason():
    dev = FakeDevice()
    bot, _, logs = make([], dev)

    def broken():
        raise DeviceError("telefon blokuje dotyk")

    dev.foreground = broken
    bot.run()
    assert "telefon blokuje dotyk" in logs[-1]


def test_files_in_folder_with_polish_name(tmp_path):
    folder = tmp_path / "Łódź zażółć" / "debug"
    dev = StreamingDevice()
    dev.trio = (*[battle_frame()] * 3, 0.1)
    bot, _, _ = make([BATTLE], dev, tmp=folder)
    bot.record = True
    for _ in range(4):
        bot.tick()
    bot.close()
    path = bot._save(battle_frame())
    assert path.stat().st_size > 1000
    with av.open(next(folder.glob("gra-*.mp4")).open("rb")) as video:
        assert next(video.decode(video=0)).width == 360
