# Orion

Bot do Archero 2. Patrzy na ekran telefonu lub emulatora i gra za Ciebie: startuje kampanię, walczy, wybiera umiejętności, zamyka ekrany końcowe i zaczyna od nowa, aż skończy się energia, limit gier albo czas.

Działa przez ADB (zrzuty ekranu i dotyk). Nie modyfikuje gry ani jej plików.

> **Ryzyko:** automatyzacja zwykle łamie regulamin gier i może skończyć się blokadą konta. Najbezpieczniej zacząć na koncie pobocznym.

## Czego potrzebujesz

1. Komputera z Windows, macOS lub Linuxem i [Pythona](https://www.python.org/downloads/) 3.10–3.13.
2. Archero 2 na jednym z urządzeń:
   - **emulator** (BlueStacks, LDPlayer, MuMu): włącz w ustawieniach *Android Debug Bridge (ADB)* i ustaw ekran pionowy, np. 1080x1920;
   - **telefon z Androidem**: włącz *Opcje programisty → Debugowanie USB*, podłącz kabel i potwierdź zgodę na ekranie.
3. Języka **angielskiego** w grze. Bot czyta napisy.

iPhone nie jest obsługiwany.

## Uruchomienie

Otwórz grę na zakładce **Campaign**, a potem:

| | Windows | macOS / Linux |
|---|---|---|
| Sprawdź połączenie | `start.bat check` | `./start.sh check` |
| Podgląd bez klikania | `start.bat --dry-run` | `./start.sh --dry-run` |
| Jedna gra na próbę | `start.bat --runs 1` | `./start.sh --runs 1` |
| Graj | `start.bat` | `./start.sh` |

Pierwsze uruchomienie samo instaluje potrzebne biblioteki. Bota zatrzymuje `Ctrl+C`.

## Ustawienia

Wszystko jest w `config.yaml`: limity, kolejność umiejętności, zachowanie w walce.

## Zabezpieczenia

- Gdy widzi cenę albo słowa typu *buy* / *purchase*, naciska Wstecz.
- Odrzuca płatne wskrzeszenie.
- Startuje tylko kampanię, nie zużywa biletów do innych trybów.
- Na nieznanym ekranie zapisuje zrzut do `debug/`, cofa, a po 10 próbach kończy pracę.

## Ograniczenia

- Unika bliskich wrogów, ale nie rozpoznaje pocisków.
- Wroga widzi dopiero po pierwszym trafieniu, bo wtedy gra pokazuje jego pasek HP.

## Testy

```
pip install pytest
python -m pytest
```
