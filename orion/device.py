"""Połączenie z telefonem lub emulatorem przez ADB."""
import re
import socket
import subprocess

import cv2
import numpy as np

# Domyślne porty: BlueStacks/LDPlayer, MuMu, Nox, MEmu.
EMULATOR_PORTS = (5555, 5557, 7555, 16384, 62001, 21503)


class DeviceError(RuntimeError):
    pass


def _adb_path():
    import adbutils

    return adbutils.adb_path()


def _check_touch(out):
    if "SecurityException" in out or "INJECT_EVENTS" in out:
        raise DeviceError("Telefon blokuje sterowanie. Włącz w Opcjach programisty także "
                          "„Debugowanie USB (Ustawienia zabezpieczeń)” i uruchom telefon ponownie.")


class Device:
    def __init__(self, serial=None, adb=None):
        self.adb = adb or _adb_path()
        self.width = self.height = 0  # rozmiar ostatniego zrzutu
        self.stream = None
        self.server = ("127.0.0.1", 5037)  # serwer ADB
        if serial and ":" in serial:
            self._raw("connect", serial)
        self.serial = serial or self._find()

    def _raw(self, *args, timeout=20):
        try:
            p = subprocess.run([self.adb, *args], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise DeviceError(f"ADB nie odpowiada: {' '.join(args)}") from e
        except OSError as e:
            raise DeviceError(f"Nie mogę uruchomić programu ADB ({self.adb}): {e}") from e
        if p.returncode:
            raise DeviceError((p.stderr or p.stdout).decode(errors="replace").strip())
        return p.stdout

    def _online(self):
        lines = self._raw("devices").decode(errors="replace").splitlines()[1:]
        rows = [line.split("\t") for line in lines if "\t" in line]
        if any(state == "unauthorized" for _, state in rows):
            raise DeviceError("Telefon czeka na zgodę: potwierdź debugowanie USB na jego ekranie.")
        found = [serial for serial, state in rows if state == "device"]
        # Ten sam emulator bywa widoczny dwa razy: emulator-5554 i 127.0.0.1:5555.
        twins = {f"127.0.0.1:{int(s[9:]) + 1}" for s in found if re.fullmatch(r"emulator-\d+", s)}
        return [s for s in found if s not in twins]

    def _find(self):
        found = self._online()
        if not found:
            for port in EMULATOR_PORTS:
                try:
                    self._raw("connect", f"127.0.0.1:{port}", timeout=4)
                except DeviceError:
                    pass
            found = self._online()
        if not found:
            raise DeviceError("Nie widzę telefonu ani emulatora. Włącz ADB / debugowanie USB (patrz README).")
        if len(found) > 1:
            raise DeviceError(f"Widzę kilka urządzeń: {', '.join(found)}. Wpisz jedno w config.yaml jako serial.")
        return found[0]

    def shell(self, *args, timeout=20):
        return self._raw("-s", self.serial, "shell", *args, timeout=timeout).decode(errors="replace")

    def screenshot(self):
        data = self._raw("-s", self.serial, "exec-out", "screencap", "-p")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
        if img is None:
            raise DeviceError("Nie udało się pobrać obrazu z ekranu.")
        self.height, self.width = img.shape[:2]
        return img

    def start_stream(self):
        """Włącza podgląd na żywo. Wymaga wcześniejszego zrzutu, bo z niego zna rozmiar ekranu."""
        from .stream import Stream

        self.stream = Stream(self.adb, self.serial, (self.width, self.height))

    def stop_stream(self):
        if self.stream:
            self.stream.stop()

    def recent(self, now):
        """Trzy ostatnie klatki (a, b, c, dt) z podglądu na żywo albo None."""
        if self.stream is None:
            return None
        from .stream import pick

        return pick(self.stream.frames(), now)

    def _touch(self, *args):
        """Wysyła dotyk prosto do serwera ADB; uruchamianie programu adb za każdym razem opóźnia ruch."""
        args = ("input", *(str(a) for a in args))
        try:
            conn = socket.create_connection(self.server, timeout=2)
        except OSError:
            _check_touch(self.shell(*args))
            return
        with conn, conn.makefile("rb") as answer:
            try:
                conn.settimeout(20)
                for cmd in (f"host:transport:{self.serial}", f"shell:{' '.join(args)}"):
                    conn.sendall(f"{len(cmd):04x}{cmd}".encode())
                    if answer.read(4) != b"OKAY":
                        raise DeviceError("Urządzenie nie przyjęło dotyku.")
                out = answer.read()  # koniec danych = ruch się skończył
            except OSError as e:
                raise DeviceError(f"Urządzenie nie odpowiada na dotyk: {e}") from e
        _check_touch(out.decode(errors="replace"))

    def tap(self, x, y):
        self._touch("tap", int(x), int(y))

    def swipe(self, x1, y1, x2, y2, ms):
        self._touch("swipe", *(int(v) for v in (x1, y1, x2, y2, ms)))

    def back(self):
        self.shell("input", "keyevent", "4")

    def foreground(self):
        """Pakiet aplikacji na wierzchu albo None, gdy nie da się go ustalić."""
        out = self.shell("dumpsys", "window")
        m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([\w.]+)/", out)
        return m.group(1) if m else None

    def launch(self, package):
        out = self.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")
        if "No activities found" in out:
            raise DeviceError(f"Na urządzeniu nie ma gry {package}. Zainstaluj ją albo popraw package w config.yaml.")
