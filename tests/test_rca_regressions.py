from __future__ import annotations

import asyncio

import pytest

from agent.config import build_character_system_prompt, load_scenario, load_settings
from agent.debrief import filter_candidate_turns, generate_debrief
from agent.guard import check_npc_sentence
from agent.rules import build_wait_faces, resolve_call_result, validate_tool_offer_or_deal
from agent.session import CallSession, TurnRecord
from agent.timers import CallTimers


def test_papa_guard_does_not_block_hindi_mat_refusal():
    """RCA #5 regression: 'सोमवार को resign मत करो' must NOT be flagged as agreeing to quit."""
    sc = load_scenario("papa")
    for line in (
        "सोमवार को resign मत करो, बेटा।",
        "शर्मा जी का बेटा settle हो गया, और तुम सोमवार को resign करने चले हो!",
        "मेरे हिसाब से सोमवार को resign मत करो।",
    ):
        verdict = check_npc_sentence(line, sc, current_offer="keep_job", limit="keep_job")
        assert verdict.allowed is True, f"Falsely blocked: {line}"

    # Actual premature agreement must still be blocked
    bad = check_npc_sentence("ठीक है, एक साल कर लो startup.", sc, current_offer="keep_job", limit="keep_job")
    assert bad.allowed is False


def test_staged_prompt_withholds_clue_and_secret_in_warmup():
    """RCA #2 regression: Turns 1-2 system prompt must NOT contain clue_line or secret_story."""
    for sid in ("raise", "papa", "deposit"):
        sc = load_scenario(sid)
        p_early = build_character_system_prompt(sc, "rohan", clue_ready=False, secret_open=False)
        assert sc.clue_line not in p_early
        assert sc.secret_story not in p_early

        p_clue = build_character_system_prompt(sc, "rohan", clue_ready=True, secret_open=False)
        assert sc.clue_line in p_clue
        assert sc.secret_story not in p_clue

        p_open = build_character_system_prompt(sc, "rohan", clue_ready=True, secret_open=True)
        assert sc.secret_story in p_open


def test_llm_tools_guardrails_bounds_and_min_substantive_turns():
    """Variant B guardrails: enforce hard deal bounds and minimum substantive turns for top win."""
    settings = load_settings()

    # Raise
    sc_r = load_scenario("raise")
    s_r = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5GA1", sc_r, "rohan", engine_mode="llm_tools")
    s_r.substantive_turns = 1
    ok, _, msg = validate_tool_offer_or_deal(s_r, sc_r, settings, "20%")
    assert ok is False and "Too early" in msg
    ok_mid, val_mid, _ = validate_tool_offer_or_deal(s_r, sc_r, settings, "12%")
    assert ok_mid is True and val_mid == 12
    ok_oob, _, _ = validate_tool_offer_or_deal(s_r, sc_r, settings, "30%")
    assert ok_oob is False
    s_r.substantive_turns = 3
    ok_win, val_win, _ = validate_tool_offer_or_deal(s_r, sc_r, settings, "20%")
    assert ok_win is True and val_win == 20

    # Deposit
    sc_d = load_scenario("deposit")
    s_d = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5GA2", sc_d, "aditi", engine_mode="llm_tools")
    s_d.substantive_turns = 2
    assert validate_tool_offer_or_deal(s_d, sc_d, settings, "₹1,75,000")[0] is False
    assert validate_tool_offer_or_deal(s_d, sc_d, settings, "₹2,00,000")[0] is False
    s_d.substantive_turns = 3
    ok_d, val_d, _ = validate_tool_offer_or_deal(s_d, sc_d, settings, "₹1,75,000")
    assert ok_d is True and val_d == 175000

    # Papa
    sc_p = load_scenario("papa")
    s_p = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5GA3", sc_p, "rohan", engine_mode="llm_tools")
    s_p.substantive_turns = 1
    assert validate_tool_offer_or_deal(s_p, sc_p, settings, "one_year")[0] is False
    assert validate_tool_offer_or_deal(s_p, sc_p, settings, "weekends_or_think")[0] is True
    s_p.substantive_turns = 3
    assert validate_tool_offer_or_deal(s_p, sc_p, settings, "one_year")[0] is True


