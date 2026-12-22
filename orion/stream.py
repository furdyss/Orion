"""Podgląd ekranu na żywo: wideo z urządzenia dekodowane w tle. Zrzuty są za wolne, by śledzić pociski."""
import subprocess
import threading
import time
from collections import deque

import av
import cv2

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


class Stream:
    """Wątek z nagrywaniem ekranu. dead = urządzenie tego nie potrafi, używaj zrzutów."""

    def __init__(self, adb, serial, size, pause=1.0, log=print):
        w, h = size
        self.height = round(h * WIDTH / w)
        self.cmd = [adb, "-s", serial, "exec-out", "screenrecord", "--output-format=h264", "--bit-rate", "8000000"]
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
            except OSError:
                got = 0
            failures = 0 if got else failures + 1  # nagranie samo kończy się po 3 minutach
            if not got:
                self._stop.wait(self.pause)
        if not self._stop.is_set():
            self.log("Podgląd na żywo nie działa na tym urządzeniu. Gram na zrzutach, ale nie widzę pocisków.")
        self.dead = True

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
                    img = f.to_ndarray(format="bgr24")
                    if img.shape[:2] != (self.height, WIDTH):
                        img = cv2.resize(img, (WIDTH, self.height), interpolation=cv2.INTER_AREA)
                    self._frames.append((now, img))
            p.kill()
        return count
