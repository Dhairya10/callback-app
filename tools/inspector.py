#!/usr/bin/env python3
"""
Callback Local Pipeline Inspector (Developer-Only Sidecar UI)

Reads live `.events.jsonl` streams and saved `sess_*.json` logs from `./agent/logs/sessions`
(never deployed to Fly, never exposed to end users).

Usage:
  uv run --project agent python tools/inspector.py
  # or: python3 tools/inspector.py --port 8090 --dir ./agent/logs/sessions
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SESSION_ID_RE = re.compile(r"^sess_[0-9A-Za-z_-]{8,40}$")
DEFAULT_LOG_DIR = Path(__file__).resolve().parent.parent / "agent" / "logs" / "sessions"


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    if not path.exists():
        return events
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    events.append(obj)
            except json.JSONDecodeError:
                continue
    except OSError:
        pass
    return events


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def list_sessions(log_dir: Path) -> List[Dict[str, Any]]:
    if not log_dir.exists():
        return []

    by_id: Dict[str, Dict[str, Any]] = {}
    for p in log_dir.iterdir():
        if not p.is_file():
            continue
        name = p.name
        if name.endswith(".events.jsonl"):
            sid = name[: -len(".events.jsonl")]
            kind = "events"
        elif name.endswith(".json"):
            sid = name[: -len(".json")]
            kind = "json"
        else:
            continue
        if not SESSION_ID_RE.match(sid):
            continue
        entry = by_id.setdefault(
            sid,
            {
                "session_id": sid,
                "has_events": False,
                "has_json": False,
                "mtime": 0.0,
            },
        )
        entry["mtime"] = max(entry["mtime"], p.stat().st_mtime)
        if kind == "events":
            entry["has_events"] = True
        else:
            entry["has_json"] = True

    summaries: List[Dict[str, Any]] = []
    for sid, meta in by_id.items():
        events = _read_jsonl(log_dir / f"{sid}.events.jsonl") if meta["has_events"] else []
        saved = _read_json(log_dir / f"{sid}.json") if meta["has_json"] else None

        character = "unknown"
        outcome = None
        status = "in_progress"
        turns_count = 0

        if events:
            for ev in events:
                t = ev.get("type")
                d = ev.get("data") or {}
                if t == "call_start":
                    character = d.get("npc_name") or d.get("character", character)
                elif t == "creator_start":
                    character = "New character"
                elif t == "creator_done":
                    status = d.get("status", "created")
                    character = "Created " + ((d.get("character") or {}).get("name") or "nobody")
                elif t == "stt":
                    turns_count = max(turns_count, int(ev.get("turn_index") or 0))
                elif t == "call_end":
                    status = "ended"
                    outcome = (d.get("result") or {}).get("outcome")
                elif t == "debrief":
                    status = d.get("status", "debrief_ready")

        if saved:
            pub = saved.get("public") or {}
            internal = saved.get("internal") or {}
            character = internal.get("character_name") or character
            if pub.get("mode") == "create":
                character = "Created " + ((pub.get("character") or {}).get("name") or "nobody")
            status = pub.get("status", status)
            res = pub.get("result") or {}
            outcome = res.get("outcome", outcome)
            turns_count = max(turns_count, len(internal.get("turns") or []))

        is_live = meta["has_events"] and status == "in_progress" and (time.time() - meta["mtime"] < 900)
        summaries.append(
            {
                "session_id": sid,
                "character": character,
                "status": status,
                "outcome": outcome,
                "turns_count": turns_count,
                "live": is_live,
                "has_events": meta["has_events"],
                "mtime": meta["mtime"],
            }
        )

    summaries.sort(key=lambda x: (x["mtime"], x["session_id"]), reverse=True)
    return summaries


def load_session_detail(log_dir: Path, session_id: str) -> Optional[Dict[str, Any]]:
    if not SESSION_ID_RE.match(session_id or ""):
        return None
    events_path = log_dir / f"{session_id}.events.jsonl"
    json_path = log_dir / f"{session_id}.json"
    if not events_path.exists() and not json_path.exists():
        return None
    events = _read_jsonl(events_path)
    saved = _read_json(json_path)
    return {
        "session_id": session_id,
        "events": events,
        "saved": saved,
    }


def route_inspector_api(log_dir: Path, raw_path: str) -> Tuple[int, str, bytes]:
    """Pure request router for unit tests and HTTP handler (excluding SSE stream)."""
    path = (raw_path or "/").split("?", 1)[0]
    if path == "/" or path == "/index.html":
        return 200, "text/html; charset=utf-8", INSPECTOR_HTML.encode("utf-8")
    if path == "/api/sessions":
        body = json.dumps({"sessions": list_sessions(log_dir)}, ensure_ascii=False).encode("utf-8")
        return 200, "application/json; charset=utf-8", body
    if path.startswith("/api/sessions/"):
        sid = path[len("/api/sessions/") :].strip("/")
        if not SESSION_ID_RE.match(sid):
            return 400, "application/json; charset=utf-8", b'{"error":"invalid_session_id"}'
        detail = load_session_detail(log_dir, sid)
        if detail is None:
            return 404, "application/json; charset=utf-8", b'{"error":"not_found"}'
        return 200, "application/json; charset=utf-8", json.dumps(detail, ensure_ascii=False).encode("utf-8")
    return 404, "application/json; charset=utf-8", b'{"error":"not_found"}'


INSPECTOR_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Callback · Pipeline Inspector (Local Dev)</title>
<style>
  :root {
    --bg: #0b0d10; --panel: #13161c; --card: #191d26; --border: #282e3b;
    --text: #eef1f6; --muted: #98a2b3; --dim: #667085;
    --blue: #7ab3ff; --green: #5fd68d; --amber: #f2c46d; --red: #f2827c; --purple: #c59bff; --cyan: #67e8f9;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font: 13px/1.5 ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; height: 100vh; display: flex; overflow: hidden; }
  code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12px; }
  aside { width: 280px; border-right: 1px solid var(--border); background: var(--panel); display: flex; flex-direction: column; flex-shrink: 0; }
  .aside-head { padding: 14px 16px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }
  .aside-title { font-weight: 700; font-size: 14px; letter-spacing: 0.02em; }
  .badge-dev { font-size: 10px; font-weight: 700; padding: 2px 6px; background: #263042; color: var(--blue); border: 1px solid #354663; }
  .session-list { flex: 1; overflow-y: auto; }
  .sess-item { width: 100%; text-align: left; background: none; border: none; border-bottom: 1px solid var(--border); color: var(--text); padding: 12px 14px; cursor: pointer; display: flex; flex-direction: column; gap: 4px; }
  .sess-item:hover { background: #1a1f29; }
  .sess-item.active { background: #1f2736; border-left: 3px solid var(--blue); padding-left: 11px; }
  .sess-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-weight: 600; }
  .sess-meta { font-size: 11px; color: var(--muted); display: flex; justify-content: space-between; }
  .pill { display: inline-flex; align-items: center; gap: 5px; font-size: 10px; font-weight: 700; padding: 1px 6px; text-transform: uppercase; letter-spacing: 0.05em; }
  .pill-live { background: rgba(95,214,141,.15); color: var(--green); border: 1px solid rgba(95,214,141,.4); }
  .pill-green { background: rgba(95,214,141,.14); color: var(--green); }
  .pill-amber { background: rgba(242,196,109,.14); color: var(--amber); }
  .pill-red { background: rgba(242,130,124,.14); color: var(--red); }
  .pill-blue { background: rgba(122,179,255,.14); color: var(--blue); }
  .pill-purple { background: rgba(197,155,255,.14); color: var(--purple); }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); animation: pulse 1.2s infinite; }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.25; } }
  main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
  .topbar { padding: 14px 20px; border-bottom: 1px solid var(--border); background: var(--panel); display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px; }
  .meters { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; }
  .kv-box { display: flex; flex-direction: column; gap: 2px; }
  .kv-k { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
  .kv-v { font-size: 13px; font-weight: 600; }
  .content { flex: 1; overflow-y: auto; padding: 18px 20px 60px; display: flex; flex-direction: column; gap: 16px; }
  .models-bar { display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 14px; background: var(--panel); border: 1px solid var(--border); font-size: 11px; color: var(--muted); }
  .models-bar span b { color: var(--text); font-weight: 600; }
  .turn-card { background: var(--panel); border: 1px solid var(--border); }
  .turn-head { padding: 10px 14px; background: #171b23; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .turn-num { font-weight: 700; color: var(--blue); }
  .lat-chips { display: flex; gap: 8px; flex-wrap: wrap; }
  .lat-chip { font-size: 11px; padding: 2px 7px; background: var(--card); border: 1px solid var(--border); color: var(--muted); }
  .lat-chip b { color: var(--text); }
  .stage { padding: 11px 14px; border-bottom: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }
  .stage:last-child { border-bottom: none; }
  .stage-row { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
  .stage-tag { width: 76px; flex-shrink: 0; font-size: 11px; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; }
  .tag-stt { color: var(--blue); }
  .tag-rules { color: var(--amber); }
  .tag-llm { color: var(--green); }
  .tag-tts { color: var(--cyan); }
  .tag-thought { color: var(--muted); }
  .quote { font-size: 14px; color: var(--text); }
  .flags-wrap { display: flex; flex-wrap: wrap; gap: 6px; }
  details { margin-top: 4px; }
  summary { cursor: pointer; font-size: 11px; color: var(--blue); user-select: none; }
  pre.io { margin-top: 6px; padding: 10px; background: #0c0e13; border: 1px solid var(--border); overflow-x: auto; white-space: pre-wrap; word-break: break-word; color: #d5dce8; max-height: 320px; }
  .debrief-card { background: var(--panel); border: 1px solid var(--border); padding: 14px; display: flex; flex-direction: column; gap: 12px; }
  .moment-item { padding: 10px 12px; background: var(--card); border-left: 3px solid var(--dim); display: flex; flex-direction: column; gap: 4px; }
  .moment-item.green { border-left-color: var(--green); }
  .moment-item.amber { border-left-color: var(--amber); }
  .moment-item.red { border-left-color: var(--red); }
  .timer-strip { display: flex; flex-wrap: wrap; gap: 6px; }
  .empty { color: var(--muted); padding: 40px 20px; text-align: center; }
</style>
</head>
<body>
  <aside>
    <div class="aside-head">
      <span class="aside-title">Callback Inspector</span>
      <span class="badge-dev">LOCAL DEV</span>
    </div>
    <div id="sessionList" class="session-list">
      <div class="empty">Waiting for calls…</div>
    </div>
  </aside>
  <main>
    <div id="topbar" class="topbar">
      <div class="kv-box">
        <div class="kv-k">Status</div>
        <div class="kv-v">Select a call or start talking in Callback</div>
      </div>
    </div>
    <div id="content" class="content">
      <div class="empty">
        Run <code>uv run --project agent python -m agent.main dev</code> with <code>DEV_TRACE=1</code> and start a call at <code>http://localhost:3000</code>.<br /><br />
        Everything the player says, whether a yes is allowed before each reply, the private note, what was heard, the thoughts, the result and the debrief will show up live here.
      </div>
    </div>
  </main>

<script>
let selectedId = null;
let eventSource = null;
let currentEvents = [];
let currentSaved = null;

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;" }[c]));
}

function median(arr) {
  const nums = arr.filter(x => typeof x === "number" && !Number.isNaN(x)).sort((a,b) => a - b);
  if (!nums.length) return null;
  const mid = Math.floor(nums.length / 2);
  return nums.length % 2 ? nums[mid] : Math.round((nums[mid - 1] + nums[mid]) / 2);
}

async function refreshSessions() {
  try {
    const res = await fetch("/api/sessions", { cache: "no-store" });
    const data = await res.json();
    const list = data.sessions || [];
    const el = document.getElementById("sessionList");
    if (!list.length) {
      el.innerHTML = '<div class="empty">No sessions in log dir yet.</div>';
      return;
    }
    el.innerHTML = list.map(s => {
      const badge = s.live
        ? '<span class="pill pill-live"><span class="dot"></span>LIVE</span>'
        : s.outcome
          ? `<span class="pill ${s.outcome === 'strong' ? 'pill-green' : s.outcome === 'no_deal' ? 'pill-red' : 'pill-amber'}">${esc(s.outcome)}</span>`
          : `<span class="pill pill-blue">${esc(s.status)}</span>`;
      const active = s.session_id === selectedId ? "active" : "";
      const when = new Date(s.mtime * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      return `<button class="sess-item ${active}" onclick="selectSession('${esc(s.session_id)}')">
        <div class="sess-top"><span>${esc(s.character)}</span>${badge}</div>
        <div class="sess-meta"><span>${esc(s.session_id.slice(0, 15))}…</span><span>${s.turns_count}t · ${when}</span></div>
      </button>`;
    }).join("");

    // Auto-select newest live session if none selected
    if (!selectedId) {
      selectSession(list[0].session_id);
    } else if (list[0].live && list[0].session_id !== selectedId && currentEvents.some(e => e.type === "call_end")) {
      selectSession(list[0].session_id);
    }
  } catch (e) {}
}

async function selectSession(sid) {
  selectedId = sid;
  if (eventSource) {
    eventSource.close();
    eventSource = null;
  }
  const res = await fetch(`/api/sessions/${encodeURIComponent(sid)}`, { cache: "no-store" });
  if (!res.ok) return;
  const detail = await res.json();
  currentEvents = detail.events || [];
  currentSaved = detail.saved || null;
  render();

  // Open SSE stream for live updates
  eventSource = new EventSource(`/api/stream/${encodeURIComponent(sid)}`);
  eventSource.onmessage = (ev) => {
    try {
      const parsed = JSON.parse(ev.data);
      currentEvents.push(parsed);
      render();
      if (parsed.type === "debrief" || parsed.type === "call_end") {
        setTimeout(() => refreshSessions(), 400);
      }
    } catch {}
  };
  refreshSessions();
}

function buildSynthesizedEventsFromSaved(saved) {
  if (!saved) return [];
  const pub = saved.public || {};
  const internal = saved.internal || {};
  const out = [{
    type: "call_start",
    data: {
      npc_name: internal.character_name,
      player: (internal.player || {}).name,
      models: internal.models || {},
    }
  }];
  for (const t of (internal.turns || [])) {
    out.push({ type: "stt", turn_index: t.turn_index, data: { user_raw: t.user_raw, silence_before_s: t.silence_before_s, word_count: (t.user_raw||"").split(/\s+/).length } });
    out.push({ type: "state", turn_index: t.turn_index, data: { yes_allowed: t.yes_allowed } });
    if (t.npc_raw) out.push({ type: "llm_reply", turn_index: t.turn_index, data: { npc_raw: t.npc_raw, first_sentence_ms: t.first_sentence_ms } });
    if (t.turn_e2e_ms) out.push({ type: "tts_speak", turn_index: t.turn_index, data: { speaker: "-", turn_e2e_ms: t.turn_e2e_ms } });
    if (t.eval) out.push({ type: "thought", turn_index: t.turn_index, data: { eval: t.eval, latency_ms: t.thought_ms, user_roman: t.user_roman, held_silence: t.held_silence } });
  }
  if (pub.mode === "create") {
    for (const i of (internal.intake || [])) out.push({ type: "creator_line", data: i });
    out.push({ type: "creator_done", data: { status: pub.status, character: pub.character || {} } });
  }
  if (pub.result) {
    out.push({ type: "call_end", data: { reason: internal.end_reason, result: pub.result, duration_seconds: pub.duration_seconds, final_state: internal.final_state || {} } });
  }
  if (pub.debrief) {
    out.push({ type: "debrief", data: { latency_ms: 0, status: pub.status, fallback_used: internal.debrief_fallback_used, prompt_input: "", raw_output: {}, validated_output: pub.debrief } });
  }
  return out;
}

function render() {
  const events = currentEvents.length ? currentEvents : buildSynthesizedEventsFromSaved(currentSaved);
  let callStart = null, callEnd = null, debriefEv = null;
  const turns = new Map();
  const timers = [];
  const creatorLines = [];
  let creatorDone = null;
  let state = {};

  for (const ev of events) {
    const d = ev.data || {};
    if (ev.type === "call_start") {
      callStart = d;
      if (d.initial_state) state = { ...state, ...d.initial_state };
    } else if (ev.type === "call_end") {
      callEnd = d;
      if (d.final_state) state = { ...state, ...d.final_state };
    } else if (ev.type === "debrief") {
      debriefEv = d;
    } else if (ev.type === "creator_line") {
      creatorLines.push(d);
    } else if (ev.type === "creator_done") {
      creatorDone = d;
    } else if (ev.type === "timer") {
      timers.push({ elapsed_s: ev.elapsed_s, ...d });
    } else if (ev.turn_index != null) {
      if (!turns.has(ev.turn_index)) {
        turns.set(ev.turn_index, { turn_index: ev.turn_index });
      }
      const bucket = turns.get(ev.turn_index);
      bucket[ev.type] = d;
      if (ev.type === "state" && d.state) state = { ...state, ...d.state };
      if (ev.type === "thought" && d.state_after) state = { ...state, ...d.state_after };
    }
  }

  const turnArr = Array.from(turns.values()).sort((a,b) => a.turn_index - b.turn_index);
  const medThought = median(turnArr.map(t => t.thought?.latency_ms));
  const medFirst = median(turnArr.map(t => t.llm_reply?.first_sentence_ms));
  const medE2e = median(turnArr.map(t => t.tts_speak?.turn_e2e_ms));

  const kv = (k, v, color) => `<div class="kv-box"><div class="kv-k">${k}</div><div class="kv-v"${color ? ` style="color:${color}"` : ""}>${esc(v)}</div></div>`;
  const yesNo = v => v ? "yes" : "no";

  document.getElementById("topbar").innerHTML = `
    <div class="meters">
      ${kv("On the call", creatorLines.length ? "New character" : `${callStart?.npc_name || "-"} · ${callStart?.player || "-"}`)}
      ${creatorLines.length ? "" : [
        kv("May say yes", yesNo(state.yes_allowed), state.yes_allowed ? "var(--green)" : "var(--amber)"),
        kv("Pushed back", yesNo(state.pushed_back)),
        kv("Brush-off tried", yesNo(state.brush_off_tried)),
        kv("Moved by", (state.moved_by || []).join(" / ") || "nothing yet"),
        kv("Mood", `${state.temperature || "warm"}, hurt ${state.hurt_count || 0}x`, state.temperature === "cold" ? "var(--red)" : ""),
        kv("Ask", state.main_ask || "-"),
        kv("Agreed / refused", state.agreed || state.refused || "-"),
      ].join("")}
    </div>
    <div class="lat-chips">
      <span class="lat-chip">Thought p50: <b>${medThought != null ? medThought + "ms" : "—"}</b></span>
      <span class="lat-chip">1st Sent p50: <b>${medFirst != null ? medFirst + "ms" : "—"}</b></span>
      <span class="lat-chip">E2E p50: <b style="color:${medE2e!=null && medE2e<=2000 ? 'var(--green)' : 'var(--amber)'}">${medE2e != null ? medE2e + "ms" : "—"}</b></span>
    </div>
  `;

  const blocks = [];

  if (callStart?.models) {
    const m = callStart.models;
    blocks.push(`<div class="models-bar">
      ${Object.entries(m).map(([k,v]) => `<span><b>${esc(k.toUpperCase())}:</b> ${esc(v)}</span>`).join(" · ")}
    </div>`);
  }

  if (timers.length) {
    blocks.push(`<div class="timer-strip">
      ${timers.map(tm => `<span class="pill pill-amber">⏱ ${esc(tm.name)} ${tm.detail ? "· " + esc(tm.detail) : ""} (${tm.elapsed_s ?? ""}s)</span>`).join("")}
    </div>`);
  }

  for (const l of creatorLines) {
    blocks.push(`<div class="stage-row"><span class="stage-tag ${l.who === "app" ? "tag-llm" : "tag-stt"}">${esc(l.who)}</span><span class="quote">${esc(l.text)}</span></div>`);
  }
  if (creatorDone) {
    blocks.push(`<section class="debrief-card"><div class="stage-row"><span class="pill pill-purple">${esc(creatorDone.status)}</span><span>${esc(creatorDone.latency_ms ?? "")}ms</span></div><pre class="io">${esc(JSON.stringify({ ...creatorDone.character, sealedSheet: undefined, intake: undefined }, null, 2))}</pre></section>`);
  }

  for (const t of turnArr) {
    const st = t.state;
    const l = t.llm_reply;
    const tts = t.tts_speak;
    const th = t.thought;

    blocks.push(`<section class="turn-card">
      <div class="turn-head">
        <span class="turn-num">TURN ${t.turn_index}</span>
        <div class="lat-chips">
          ${l?.first_sentence_ms != null ? `<span class="lat-chip">1st Sent: <b>${l.first_sentence_ms}ms</b></span>` : ""}
          ${tts ? `<span class="lat-chip">E2E: <b>${tts.turn_e2e_ms}ms</b></span>` : ""}
          ${th?.latency_ms != null ? `<span class="lat-chip">Thought (bg): <b>${th.latency_ms}ms</b></span>` : ""}
        </div>
      </div>

      ${t.stt ? `<div class="stage">
        <div class="stage-row">
          <span class="stage-tag tag-stt">STT</span>
          <span class="quote">“${esc(t.stt.user_raw)}”</span>
        </div>
        <div class="flags-wrap">
          <span class="lat-chip">words: <b>${t.stt.word_count ?? "-"}</b></span>
          <span class="lat-chip">quiet before: <b>${t.stt.silence_before_s ?? 0}s</b></span>
        </div>
      </div>` : ""}

      ${st ? `<div class="stage">
        <div class="stage-row">
          <span class="stage-tag tag-rules">BEFORE</span>
          <span class="pill ${st.yes_allowed ? "pill-green" : "pill-amber"}">${st.yes_allowed ? "may say yes" : "not yet"}</span>
        </div>
        ${st.private_note ? `<details><summary>Private note for this reply</summary><pre class="io">${esc(st.private_note)}</pre></details>` : ""}
      </div>` : ""}

      ${l ? `<div class="stage">
        <div class="stage-row">
          <span class="stage-tag tag-llm">LLM</span>
          <span class="quote">“${esc(l.npc_raw)}”</span>
          ${l.interrupted ? '<span class="pill pill-red">cut off</span>' : ""}
        </div>
      </div>` : ""}

      ${tts ? `<div class="stage">
        <div class="stage-row">
          <span class="stage-tag tag-tts">TTS</span>
          <span>speaker <code>${esc(tts.speaker)}</code> · user_end → agent_speak: <b>${tts.turn_e2e_ms}ms</b></span>
        </div>
      </div>` : ""}

      ${th ? `<div class="stage">
        <div class="stage-row">
          <span class="stage-tag tag-thought">THOUGHT</span>
          <span>${th.eval ? `<i>${esc(th.eval.heard)}</i> → <i>${esc(th.eval.means)}</i> → <b><i>${esc(th.eval.decided)}</i></b>` : "(none)"}</span>
        </div>
        ${th.eval ? `<div class="flags-wrap">
          <span class="pill pill-blue">${esc(th.eval.mood)}</span>
          <span class="pill ${th.eval.impact === "worked" ? "pill-green" : th.eval.impact === "hurt" ? "pill-red" : "pill-amber"}">${esc(th.eval.impact)}</span>
          ${["pushed_back", "brush_off", "hurt", "repaired"].filter(k => th.eval[k]).map(k => `<span class="pill pill-purple">${k.replace("_", " ")}</span>`).join("")}
          ${["moved_by", "agreed", "refused"].filter(k => th.eval[k]).map(k => `<span class="pill pill-green">${k.replace("_", " ")}: ${esc(th.eval[k])}</span>`).join("")}
          ${th.held_silence ? '<span class="pill pill-amber">held silence</span>' : ""}
        </div>` : ""}
        ${th.user_roman ? `<div style="font-size:11px;color:var(--muted)">user_roman: "${esc(th.user_roman)}"</div>` : ""}
      </div>` : ""}
    </section>`);
  }

  if (callEnd) {
    const res = callEnd.result || {};
    blocks.push(`<section class="debrief-card">
      <div class="stage-row">
        <span class="pill ${res.color === 'green' ? 'pill-green' : res.color === 'amber' ? 'pill-amber' : 'pill-red'}">CALL ENDED · ${esc(res.outcome)}</span>
        <b>${esc(res.headline)}</b>
        <span style="color:var(--muted)">${callEnd.duration_seconds}s · reason=${esc(callEnd.reason)} · wait_faces=${esc(JSON.stringify(res.wait_faces || []))}</span>
      </div>
    </section>`);
  }

  if (debriefEv) {
    const val = debriefEv.validated_output || {};
    const moments = val.moments || [];
    blocks.push(`<section class="debrief-card">
      <div class="stage-row">
        <span class="pill pill-purple">DEBRIEF · ${esc(debriefEv.status)}</span>
        <span>latency: <b>${debriefEv.latency_ms}ms</b> · fallback: <b>${String(debriefEv.fallback_used)}</b> · next_time_trick: <code>${esc(val.next_time_trick)}</code></span>
      </div>
      ${moments.map(m => `<div class="moment-item ${esc(m.mark)}">
        <div><b>T${m.turn_index} [${esc(m.mark).toUpperCase()}]</b> “${esc(m.player_quote)}”</div>
        <div style="color:var(--muted)">${(m.thoughts || []).map(esc).join(" → ")}</div>
      </div>`).join("") || '<div style="color:var(--muted)">No qualifying moments.</div>'}
      <details><summary>Inspect Debrief LLM Prompt &amp; Raw vs Validated JSON</summary>
        ${debriefEv.prompt_input ? `<pre class="io">PROMPT INPUT:\n${esc(debriefEv.prompt_input)}</pre>` : ""}
        <pre class="io">RAW MODEL OUTPUT:\n${esc(JSON.stringify(debriefEv.raw_output || {}, null, 2))}\n\nVALIDATED OUTPUT:\n${esc(JSON.stringify(val, null, 2))}</pre>
      </details>
    </section>`);
  }

  document.getElementById("content").innerHTML = blocks.join("") || '<div class="empty">Waiting for first turn…</div>';
}

refreshSessions();
setInterval(refreshSessions, 2500);
</script>
</body>
</html>
"""


