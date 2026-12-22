# Orion

Bot do Archero 2. Patrzy na ekran telefonu lub emulatora i gra za Ciebie: startuje kampanię, walczy, wybiera umiejętności, zamyka ekrany końcowe i zaczyna od nowa, aż skończy się energia, limit gier albo czas.

Działa przez ADB (zrzuty ekranu i dotyk). Nie modyfikuje gry ani jej plików.

> **Ryzyko:** automatyzacja zwykle łamie regulamin gier i może skończyć się blokadą konta. Najbezpieczniej zacząć na koncie pobocznym.

## Czego potrzebujesz

1. Komputera z Windows, macOS lub Linuxem i [Pythona](https://www.python.org/downloads/) **3.13** (działa też 3.10–3.14, ale nie 3.15, bo brakuje do niego bibliotek).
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
| Jedna gra z nagraniem dla autora | `start.bat --runs 1 --record` | `./start.sh --runs 1 --record` |
| Graj | `start.bat` | `./start.sh` |

Pierwsze uruchomienie samo instaluje potrzebne biblioteki. Bota zatrzymuje `Ctrl+C`.

`--record` zapisuje w folderze `debug/` film z tym, co bot widzi: wrogów (żółte ramki), pociski (czerwone strzałki = groźne) i swoje ruchy (zielona strzałka). Widać na nim też nazwę i ID gracza, jeśli pokazuje je gra.

## Jak gra

- **Omija pociski.** Ogląda ekran na żywo, liczy tor lotu jasnych obiektów i gdy któryś leci w bohatera, wybiera kierunek, który omija pociski, wrogów i ściany.
- **Przechodzi dalej sam.** Gdy arena jest pusta, idzie środkiem do drzwi albo do czekającej postaci (Walkiria, anioł, ruletka), najpierw w górę, potem w dół, i obchodzi przeszkody.
- **Zaczyna kolejny rozdział.** Po ukończeniu rozdziału gra sama ustawia następny, a bot klika Start.
- **Diabeł:** podpisuje umowę tylko dla umiejętności z listy w `config.yaml`, bo kosztuje ona maksymalne HP.

## Ustawienia

Wszystko jest w `config.yaml`: limity, kolejność umiejętności, zachowanie w walce.

## Zabezpieczenia

- Gdy widzi cenę albo słowa typu *buy* / *purchase*, naciska Wstecz.
- Odrzuca płatne wskrzeszenie.
- Startuje tylko kampanię, nie zużywa biletów do innych trybów.
- Na nieznanym ekranie zapisuje zrzut do `debug/`, cofa, a po 10 próbach kończy pracę.

## Ograniczenia

- Nie ominie wszystkiego: nie widzi laserów, wybuchów pod nogami ani pocisków wystrzelonych tuż obok, a obraz i ruch mają opóźnienie.
- Na niektórych telefonach (np. Xiaomi) trzeba w Opcjach programisty włączyć także *Debugowanie USB (Ustawienia zabezpieczeń)*. Bez tego telefon odrzuca dotyk.
- Uniki wymagają podglądu na żywo (`fast_capture`). Jeśli nagrywanie ekranu nie działa, bot próbuje szybkich zrzutów, a gdy i one są za wolne, pisze o tym i gra bez omijania pocisków.
- Wroga widzi dopiero po pierwszym trafieniu, bo wtedy gra pokazuje jego pasek HP.
- Rozpoznawanie sprawdzono na nagraniach z kampanii, nie na każdym rozdziale i urządzeniu.

## Testy

```
pip install pytest
python -m pytest
```
