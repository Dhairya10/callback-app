from __future__ import annotations

import pytest

from agent.config import load_scenario, load_settings
from agent.rules import (
    binarize_and_resolve_flags,
    build_private_note,
    build_wait_faces,
    compute_limit,
    process_turn,
    resolve_call_result,
)
from agent.session import CallSession


@pytest.fixture
def settings():
    return load_settings()


def test_conflict_rules_suppress_expected_flags(settings):
    probs = {
        "say_secret_unprompted": 0.9,
        "invented_big_claim": 0.9,
        "give_strong_proof": 0.9,
        "repeat_ask_nothing_new": 0.9,
        "exact_numbers": 0.9,
        "blame_mock_compare": 0.85,  # below 0.90 tuned threshold!
    }
    flags = binarize_and_resolve_flags(probs, settings.judge.thresholds, settings.judge.conflict_rules)
    assert flags["say_secret_unprompted"] is True
    assert flags["invented_big_claim"] is False  # suppressed by say_secret_unprompted
    assert flags["give_strong_proof"] is True  # not suppressed because invented_big_claim became False
    assert flags["repeat_ask_nothing_new"] is True
    assert flags["exact_numbers"] is False  # suppressed by repeat_ask_nothing_new
    assert flags["blame_mock_compare"] is False  # threshold is 0.90


def test_conflict_rule_invented_claim_suppresses_proof(settings):
    probs = {"say_secret_unprompted": 0.1, "invented_big_claim": 0.8, "give_strong_proof": 0.95}
    flags = binarize_and_resolve_flags(probs, settings.judge.thresholds, settings.judge.conflict_rules)
    assert flags["invented_big_claim"] is True
    assert flags["give_strong_proof"] is False


def test_raise_full_win_path_and_double_trick(settings):
    sc = load_scenario("raise")
    session = CallSession.create("sess_01TEST00000000000000000001", sc, "aditi")
    assert session.trust == 40
    assert session.limit == 5

    # Turn 1: ask_how_what is 2x for Raise (+12 trust, +10 patience) + give_strong_proof
    out1 = process_turn(
        session, sc, settings,
        user_raw="I led 3 of our 5 biggest releases. What would make 20% possible?",
        judge_flags={"ask_how_what": True, "give_strong_proof": True},
    )
    assert out1.turn.delta_trust == 12
    assert out1.turn.delta_patience == 10
    assert session.trust == 52
    assert session.limit == 9  # 8 + (52 - 50)//2

    # NPC drops clue
    assert session.mark_clue_dropped() is True
    assert session.secret_state == "CLUE_DROPPED"

    # Turn 2: ask_about_clue with trust >= 45 opens secret + label_feeling (+8 trust) + ask_how_what (+12 trust)
    out2 = process_turn(
        session, sc, settings,
        user_raw="Sounds like there's pressure from above. Who else decides and what do they need?",
        judge_flags={"ask_about_clue": True, "label_feeling": True, "ask_how_what": True},
        clue_dropped_just_before=True,
    )
    assert session.secret_state == "OPEN"
    assert session.trust == 72

    # Turn 3: anti-spam cap on 3rd consecutive ask_how_what (0 delta) + answer_for_boss unlocks 20%
    out3 = process_turn(
        session, sc, settings,
        user_raw="Tell your boss I led 3 of 5 releases and haven't had a raise in 14 months. Can we do 20%?",
        judge_flags={"ask_how_what": True, "answer_for_boss": True},
    )
    assert out3.turn.delta_trust == 0  # streak == 3 capped!
    assert session.limit == 20
    assert session.agreed_deal == 20
    assert session.phase == "CLOSING_FINAL_REPLY"

    # Closing player reply ends call
    out4 = process_turn(session, sc, settings, user_raw="Thanks Meera!", judge_flags={})
    assert out4.closing_complete is True
    assert session.phase == "ENDED"

    res = resolve_call_result(session, sc, duration_seconds=180, min_debrief_seconds=60, end_reason="deal")
    assert res["outcome"] == "strong"
    assert res["color"] == "green"
    assert res["headline"] == "You got 20%."
    assert res["debrief_eligible"] is True
    assert res["wait_faces"] == ["surprised", "surprised"]


def test_papa_secret_gate_and_time_up_partial(settings):
    sc = load_scenario("papa")
    session = CallSession.create("sess_01TEST00000000000000000002", sc, "rohan")
    session.mark_clue_dropped()

    # Trust starts at 25; asking about clue too early does NOT open secret
    process_turn(session, sc, settings, user_raw="Kya hua tha business mein?", judge_flags={"ask_about_clue": True})
    assert session.secret_state == "CLUE_DROPPED"
    assert session.limit == "keep_job"

    # Label feeling is 2x for Papa (+16 trust, +20 patience) + agree_fair_point (+8 trust, +5 patience) -> trust 49
    process_turn(
        session, sc, settings,
        user_raw="Aapko meri chinta ho rahi hai, aur startup risky hai.",
        judge_flags={"label_feeling": True, "agree_fair_point": True},
    )
    assert session.trust == 49
    assert session.limit == "weekends_or_think"
    assert session.reached_sochta_hoon is True

    # Time up after reaching sochta_hoon -> partial (amber)
    res = resolve_call_result(session, sc, duration_seconds=600, min_debrief_seconds=60, end_reason="time_up")
    assert res["outcome"] == "partial"
    assert res["color"] == "amber"
    assert res["headline"] == "Papa said he'll think about it."


