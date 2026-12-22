"""Rozpoznaje ekran gry po napisach i wybiera, co kliknąć. Bez dostępu do urządzenia."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

RARITY = {"common": 0, "fine": 1, "rare": 2, "epic": 3, "legendary": 4, "mythic": 5}

# Zakupy i potwierdzenia wydania waluty: nigdy nie klikamy, tylko cofamy.
PRICE = re.compile(r"(?:[$€£]|\bzł|\bpln|\busd|\beur)\s?\d|\d\s?(?:zł|pln|usd|eur|€|£|\$)", re.I)
MONEY = re.compile(r"\b(purchase|buy|refill|not enough|insufficient)\b", re.I)
DECLINE = ("give up", "no thanks", "no, thanks", "decline", "refuse", "reject", "cancel", "leave")
SAFE_BUTTONS = ("continue", "claim", "collect", "skip", "got it")
RESULT = re.compile(r"\b(victory|defeat|defeated|game over|challenge has|stage clear|battle ended|chapter cleared)\b", re.I)
TAP_HINT = re.compile(r"\b(tap|click|touch)\b.*\b(close|continue|claim|anywhere|exit|screen|skip)\b", re.I)


@dataclass(frozen=True)
class Action:
    kind: str  # tap | back | start | no_energy | battle | wait | unknown
    x: float = 0.0
    y: float = 0.0
    note: str = ""


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def _exact(texts, wanted):
    for w in wanted:
        for t in texts:
            if _norm(t.text) == _norm(w):
                return t
    return None


def rank_skill(name, priority):
    """Pozycja na liście (0 = najlepsza) albo None. Toleruje literówki OCR."""
    n = _norm(name)
    best, score = None, 0.84
    for i, p in enumerate(priority):
        s = SequenceMatcher(None, n, _norm(p)).ratio()
        if s > score:
            best, score = i, s
    return best


def _cards(texts):
    labels = [t for t in texts if _norm(t.text) in RARITY]
    cards = []
    for lab in labels:
        if sum(abs(lab.y - o.y) < 0.02 for o in labels) < 2:
            continue
        below = [t for t in texts if abs(t.x - lab.x) < 0.12 and 0.01 < t.y - lab.y < 0.075]
        name = " ".join(t.text for t in sorted(below, key=lambda t: t.y))
        cards.append((name, RARITY[_norm(lab.text)], lab))
    return cards


def _energy(texts):
    for t in texts:
        m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", t.text)
        if m and t.y < 0.12:
            return int(m.group(1))
    return None


def _cost(texts, start):
    for t in texts:
        m = re.fullmatch(r"\D{0,2}[x×]\s*(\d+)", t.text.lower())
        if m and abs(t.x - start.x) < 0.15 and 0 < t.y - start.y < 0.07:
            return int(m.group(1))
    return 5


def _devil(texts, priority, patient):
    """Umowa z diabłem kosztuje maksymalne HP, więc podpisujemy tylko dla umiejętności z listy."""
    sign, reject = _exact(texts, ["Sign"]), _exact(texts, ["Reject"])
    if not (sign and reject):  # przyciski pojawiają się po animacji; gdy ich nie widać, klikaj tam, gdzie jest Reject
        return Action("wait", note="diabeł") if patient else Action("tap", 0.33, 0.75, "odmawiam diabłu")
    wanted = [t for t in texts if 0.36 < t.y < 0.45 and rank_skill(t.text, priority) is not None]
    if wanted:
        return Action("tap", sign.x, sign.y, f"umowa z diabłem: {wanted[0].text}")
    return Action("tap", reject.x, reject.y, "odmawiam diabłu")


def _wave(texts):
    for t in texts:
        m = re.fullmatch(r"(\d{1,2})(\s*/\s*\d+)?", t.text.strip())
        top = 0.1 if m and m.group(2) else 0.06  # wyżej ułamek to energia w menu
        if m and abs(t.x - 0.5) < 0.08 and top < t.y < 0.17:
            return m.group(1)
    return ""


def decide(texts, priority, patient=True):
    """patient=True: czekaj, aż skończy się animacja i pojawią się wszystkie napisy."""
    joined = " | ".join(t.text for t in texts)

    cards = _cards(texts)
    if cards:
        if patient and not all(name for name, _, _ in cards):
            return Action("wait", note="karty")

        def key(card):
            rank = rank_skill(card[0], priority)
            return (rank is None, rank if rank is not None else -card[1])

        name, _, lab = min(cards, key=key)
        return Action("tap", lab.x, lab.y + 0.15, f"umiejętność: {name or '?'}")

    if PRICE.search(joined) or MONEY.search(joined):
        return Action("back", note="ekran zakupu - cofam")

    start = _exact(texts, ["Start"])
    if start and _exact(texts, ["Campaign"]):
        energy, cost = _energy(texts), _cost(texts, start)
        if energy is not None and energy < cost:
            return Action("no_energy", note=f"energia {energy}, potrzeba {cost}")
        return Action("start", start.x, start.y, "start kampanii")
    if start and re.search(r"\broulette\b", joined, re.I):
        return Action("tap", start.x, start.y, "ruletka")

    if re.search(r"\b(met a|with the) devil\b", joined, re.I):
        return _devil(texts, priority, patient)

    if re.search(r"\b(revive|quit|exit the game)\b", joined, re.I):
        no = _exact(texts, DECLINE)
        return Action("tap", no.x, no.y, "odmawiam") if no else Action("back", note="odmawiam")

    hint = next((t for t in texts if TAP_HINT.search(t.text)), None)
    if hint:
        return Action("tap", hint.x, hint.y, hint.text)

    button = _exact(texts, SAFE_BUTTONS)
    if button:
        return Action("tap", button.x, button.y, button.text)

    if RESULT.search(joined):
        return Action("tap", 0.5, 0.93, "koniec rozgrywki")

    wave = _wave(texts)
    if any(re.match(r"lv\W?\s*(\d+|max)", t.text, re.I) and abs(t.x - 0.5) < 0.1 and t.y < 0.16 for t in texts):
        return Action("battle", note=wave)
    if wave or re.search(r"\bincoming\b", joined, re.I):
        return Action("battle", note=wave)  # przy bossie nie ma napisu Lv

    if _exact(texts, ["Blacksmith"]):
        return Action("tap", 0.5, 0.95, "zakładka kampanii")

    return Action("unknown")
