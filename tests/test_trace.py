from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from rich.console import Console

from agent.config import load_scenario, load_settings
from agent.session import CallSession
from agent.store import SessionStore, route_public_get
from agent.trace import DevTracer
from tools.inspector import list_sessions, route_inspector_api


def test_dev_tracer_writes_jsonl_and_never_leaks_to_public_store(tmp_path: Path):
    settings = load_settings()
    sc = load_scenario("raise")
    sid = "sess_01ARZ3NDEKTSV4RRFFQ69G5TR1"
    session = CallSession.create(sid, sc, "aditi")

    buf = StringIO()
    console = Console(file=buf, force_terminal=False, highlight=False)
    tracer = DevTracer(session_id=sid, log_dir=tmp_path, enabled=True, console=console)

    tracer.call_start(session, sc, settings, connect_wait_ms=140)
    tracer.stt(1, "I led 3 of 5 releases. How do we make 20% work?", {"held_silence": False}, [{"kind": "percent", "value": 20, "raw": "20%"}])
    tracer.judge(
        turn_index=1,
        latency_ms=190,
        input_text="Recent conversation...",
        probabilities={"ask_how_what": 0.96, "blame_mock_compare": 0.82},
        thresholds=settings.judge.thresholds,
        flags={"ask_how_what": True, "blame_mock_compare": False},
        suppressed=[],
    )
    tracer.rules(
        turn_index=1,
        before={"trust": 40, "patience": 80, "limit": "5%", "current_offer": "5%", "secret_state": "HIDDEN"},
        after={"trust": 52, "patience": 90, "limit": "9%", "current_offer": "8%", "secret_state": "HIDDEN"},
        delta_trust=12,
        delta_patience=10,
        private_note="Trust: 52/100...",
    )
    tracer.guard_rewrite(1, "Okay 20% done.", "Right now 9% is as far as I can go.", "unauthorized_percent", "20%")
    tracer.llm_reply(1, "Right now 9% is as far as I can go.", first_sentence_ms=720, clue_dropped=False, rewrites=1)
    tracer.tts_speak(1, "simran_enhi_customer", turn_e2e_ms=1450)
    tracer.thought(
        1,
        {"heard": "She led 3 of 5 releases.", "means": "Strong proof.", "decided": "Move offer to 8%."},
        user_roman="I led 3 of 5 releases.",
        npc_roman="Right now 9% is as far as I can go.",
        latency_ms=1100,
    )

    # Verify terminal output captured every pipeline step
    out = buf.getvalue()
    for marker in ("CALL STARTED", "[STT]", "[JUDGE]", "[RULES]", "[GUARD]", "[LLM]", "[TTS]", "[BG T1]"):
        assert marker in out

    # Verify JSONL file written with 8 structured events
    events_file = tmp_path / f"{sid}.events.jsonl"
    assert events_file.exists()
    lines = [json.loads(x) for x in events_file.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lines) == 8

    # Verify public store NEVER serves .events.jsonl
    store = SessionStore(log_dir=tmp_path)
    status_pub, _ = route_public_get(store, f"/sessions/{sid}.events.jsonl")
    assert status_pub == 400
    status_404, _ = route_public_get(store, f"/sessions/{sid}")
    assert status_404 == 404

    # Verify inspector API lists the live session and serves HTML + full detail
    sessions = list_sessions(tmp_path)
    assert len(sessions) == 1
    assert sessions[0]["session_id"] == sid
    assert sessions[0]["live"] is True

    st_html, ct_html, html_bytes = route_inspector_api(tmp_path, "/")
    assert st_html == 200 and "text/html" in ct_html and b"Callback Inspector" in html_bytes

    st_det, _, det_bytes = route_inspector_api(tmp_path, f"/api/sessions/{sid}")
    assert st_det == 200
    det = json.loads(det_bytes.decode("utf-8"))
    assert len(det["events"]) == 8
    assert det["events"][2]["data"]["probabilities"]["blame_mock_compare"] == 0.82


def test_dev_tracer_disabled_writes_nothing(tmp_path: Path):
    settings = load_settings()
    sc = load_scenario("papa")
    sid = "sess_01ARZ3NDEKTSV4RRFFQ69G5TR2"
    session = CallSession.create(sid, sc, "rohan")

    tracer = DevTracer(session_id=sid, log_dir=tmp_path, enabled=False)
    tracer.call_start(session, sc, settings, connect_wait_ms=100)
    tracer.stt(1, "hello papa", {}, [])

    assert not (tmp_path / f"{sid}.events.jsonl").exists()
