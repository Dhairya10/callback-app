from __future__ import annotations

import pytest

from agent.config import load_scenario
from agent.guard import (
    check_npc_sentence,
    clean_roman_text,
    extract_amounts,
    fallback_romanize,
    guard_and_maybe_rewrite,
    has_devanagari,
    sentence_contains_clue,
)


def test_extract_amounts_ignores_clock_times_and_parses_hindi_words():
    text = "4:00 बजे call करना, मुझे बीस प्रतिशत raise चाहिए और ₹47,000 repairs का breakup दो"
    amounts = extract_amounts(text, scenario_unit="rupees")
    kinds_vals = {(a["kind"], a["value"]) for a in amounts}
    assert ("percent", 20) in kinds_vals
    assert ("rupees", 47000) in kinds_vals
    # Clock time 4:00 must never appear as an amount
    assert all(a["value"] != 4 and a["value"] != 400 for a in amounts)


def test_extract_amounts_lakhs_and_thousands():
    text = "I paid 2.1 lakh deposit and 35k painting is fine, return ₹1,75,000 please"
    amounts = extract_amounts(text, scenario_unit="rupees")
    vals = {a["value"] for a in amounts if a["kind"] == "rupees"}
    assert 210000 in vals
    assert 35000 in vals
    assert 175000 in vals


def test_raise_guard_blocks_above_limit_and_allows_refusal():
    sc = load_scenario("raise")
    # Hallucinated 18% offer when limit is 10% -> blocked
    v1 = check_npc_sentence("Okay, let's do 18% then.", sc, current_offer=8, limit=10)
    assert v1.allowed is False

    # Repeating user's 20% in a refusal question -> allowed
    user_amts = extract_amounts("I want 20%", scenario_unit="percent")
    v2 = check_npc_sentence(
        "20%? That's completely out of the question right now.",
        sc,
        current_offer=8,
        limit=10,
        user_extracted_amounts=user_amts,
    )
    assert v2.allowed is True

    # Agreeing to user's 20% when limit is 10% -> blocked!
    v3 = check_npc_sentence(
        "Okay fine, 20% deal, I will send the email today.",
        sc,
        current_offer=8,
        limit=10,
        user_extracted_amounts=user_amts,
    )
    assert v3.allowed is False


def test_deposit_guard_blocks_above_limit_offer():
    sc = load_scenario("deposit")
    v1 = check_npc_sentence("Fine, I will transfer ₹1,65,000 today.", sc, current_offer=120000, limit=120000)
    assert v1.allowed is False

    # Mentioning static deductions (₹35,000, ₹47,000, ₹2,10,000) is allowed
    v2 = check_npc_sentence(
        "See, out of ₹2,10,000 deposit, ₹35,000 painting and ₹47,000 repairs are there, so ₹1,20,000 only.",
        sc,
        current_offer=120000,
        limit=120000,
    )
    assert v2.allowed is True


def test_papa_guard_blocks_premature_one_year_and_secret_leak():
    sc = load_scenario("papa")
    v1 = check_npc_sentence("ठीक है, एक साल कर लो startup.", sc, current_offer="keep_job", limit="keep_job")
    assert v1.allowed is False

    v2 = check_npc_sentence("एक साल? बिल्कुल नहीं!", sc, current_offer="keep_job", limit="keep_job")
    assert v2.allowed is True

    # Secret keyword blocked while secret_open=False
    v3 = check_npc_sentence(
        "मेरा printing press बंद हो गया था.",
        sc,
        current_offer="keep_job",
        limit="keep_job",
        secret_open=False,
    )
    assert v3.allowed is False
    assert v3.reason == "secret_leak"


@pytest.mark.asyncio
async def test_guard_rewrite_and_fallback():
    sc = load_scenario("raise")

    async def bad_rewriter(_prompt: str) -> str:
        return "Okay fine, 18% done."

    safe, rewritten = await guard_and_maybe_rewrite(
        "Okay, 18% works.",
        scenario=sc,
        current_offer=5,
        limit=10,
        rewrite_fn=bad_rewriter,
    )
    assert rewritten is True
    assert "10%" in safe
    assert "18%" not in safe


def test_clue_detection():
    assert sentence_contains_clue("देखो, it's not only up to me.", load_scenario("raise")) is True
    assert sentence_contains_clue("बिज़नेस में क्या होता है, मुझे पता है.", load_scenario("papa")) is True
    assert sentence_contains_clue("Last tenant, I trusted. See what happened.", load_scenario("deposit")) is True


def test_devanagari_scrubber_and_cleanup():
    raw = "आपको मेरी चिंता हो रही है ना?"
    assert has_devanagari(raw) is True
    roman = fallback_romanize(raw)
    assert has_devanagari(roman) is False
    assert len(roman) > 5

    cleaned = clean_roman_text("Mira told paapa it costs Rs. 47,000")
    assert cleaned == "Meera told Papa it costs ₹47,000"
