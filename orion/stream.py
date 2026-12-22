"""Podgląd ekranu na żywo: wideo z urządzenia dekodowane w tle. Zrzuty są za wolne, by śledzić pociski."""
import subprocess
import threading
import time
from collections import deque

import av
import cv2
import numpy as np

from .vision import WIDTH

STEP = 0.1        # odstęp klatek do liczenia prędkości
KEEP_EVERY = 0.03  # nie trzymaj klatek częściej
FRESH = 0.5       # starsza klatka nie nadaje się do walki
ATTEMPTS = 4


def pick(frames, now):
    """Z listy (czas, klatka) wybiera trzy klatki co ok. STEP sekund: (a, b, c, dt) albo None."""
    if len(frames) < 3 or now - frames[-1][0] > FRESH:
        return None
    tc, c = frames[-1]
    tb, b = min(frames, key=lambda f: abs(tc - STEP - f[0]))
    ta, a = min(frames, key=lambda f: abs(tb - STEP - f[0]))
    if not all(0.06 <= d <= 0.17 for d in (tc - tb, tb - ta)):
        return None
    return a, b, c, (tc - ta) / 2


def decode_raw(data):
    """Obraz z polecenia screencap bez -p: nagłówek (3 lub 4 liczby) i piksele RGBA."""
    if len(data) < 12:
        return None
    w, h = (int(v) for v in np.frombuffer(data, "<u4", 2))
    header = len(data) - w * h * 4
    if header not in (12, 16):
        return None
    return cv2.cvtColor(np.frombuffer(data, np.uint8, offset=header).reshape(h, w, 4), cv2.COLOR_RGBA2BGR)


class Stream:
    """Wątek z podglądem ekranu: nagrywanie, a gdy się nie da, szybkie zrzuty. dead = nic z tego nie działa."""

    def __init__(self, adb, serial, size, pause=1.0, log=print):
        w, h = size
        self.height = round(h * (WIDTH / w))
        self.adb = [adb, "-s", serial, "exec-out"]
        self.cmd = [*self.adb, "screenrecord", "--output-format=h264", "--bit-rate", "8000000"]
        self.pause, self.log = pause, log
        self.dead = False
        self._frames = deque(maxlen=12)
        self._stop = threading.Event()
        self._proc = None
        threading.Thread(target=self._run, daemon=True).start()

    def frames(self):
        return list(self._frames)

    def stop(self):
        self._stop.set()
        if self._proc:
            self._proc.kill()

    def _run(self):
        failures = 0
        while not self._stop.is_set() and failures < ATTEMPTS:
            # Mniejszy obraz jest szybszy, ale nie każdy koder go przyjmie.
            size = ["--size", f"{WIDTH}x{self.height // 16 * 16}"] if failures % 2 == 0 else []
            try:
                got = self._record([*self.cmd, *size, "-"])
            except Exception as e:  # podgląd to dodatek: jego błąd nie może zatrzymać gry
                self.log(f"Błąd podglądu na żywo: {e}")
                got = 0
            failures = 0 if got else failures + 1  # nagranie samo kończy się po 3 minutach
            if not got:
                self._stop.wait(self.pause)
        if not self._stop.is_set():
            self._screenshots()
        self.dead = True

    def _add(self, when, img):
        if img.shape[:2] != (self.height, WIDTH):
            img = cv2.resize(img, (WIDTH, self.height), interpolation=cv2.INTER_AREA)
        self._frames.append((when, img))

    def _screenshots(self):
        """Surowe zrzuty jeden za drugim. Na emulatorach bywają dość szybkie, na telefonach rzadko."""
        self.log("Nagrywanie ekranu nie działa na tym urządzeniu, próbuję szybkich zrzutów.")
        warned, spent = False, deque(maxlen=20)
        while not self._stop.is_set():
            start = time.monotonic()
            try:
                p = subprocess.run([*self.adb, "screencap"], capture_output=True, stdin=subprocess.DEVNULL, timeout=10)
                img = decode_raw(p.stdout)
            except (OSError, subprocess.TimeoutExpired):
                img = None
            if img is None:
                break
            self._add((start + time.monotonic()) / 2, img)
            spent.append(time.monotonic() - start)
            if len(spent) == 20 and not warned and sorted(spent)[10] > 0.16:
                warned = True
                self.log("Zrzuty są za wolne, więc nie widzę pocisków. Reszta działa.")
            self._stop.wait(KEEP_EVERY - spent[-1])
        if not self._stop.is_set():
            self.log("Podgląd na żywo nie działa. Gram na zwykłych zrzutach i nie widzę pocisków.")

    def _record(self, cmd):
        codec = av.CodecContext.create("h264", "r")
        codec.thread_count = 1  # wątki dekodera dokładają opóźnienie
        count, last = 0, 0.0
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL) as p:
            self._proc = p
            while not self._stop.is_set():
                data = p.stdout.read1(1 << 16)
                if not data:
                    break
                try:
                    decoded = [f for packet in codec.parse(data) for f in codec.decode(packet)]
                except av.error.FFmpegError:
                    continue
                for f in decoded:
                    count += 1
                    now = time.monotonic()
                    if now - last < KEEP_EVERY:
                        continue
                    last = now
                    self._add(now, f.to_ndarray(format="bgr24"))
            p.kill()
        return count
