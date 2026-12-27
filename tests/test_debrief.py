from __future__ import annotations

import asyncio
import json
import urllib.request
from pathlib import Path

import pytest

from agent.config import load_scenario, load_settings
from agent.debrief import filter_candidate_turns, generate_debrief
from agent.guard import has_devanagari
from agent.session import CallSession, TurnRecord
from agent.store import SessionStore, route_public_get


@pytest.fixture
def settings():
    return load_settings()


def _make_papa_session() -> CallSession:
    sc = load_scenario("papa")
    session = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5FAV", sc, "aditi")
    session.outcome = "partial"
    session.secret_state = "CLUE_DROPPED"
    session.turns = [
        # Short garbled 1-word STT misfire -> must be excluded
        TurnRecord(
            turn_index=1,
            user_raw="हाँ",
            delta_trust=4,
            delta_patience=0,
            thought_raw={"heard": "Haan.", "means": "Nothing.", "decided": "Wait."},
        ),
        # Positive turn (Devanagari user_raw, missing user_roman -> must be transliterated)
        TurnRecord(
            turn_index=2,
            user_raw="आपको मेरी चिंता हो रही है ना?",
            delta_trust=16,
            delta_patience=20,
            judge_flags=["label_feeling"],
            thought_raw={
                "heard": "Chinta? Haan, ho rahi hai.",
                "means": "Kam se kam itna toh samjha.",
                "decided": "Chalo, sun leta hoon.",
            },
        ),
        # Neutral net_delta == 0 non-missed-clue turn -> must be excluded (never red!)
        TurnRecord(
            turn_index=3,
            user_raw="Okay Papa let us talk tomorrow morning.",
            delta_trust=0,
            delta_patience=0,
            thought_raw={"heard": "Tomorrow.", "means": "Neutral.", "decided": "Okay."},
        ),
        # Missed clue turn with net_delta == 0 -> must be kept as AMBER!
        TurnRecord(
            turn_index=4,
            user_raw="I have twelve months of runway in my bank account.",
            delta_trust=0,
            delta_patience=0,
            clue_dropped_just_before=True,
            thought_raw={
                "heard": "She skipped past my hint.",
                "means": "She didn't ask what happened to me.",
                "decided": "Keep my guard up.",
            },
        ),
        # Negative turn -> RED
        TurnRecord(
            turn_index=5,
            user_raw="Aap nahi samjhoge, Sharma ji ka beta is boring.",
            delta_trust=-8,
            delta_patience=-12,
            judge_flags=["blame_mock_compare"],
            thought_raw={
                "heard": "Aap nahi samjhoge?",
                "means": "She thinks I know nothing.",
                "decided": "I'm done listening to this.",
            },
        ),
    ]
    return session


def test_candidate_filter_excludes_short_and_neutral(settings):
    session = _make_papa_session()
    cands = filter_candidate_turns(session)
    assert [t.turn_index for t in cands] == [2, 4, 5]


@pytest.mark.asyncio
async def test_debrief_invariants_and_zero_devanagari(settings):
    sc = load_scenario("papa")
    session = _make_papa_session()

    # Model tries to pick ONLY the red turn, leaks a secret keyword, returns display trick name, and Devanagari
    async def bad_llm():
        return {
            "moments": [
                {
                    "turn_index": 5,
                    "thoughts": [
                        "मेरा printing press याद आ गया.",
                        "She dismissed me.",
                        "No chance.",
                    ],
                }
            ],
            "next_time_trick": "Ask how or what",
        }

    debrief, fallback_used = await generate_debrief(session, sc, settings, llm_caller=bad_llm)
    assert fallback_used is False
    assert debrief is not None
    # Must have enforced positive turn (2), missed clue turn (4), and red turn (5) in ascending order
    assert [m["turn_index"] for m in debrief["moments"]] == [2, 4, 5]
    assert [m["mark"] for m in debrief["moments"]] == ["green", "amber", "red"]
    assert debrief["next_time_trick"] == "ask_how_what"

    # Zero Devanagari & zero secret leak anywhere
    for m in debrief["moments"]:
        assert has_devanagari(m["player_quote"]) is False
        for th in m["thoughts"]:
            assert has_devanagari(th) is False
            assert "printing press" not in th.lower()


@pytest.mark.asyncio
async def test_debrief_strong_outcome_clears_trick(settings):
    sc = load_scenario("papa")
    session = _make_papa_session()
    session.outcome = "strong"
    session.secret_state = "OPEN"

    async def good_llm():
        return {
            "moments": [
                {"turn_index": 2, "thoughts": ["She noticed my worry.", "That matters.", "Let's talk."]}
            ],
            "next_time_trick": "label",  # code MUST drop this on strong outcome!
        }

    debrief, _ = await generate_debrief(session, sc, settings, llm_caller=good_llm)
    assert debrief is not None
    assert debrief["next_time_trick"] is None


@pytest.mark.asyncio
async def test_debrief_timeout_uses_fallback_and_fails_only_when_no_thoughts(settings):
    sc = load_scenario("papa")
    session = _make_papa_session()

    async def failing_llm():
        raise TimeoutError("simulated timeout")

    debrief, fallback_used = await generate_debrief(session, sc, settings, llm_caller=failing_llm)
    assert fallback_used is True
    assert debrief is not None
    assert [m["turn_index"] for m in debrief["moments"]] == [2, 4, 5]

    # If thought_raw is missing on all candidate turns -> debrief_failed (None)
    for t in session.turns:
        t.thought_raw = None
    debrief2, fallback_used2 = await generate_debrief(session, sc, settings, llm_caller=failing_llm)
    assert debrief2 is None
    assert fallback_used2 is True


@pytest.mark.asyncio
async def test_debrief_empty_candidates_returns_quiet_fallback(settings):
    sc = load_scenario("raise")
    session = CallSession.create("sess_01ARZ3NDEKTSV4RRFFQ69G5FAW", sc, "aditi")
    session.outcome = "player_ended"
    debrief, fallback_used = await generate_debrief(session, sc, settings)
    assert fallback_used is False
    assert debrief == {"moments": [], "next_time_trick": "ask_how_what"}


def test_store_atomic_write_and_private_http_reader_public_only(tmp_path: Path, settings):
    sc = load_scenario("papa")
    session = _make_papa_session()
    session.status = "debrief_ready"
    session.result_payload = {"outcome": "partial", "color": "amber", "headline": "Papa said he'll think about it."}
    session.debrief = {"moments": [], "next_time_trick": "label"}

    store = SessionStore(log_dir=tmp_path)
    saved_path = store.save(session, settings)
    assert saved_path.exists()

    # Verify full file has internal, but read_public strips internal
    full = json.loads(saved_path.read_text(encoding="utf-8"))
    assert "internal" in full
    pub = store.read_public(session.session_id)
    assert pub is not None
    assert "internal" not in pub
    assert pub["status"] == "debrief_ready"

    # Verify HTTP route logic directly (sandbox-safe, zero internal leakage)
    status_ok, body = route_public_get(store, f"/sessions/{session.session_id}")
    assert status_ok == 200
    assert body["status"] == "debrief_ready"
    assert "internal" not in body
    assert "final_state" not in body

    status_bad, _ = route_public_get(store, "/sessions/../etc/passwd")
    assert status_bad == 400

    status_404, _ = route_public_get(store, "/sessions/sess_01ARZ3NDEKTSV4RRFFQ69G5FFF")
    assert status_404 == 404

    status_health, hbody = route_public_get(store, "/health")
    assert status_health == 200
    assert hbody == {"ok": True}