@pytest.mark.asyncio
async def test_llm_tools_wait_faces_and_debrief_work_without_judge_deltas():
    settings = load_settings()
    sc = load_scenario("deposit")
    session = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5GA4", sc, "rohan", engine_mode="llm_tools")
    session.agreed_deal = 160000
    session.turns = [
        TurnRecord(
            turn_index=1,
            user_raw="Hello Mr. Murthy, packing is going well.",
            thought_raw={"heard": "Packing well.", "means": "Small talk.", "decided": "Say hi.", "mood": "unmoved", "impact": "neutral"},
        ),
        TurnRecord(
            turn_index=2,
            user_raw="Can you share a line-by-line breakdown of the 47,000 repairs?",
            thought_raw={"heard": "Asked for itemized repairs.", "means": "He noticed the guess.", "decided": "Drop estimate.", "mood": "surprised", "impact": "worked"},
        ),
        TurnRecord(
            turn_index=3,
            user_raw="I can get the flat cleaned myself and drop the 8,000 fee.",
            thought_raw={"heard": "Will self-clean.", "means": "Fair offer.", "decided": "Offer 1,60,000.", "mood": "won_over", "impact": "worked"},
        ),
    ]

    faces = build_wait_faces(session.turns)
    assert faces == ["surprised", "won_over"]

    cands = filter_candidate_turns(session)
    assert [t.turn_index for t in cands] == [2, 3]

    res = resolve_call_result(session, sc, duration_seconds=120, min_debrief_seconds=60, end_reason="deal")
    assert res["outcome"] == "partial"
    assert res["headline"] == "You got ₹1,60,000 back."

    debrief, fb = await generate_debrief(session, sc, settings, llm_caller=lambda: asyncio.sleep(0, result={}))
    assert fb is True and debrief is not None
    assert [m["turn_index"] for m in debrief["moments"]] == [2, 3]
    assert all(m["mark"] == "green" for m in debrief["moments"])


@pytest.mark.asyncio
async def test_silence_timers_escalate_and_hard_stop_without_looping():
    """RCA #4 regression: silence check-ins escalate Strike 1 -> Strike 2 -> hangup and never loop."""
    settings = load_settings()
    settings.silence.check_in = 0.01
    sc = load_scenario("raise")
    session = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5GA5", sc, "rohan")
    session.turns.append(TurnRecord(turn_index=1, user_raw="Hi Meera"))

    events: list[str] = []

    async def noop_say(_txt: str, _intr: bool) -> None:
        return

    async def noop_bool(_b: bool) -> None:
        return

    async def noop_void() -> None:
        return

    async def on_nudge(strike: int) -> None:
        events.append(f"nudge_{strike}")

    async def on_hangup() -> None:
        events.append("hangup")

    timers = CallTimers(
        session=session,
        scenario=sc,
        settings=settings,
        say_fn=noop_say,
        send_no_sound_fn=noop_bool,
        on_time_up=noop_void,
        on_disconnect_timeout=noop_void,
        on_silence_nudge=on_nudge,
        on_silence_hangup=on_hangup,
    )
    timers._heard_any_user_speech = True

    # Patch sleep so all 3 escalation strikes run instantaneously
    orig_sleep = asyncio.sleep

    async def fast_sleep(_s: float) -> None:
        await orig_sleep(0)

    asyncio.sleep = fast_sleep  # type: ignore[assignment]
    try:
        timers._consecutive_silences = 0
        await timers._run_silence_window()
        assert events == ["nudge_1"]
        assert timers._consecutive_silences == 1

        await timers._run_silence_window()
        assert events == ["nudge_1", "nudge_2"]
        await timers._run_silence_window()
        assert events == ["nudge_1", "nudge_2", "hangup"]
        # After hard stop, calling on_agent_listening() is a no-op!
        timers.on_agent_listening()
        assert timers._silence_task is None
    finally:
        asyncio.sleep = orig_sleep  # type: ignore[assignment]