def _make_handler(log_dir: Path):
    class InspectorHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path.startswith("/api/stream/"):
                sid = path[len("/api/stream/") :].strip("/")
                if not SESSION_ID_RE.match(sid):
                    self.send_response(400)
                    self.end_headers()
                    return
                self._serve_sse(log_dir / f"{sid}.events.jsonl")
                return

            status, ctype, body = route_inspector_api(log_dir, self.path)
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _serve_sse(self, events_path: Path) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            # Start tailing AFTER the lines already fetched by initial GET /api/sessions/<sid>
            offset = events_path.stat().st_size if events_path.exists() else 0
            try:
                while True:
                    if events_path.exists():
                        size = events_path.stat().st_size
                        if size > offset:
                            with events_path.open("r", encoding="utf-8") as fh:
                                fh.seek(offset)
                                chunk = fh.read()
                                offset = fh.tell()
                            for line in chunk.splitlines():
                                line = line.strip()
                                if line:
                                    self.wfile.write(f"data: {line}\n\n".encode("utf-8"))
                            self.wfile.flush()
                    time.sleep(0.25)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

    return InspectorHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Callback Local Pipeline Inspector (dev-only)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("INSPECTOR_PORT", "8090")))
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path(os.environ.get("SESSION_LOG_DIR", str(DEFAULT_LOG_DIR))),
        help="Path to session logs directory",
    )
    args = parser.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)

    server = ThreadingHTTPServer(("127.0.0.1", args.port), _make_handler(args.dir))
    print(f"Callback Pipeline Inspector listening on http://127.0.0.1:{args.port} (reading {args.dir})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down inspector.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