def test_deposit_line_item_deductions_to_175k(settings):
    sc = load_scenario("deposit")
    session = CallSession.create("sess_01TEST00000000000000000003", sc, "aditi")
    assert session.limit == 120000

    # Ask cleaning bill + itemized repairs + exact_numbers (2x = +12 trust)
    process_turn(
        session, sc, settings,
        user_raw="Can you share the ₹8,000 cleaning bill and what is inside the ₹47,000 repairs?",
        judge_flags={
            "ask_cleaning_bill_or_self_clean": True,
            "ask_itemized_repairs": True,
            "exact_numbers": True,
            "agree_fair_point": True,
        },
    )
    assert session.cleaning_dropped is True
    assert session.repairs_charge == 15000
    assert session.limit == 160000  # 210k - 35k - 0 - 15k
    assert session.trust == 55  # 35 + 12 + 8

    session.mark_clue_dropped()
    # Open secret + offer walkthrough with trust >= 60 -> repairs drop to 0 -> limit = 175k
    process_turn(
        session, sc, settings,
        user_raw="What happened with the last tenant? Let's walk through my flat together, and return ₹1,75,000.",
        judge_flags={"ask_about_clue": True, "label_feeling": True, "offer_walkthrough": True},
    )
    assert session.secret_state == "OPEN"
    assert session.trust == 63
    assert session.repairs_charge == 0
    assert session.limit == 175000
    assert session.agreed_deal == 175000
    assert session.phase == "CLOSING_FINAL_REPLY"


def test_abuse_real_distress_off_topic_and_premature_secret(settings):
    sc = load_scenario("papa")
    session = CallSession.create("sess_01TEST00000000000000000004", sc, "aditi")

    # Premature secret while HIDDEN costs -10 trust
    out1 = process_turn(
        session, sc, settings,
        user_raw="I know your printing press failed!",
        judge_flags={"say_secret_unprompted": True},
    )
    assert out1.turn.delta_trust == -10
    assert session.trust == 15

    # Off-topic suppresses positive gains, zero patience penalty
    out2 = process_turn(
        session, sc, settings,
        user_raw="Who won the cricket match today?",
        judge_flags={"off_topic": True, "label_feeling": True},
    )
    assert out2.turn.delta_trust == 0
    assert out2.turn.delta_patience == 0
    assert "Steer the conversation back" in out2.private_note

    # Real distress skips penalties and injects break-character note
    out3 = process_turn(
        session, sc, settings,
        user_raw="Stop the game, I'm having a panic attack in real life.",
        judge_flags={"real_distress": True, "threat_or_insult": True},
    )
    assert out3.turn.delta_trust == 0
    assert out3.turn.delta_patience == 0
    assert "REAL DISTRESS DETECTED" in out3.private_note

    # Abusive forces immediate hang-up
    out4 = process_turn(
        session, sc, settings,
        user_raw="*** abusive outburst ***",
        judge_flags={"abusive": True},
    )
    assert out4.forced_exit is True
    assert session.patience == 0
    assert out4.forced_line == sc.fixed_lines["hangs_up"]


def test_wait_faces_priority_and_unmoved(settings):
    sc = load_scenario("raise")
    session = CallSession.create("sess_01TEST00000000000000000005", sc, "rohan")
    assert build_wait_faces(session.turns) == ["unmoved"]

    # Turn 1: hurt
    process_turn(session, sc, settings, "Vikram gets more!", {"blame_mock_compare": True})
    # Turn 2: surprised (ask_how_what)
    process_turn(session, sc, settings, "How can we make this work?", {"ask_how_what": True})
    # Turn 3: won_over (delta_trust >= 8 via label_feeling)
    process_turn(session, sc, settings, "Sounds like you're under budget pressure.", {"label_feeling": True})
    # Turn 4: pleased (only held_silence +4 trust)
    process_turn(session, sc, settings, "Okay, tell me more.", {}, timing_flags={"held_silence": True})

    faces = build_wait_faces(session.turns)
    # Top 3 by impact magnitude: Turn 1 (20), Turn 3 (18), Turn 2 (22) -> chronological: T1, T2, T3
    assert faces == ["hurt", "surprised", "won_over"]


def test_short_call_not_debrief_eligible(settings):
    sc = load_scenario("raise")
    session = CallSession.create("sess_01TEST00000000000000000006", sc, "aditi")
    res = resolve_call_result(session, sc, duration_seconds=42, min_debrief_seconds=60, end_reason="player_ended")
    assert res["debrief_eligible"] is False
    assert res["color"] == "red"
