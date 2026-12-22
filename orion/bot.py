"""Pętla główna: zrzut ekranu -> rozpoznanie -> ruch."""
import time
from pathlib import Path

import av
import cv2

from .battle import LAG, Fighter
from .device import DeviceError
from .motion import camera_shift, find_shots, threats
from .screens import Action, decide
from .vision import WIDTH, boss_alive, find_bars, has_pause, normalize

OCR_EVERY = 3.0       # w walce czytaj napisy co tyle sekund
OCR_RARELY = 15.0     # a gdy widać ikonę pauzy, tak rzadko: czytanie trwa ok. 0,6 s i wtedy bot stoi
VIDEO_LAG = 0.1       # opóźnienie samego obrazu
UNKNOWN_BACK = 8.0    # nieznany ekran: po tylu sekundach naciśnij Wstecz
UNKNOWN_LIMIT = 10    # po tylu nieudanych próbach zakończ
START_LIMIT = 4
SAME_LIMIT = 25        # tyle razy z rzędu to samo kliknięcie = coś jest nie tak
WAIT_LIMIT = 6.0      # tyle sekund czekaj na koniec animacji, potem klikaj mimo wszystko


def _walked(frame1, hero1, frame2, hero2):
    """O ile px bohater przeszedł po podłodze, po odjęciu ruchu kamery."""
    if frame1.shape != frame2.shape:
        return None
    shift = camera_shift(frame1, frame2)
    return shift and (hero2.x - hero1.x - shift[0], hero2.y - hero1.y - shift[1])


