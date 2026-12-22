import pytest

from orion.screens import decide, rank_skill
from orion.vision import Text as T

PRIO = ["Tracking Eye", "Multishot", "Front Arrow"]
MENU = [T("Start", 0.5, 0.82), T("Campaign", 0.5, 0.989), T("x5", 0.51, 0.85)]


def cards(*rows):
    out = []
    for i, (rarity, name) in enumerate(rows):
        x = 0.18 + 0.32 * i
        out += [T(rarity, x, 0.363), T(name, x, 0.395), T("Some description", x, 0.55)]
    return out


def test_picks_highest_priority_skill():
    a = decide(cards(("Rare", "Front Arrow"), ("Legendary", "Sprite King"), ("Epic", "Tracking Eye")), PRIO)
    assert a.kind == "tap" and a.x == pytest.approx(0.82)


def test_falls_back_to_rarity():
    a = decide(cards(("Rare", "Foo"), ("Legendary", "Bar"), ("Epic", "Baz")), PRIO)
    assert a.x == pytest.approx(0.5)


def test_revive_skill_card_is_not_a_revive_offer():
    assert "Revive" in decide(cards(("Epic", "Revive"), ("Rare", "Foo")), ["Revive"]).note


def test_rank_tolerates_ocr_typos():
    assert rank_skill("Tracklng Eye", PRIO) == 0
    assert rank_skill("Blitz Strike", PRIO) is None


def test_start_with_energy():
    assert decide(MENU + [T("30/30", 0.5, 0.057)], PRIO).kind == "start"


def test_no_energy():
    assert decide(MENU + [T("3/60", 0.5, 0.057)], PRIO).kind == "no_energy"


def test_does_not_start_other_modes():
    assert decide([T("Sky Tower", 0.16, 0.06), T("Start", 0.5, 0.87)], PRIO).kind == "unknown"


@pytest.mark.parametrize("text", ["$4.99", "19,99 zł", "PLN 24.99", "Not enough gems", "Buy"])
def test_never_buys(text):
    assert decide([T(text, 0.5, 0.6), T("Claim", 0.5, 0.8), T("Continue", 0.5, 0.9)], PRIO).kind == "back"


def test_declines_paid_revive():
    a = decide([T("Revive", 0.5, 0.5), T("50", 0.5, 0.6), T("Give up", 0.3, 0.8)], PRIO)
    assert (a.kind, a.x) == ("tap", 0.3)


def test_pause_continues():
    a = decide([T("Lv.7", 0.5, 0.1), T("Pause", 0.5, 0.23), T("Exit", 0.33, 0.76), T("Continue", 0.73, 0.77)], PRIO)
    assert (a.kind, a.x) == ("tap", 0.73)


@pytest.mark.parametrize("lv", ["Lv.8", "Lv.Max"])
def test_battle(lv):
    assert decide([T(lv, 0.5, 0.1), T("3535", 0.9, 0.11)], PRIO).kind == "battle"
