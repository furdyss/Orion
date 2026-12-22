import argparse
import sys
from pathlib import Path

import cv2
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


def main():
    p = argparse.ArgumentParser(prog="orion", description="Automatyczna gra w Archero 2")
    p.add_argument("command", nargs="?", default="run", choices=["run", "check", "image"],
                   help="run = graj, check = sprawdź połączenie i bieżący ekran, image = sprawdź plik ze zrzutem")
    p.add_argument("file", nargs="?", help="plik dla polecenia image")
    p.add_argument("--dry-run", action="store_true", help="tylko pokazuj decyzje, niczego nie klikaj")
    p.add_argument("--record", action="store_true", help="nagrywaj do folderu debug to, co widzi bot")
    p.add_argument("--runs", type=int, help="ile gier zagrać (0 = bez limitu)")
    p.add_argument("--config", default=ROOT / "config.yaml")
    a = p.parse_args()

    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    if a.runs is not None:
        cfg["limits"]["max_runs"] = a.runs

    if a.command == "image":
        img = cv2.imread(a.file) if a.file else None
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
        print(f"Aplikacja: {dev.foreground()}")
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
