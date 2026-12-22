import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import yaml

from .bot import Bot
from .device import Device, DeviceError
from .screens import decide
from .vision import Reader, find_bars, normalize

ROOT = Path(__file__).resolve().parent.parent


def report(img, reader, cfg):
    frame = normalize(img)
    hero, enemies = find_bars(frame)
    texts = reader.read(frame)
    action = decide(texts, cfg["skills"])
    print(f"Ekran:    {action.kind} {action.note}")
    print(f"Bohater:  {'widoczny' if hero else 'nie widać'}, wrogów z paskiem HP: {len(enemies)}")
    print(f"Napisy:   {', '.join(t.text for t in texts) or 'brak'}")


def load_config(path):
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    needed = {"limits": ("max_runs", "max_minutes", "wait_for_energy"),
              "battle": ("joystick", "joystick_radius", "danger_radius", "dodge_ms", "stand_seconds", "strafe_ms",
                         "explore_after")}
    if not isinstance(cfg, dict) or not cfg.get("package") or not isinstance(cfg.get("skills"), list):
        raise ValueError("brakuje package albo listy skills")
    for section, keys in needed.items():
        missing = [k for k in keys if k not in (cfg.get(section) if isinstance(cfg.get(section), dict) else {})]
        if missing:
            raise ValueError(f"w sekcji {section} brakuje: {', '.join(missing)}")
    return cfg


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # stare okna Windows nie znają wszystkich znaków
    p = argparse.ArgumentParser(prog="orion", description="Automatyczna gra w Archero 2")
    p.add_argument("command", nargs="?", default="run", choices=["run", "check", "image"],
                   help="run = graj, check = sprawdź połączenie i bieżący ekran, image = sprawdź plik ze zrzutem")
    p.add_argument("file", nargs="?", help="plik dla polecenia image")
    p.add_argument("--dry-run", action="store_true", help="tylko pokazuj decyzje, niczego nie klikaj")
    p.add_argument("--record", action="store_true", help="nagrywaj do folderu debug to, co widzi bot")
    p.add_argument("--runs", type=int, help="ile gier zagrać (0 = bez limitu)")
    p.add_argument("--config", default=ROOT / "config.yaml")
    a = p.parse_args()

    try:
        cfg = load_config(a.config)
    except (OSError, ValueError, yaml.YAMLError) as e:
        print(f"Błąd w pliku config.yaml: {e}")
        return 1
    if a.runs is not None:
        cfg["limits"]["max_runs"] = a.runs

    if a.command == "image":
        img = None
        if a.file and Path(a.file).is_file():  # cv2.imread na Windows nie czyta ścieżek z polskimi znakami
            img = cv2.imdecode(np.frombuffer(Path(a.file).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            p.error("podaj poprawny plik graficzny")
        report(img, Reader(), cfg)
        return 0

    try:
        dev = Device(cfg.get("serial"))
        img = dev.screenshot()
    except DeviceError as e:
        print(f"Błąd: {e}")
        return 1
    print(f"Połączono: {dev.serial}, ekran {dev.width}x{dev.height}")
    if dev.width > dev.height:
        print("Ekran jest poziomo. Otwórz grę i ustaw widok pionowy (w emulatorze np. 1080x1920).")
        return 1
    if a.command == "check":
        report(img, Reader(), cfg)
        try:
            print(f"Aplikacja: {dev.foreground()}")
        except DeviceError as e:
            print(f"Błąd: {e}")
            return 1
        return 0

    bot = Bot(dev, Reader(), cfg, dry_run=a.dry_run, debug_dir=ROOT / "debug")
    bot.record = a.record
    print("Gram. Zatrzymanie: Ctrl+C.")
    try:
        if cfg.get("fast_capture", True):
            dev.start_stream()
        bot.run()
    except KeyboardInterrupt:
        print(f"\nZatrzymano. Rozegrane gry: {bot.runs}.")
    finally:
        dev.stop_stream()
        bot.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
