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


def test_waits_until_card_names_appear():
    texts = [T("Rare", 0.18, 0.363), T("Epic", 0.5, 0.363), T("Rare", 0.82, 0.363), T("Multishot", 0.5, 0.395)]
    assert decide(texts, PRIO).kind == "wait"
    assert decide(texts, PRIO, patient=False).kind == "tap"


def test_spins_roulette():
    a = decide([T("Lv.1", 0.5, 0.1), T("Roulette", 0.5, 0.2), T("Start", 0.5, 0.78)], PRIO)
    assert (a.kind, a.y) == ("tap", 0.78)


def devil(skill, buttons=True):
    out = [T("Lv.4", 0.5, 0.1), T("You've met a devil!", 0.5, 0.2), T("Lose 588 Max HP", 0.5, 0.65),
           T("Epic", 0.5, 0.35), T(skill, 0.5, 0.39)]
    return out + [T("Reject", 0.33, 0.75), T("Sign", 0.63, 0.75)] * buttons


def test_devil_deal_only_for_wanted_skill():
    assert decide(devil("Multishot"), PRIO).x == 0.63
    assert decide(devil("Revive"), PRIO).x == 0.33


def test_devil_waits_for_buttons():
    assert decide(devil("Multishot", buttons=False), PRIO).kind == "wait"


def test_result_screen_wins_over_battle_hud():
    a = decide([T("Lv.9", 0.5, 0.1), T("Challenge has ended", 0.5, 0.2), T("Waves 50", 0.5, 0.4)], PRIO)
    assert (a.kind, a.y) == ("tap", 0.93)


def test_boss_wave_without_level_is_battle():
    a = decide([T("50", 0.53, 0.14), T("3008", 0.9, 0.1)], PRIO)
    assert (a.kind, a.note) == ("battle", "50")
    assert decide([T("Boss incoming", 0.5, 0.4)], PRIO).kind == "battle"


def test_wave_number_higher_on_short_screens():
    assert decide([T("50", 0.53, 0.084)], PRIO).kind == "battle"
    assert decide([T("26/30", 0.5, 0.07)], PRIO).kind == "unknown"  # energia w menu


def test_roulette_with_revive_prize_is_still_spun():
    a = decide([T("Roulette", 0.5, 0.18), T("Revive", 0.7, 0.4), T("Start", 0.5, 0.78)], PRIO)
    assert (a.kind, a.y) == ("tap", 0.78)


def test_menu_with_devil_in_chapter_name_starts():
    assert decide(MENU + [T("Devil Castle", 0.5, 0.3)], PRIO).kind == "start"


def test_unreadable_devil_buttons_end_in_rejection():
    a = decide(devil("Multishot", buttons=False), PRIO, patient=False)
    assert a.kind == "tap" and a.x < 0.5 and 0.7 < a.y < 0.8