class Bot:
    def __init__(self, device, reader, cfg, dry_run=False, clock=time.monotonic, sleep=time.sleep,
                 log=print, debug_dir="debug"):
        self.dev, self.reader, self.cfg = device, reader, cfg
        self.dry, self.clock, self.sleep, self.log = dry_run, clock, sleep, log
        self.debug_dir = Path(debug_dir)
        now = clock()
        self.started = now
        self.fighter = Fighter(cfg["battle"], now)
        self.in_battle = self.pending_start = False
        self.runs = self.start_taps = self.backs = self.errors = 0
        self.last_ocr = self.last_app_check = float("-inf")
        self.unknown_since = self.wait_since = None
        self.pause_seen = False
        self.hidden = 0       # od ilu klatek nie widać ikony pauzy
        self.lag = LAG
        self.record, self.video = False, None
        self.trio = None      # trzy ostatnie klatki z podglądu na żywo
        self.before = None    # (klatka, bohater) sprzed ostatniego ruchu
        self.wave = ""
        self.same = (None, 0)  # (ostatnie kliknięcie, ile razy z rzędu)

    def run(self):
        reason = None
        while reason is None:
            try:
                reason = self.tick()
                self.errors = 0
            except DeviceError as e:
                self.errors += 1
                self.log(f"Błąd połączenia ({self.errors}/5): {e}")
                if self.errors >= 5:
                    reason = str(e)
                self.sleep(2)
        self.log(f"Koniec: {reason}. Rozegrane gry: {self.runs}.")

    def tick(self):
        """Jeden krok. Zwraca powód zakończenia albo None."""
        now = self.clock()
        limit = self.cfg["limits"]["max_minutes"]
        if limit and now - self.started > limit * 60:
            return "minął limit czasu"
        fighting = self.in_battle and self.pause_seen and not self.hidden  # grę widać, nie trzeba pytać
        if now - self.last_app_check > 10 and not fighting:
            ready = self._ensure_game()
            self.last_app_check = now
            if not ready:
                return None

        self.trio = self.dev.recent(now)
        frame = self.trio[2] if self.trio else normalize(self.dev.screenshot())
        hero, enemies = find_bars(frame)
        pause = has_pause(frame)
        self.pause_seen |= pause
        self.hidden = 0 if pause else self.hidden + 1
        covered = self.pause_seen and self.hidden >= 2  # okno zasłania ekran walki
        every = OCR_RARELY if self.pause_seen else OCR_EVERY
        if self.in_battle and (hero or pause) and not covered and now - self.last_ocr < every:
            self.unknown_since = self.wait_since = None
            self.backs, self.same = 0, (None, 0)
            self._fight(hero, enemies, frame, now)
            return None

        self.last_ocr = now
        patient = self.wait_since is None or now - self.wait_since < WAIT_LIMIT
        action = decide(self.reader.read(frame), self.cfg["skills"], patient)
        if action.kind == "unknown" and pause:
            action = Action("battle")
        elif action.kind == "battle" and covered:
            action = Action("unknown")  # napisy walki widać też spod okna, które ją zasłania
        if action.kind in ("tap", "back"):
            self.same = (action, self.same[1] + 1 if self.same[0] == action else 1)
            if self.same[1] > SAME_LIMIT:
                return f"klikanie „{action.note}” nic nie zmienia (zrzut: {self._save(frame)})"
        if action.kind != "wait":
            self.wait_since = None
        if action.kind != "unknown":
            self.unknown_since, self.backs = None, 0
        return getattr(self, f"_on_{action.kind}")(action, hero, enemies, frame, now)

    # --- reakcje na ekrany ---

    def _on_battle(self, action, hero, enemies, frame, now):
        if not self.in_battle:
            self.in_battle = True
            self.wave, self.before = "", None
            self.fighter = Fighter(self.cfg["battle"], now)
            if self.pending_start:
                self.runs += 1
                self.log(f"Gra nr {self.runs}")
            self.pending_start, self.start_taps = False, 0
        if action.note and action.note != self.wave:
            self.wave = action.note
            self.log(f"Fala {self.wave}")
        if hero is None:
            self._fight(hero, enemies, frame, now)
        # Gdy widać bohatera, najpierw spójrz jeszcze raz: podczas czytania napisów obraz się zestarzał.

    def _on_tap(self, action, *_):
        self.log(f"Klikam: {action.note}")
        self._tap(action)
        self.sleep(1.0)

    def _on_wait(self, action, hero, enemies, frame, now):
        if self.wait_since is None:
            self.wait_since = now
        self.sleep(0.4)

    def _on_back(self, action, *_):
        self.log(action.note)
        self._back()
        self.sleep(1.5)

    def _on_start(self, action, *_):
        self.in_battle = False
        limit = self.cfg["limits"]["max_runs"]
        if limit and self.runs >= limit:
            return "osiągnięto limit gier"
        if self.start_taps >= START_LIMIT:
            return "gra nie startuje mimo klikania Start"
        self.start_taps += 1
        self.pending_start = True
        self.log("Klikam: Start")
        self._tap(action)
        self.sleep(3.0)

    def _on_no_energy(self, action, *_):
        self.in_battle = False
        if not self.cfg["limits"]["wait_for_energy"]:
            return f"brak energii ({action.note})"
        self.log(f"Czekam na energię ({action.note})")
        self.sleep(60)

    def _on_unknown(self, action, hero, enemies, frame, now):
        if self.unknown_since is None:
            self.unknown_since = now
        if now - self.unknown_since < UNKNOWN_BACK:
            # Napisy bywają zasłonięte przez efekty; jeśli widać bohatera, walcz dalej.
            if self.in_battle and hero:
                self._fight(hero, enemies, frame, now)
            else:
                self.sleep(0.7)
            return None
        self.unknown_since = None
        self.backs += 1
        path = self._save(frame)
        if self.backs > UNKNOWN_LIMIT:
            return f"nie rozpoznaję ekranu (zrzut: {path})"
        self.log(f"Nieznany ekran, cofam (zrzut: {path})")
        self._back()
        self.sleep(1.5)

    # --- sterowanie ---

    def _ensure_game(self):
        package = self.cfg["package"]
        current = self.dev.foreground()
        if current is None or current == package:
            return True
        self.log(f"Na wierzchu jest {current}, wracam do gry")
        if self.dry:
            return False
        if current == "com.android.vending":  # okno płatności Google Play
            self.dev.back()
            self.sleep(1.5)
        self.dev.launch(package)
        self.sleep(5)
        return False

    def _fight(self, hero, enemies, frame, now):
        shots, velocity, moved = self._motion(hero, frame)
        self.fighter.lag = self.lag
        move = self.fighter.step(hero, enemies, frame.shape[0], now, shots, velocity, moved, boss_alive(frame))
        if self.record:
            self._film(frame, hero, enemies, shots, move)
        self.before = (frame, hero) if move else None
        if move is None:
            self.sleep(0.05)
            return
        dx, dy, ms = move
        w, h = self.dev.width, self.dev.height
        jx, jy = self.cfg["battle"]["joystick"]
        r = self.cfg["battle"]["joystick_radius"] * w
        if self.dry:
            self.log(f"[test] ruch ({dx:+.1f}, {dy:+.1f}) {ms} ms, wrogów: {len(enemies)}")
            self.sleep(0.3)
        else:
            start = self.clock()
            self.dev.swipe(jx * w, jy * h, jx * w + dx * r, jy * h + dy * r, ms)
            delay = VIDEO_LAG + self.clock() - start - ms / 1000
            self.lag += 0.3 * (min(max(delay, 0.12), 0.8) - self.lag)

    def _motion(self, hero, frame):
        """(pociski, prędkość bohatera, jego przesunięcie od ostatniego ruchu)"""
        shots, velocity, moved = [], (0.0, 0.0), None
        if hero and self.before and self.before[1]:
            moved = _walked(*self.before, frame, hero)
        if hero and self.trio:
            a, b, c, dt = self.trio
            jx, jy = self.cfg["battle"]["joystick"]
            joystick = (jx * WIDTH, jy * c.shape[0], 1.6 * self.cfg["battle"]["joystick_radius"] * WIDTH)
            shots = find_shots(a, b, c, dt, hero, joystick)
            earlier = find_bars(b)[0] if shots else None
            step = _walked(b, earlier, c, hero) if earlier else None
            if step:
                velocity = step[0] / dt, step[1] / dt
        return shots, velocity, moved

    def _tap(self, action):
        if not self.dry:
            self.dev.tap(action.x * self.dev.width, action.y * self.dev.height)

    def _back(self):
        if not self.dry:
            self.dev.back()

    def _film(self, frame, hero, enemies, shots, move):
        """Nagranie tego, co bot widzi: ramki wrogów, tory pocisków (czerwone = groźne) i ruch bohatera."""
        img, danger = frame.copy(), threats(shots, hero) if hero else []
        for s in shots:
            color = (0, 0, 255) if s in danger else (255, 255, 0)
            cv2.arrowedLine(img, (int(s.x), int(s.y)), (int(s.x + s.vx * 0.3), int(s.y + s.vy * 0.3)), color, 4)
        for e in enemies:
            cv2.rectangle(img, (int(e.x - 34), int(e.y - 9)), (int(e.x + 34), int(e.y + 9)), (0, 255, 255), 2)
        if hero and move:
            x, y = int(hero.x), int(hero.y + 45)
            cv2.arrowedLine(img, (x, y), (int(x + move[0] * 130), int(y + move[1] * 130)), (0, 255, 0), 6)
        note = f"{time.strftime('%H:%M:%S')} lag {self.lag:.2f} {'live' if self.trio else 'zrzut'}"
        cv2.putText(img, note, (10, img.shape[0] - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        img = cv2.resize(img, (img.shape[1] // 4 * 2, img.shape[0] // 4 * 2), interpolation=cv2.INTER_AREA)
        if self.video is None:
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            path = self.debug_dir / f"gra-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
            # Otwieramy plik sami, bo OpenCV na Windows nie radzi sobie z polskimi znakami w ścieżce.
            self.video_file = path.open("wb")
            self.video = av.open(self.video_file, "w", format="mp4")
            codec = self.video.add_stream("mpeg4", rate=5, bit_rate=2_000_000).codec_context
            codec.width, codec.height, codec.pix_fmt = img.shape[1], img.shape[0], "yuv420p"
            self.log(f"Nagrywam podgląd: {path}")
        self.video.mux(self.video.streams[0].encode(av.VideoFrame.from_ndarray(img, "bgr24")))

    def close(self):
        if self.video:
            self.video.mux(self.video.streams[0].encode())
            self.video.close()
            self.video_file.close()
            self.video = None

    def _save(self, frame):
        self.debug_dir.mkdir(parents=True, exist_ok=True)
        path = self.debug_dir / f"nieznany-{time.strftime('%H%M%S')}.png"
        path.write_bytes(cv2.imencode(".png", frame)[1].tobytes())
        return path
