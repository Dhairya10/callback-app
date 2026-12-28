from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, AsyncIterable, Dict, List, Optional

from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    ModelSettings,
    RunContext,
    WorkerOptions,
    cli,
    function_tool,
)
from livekit.agents.llm import StopResponse
from livekit.plugins import openai as lk_openai
from livekit.plugins import sarvam
from ulid import ULID

from .config import (
    CHARACTERS,
    ScenarioConfig,
    Settings,
    build_character_system_prompt,
    load_scenario,
    load_settings,
)
from .debrief import generate_debrief
from .guard import (
    extract_amounts,
    format_limit_display,
    guard_and_maybe_rewrite,
    has_devanagari,
    sentence_contains_clue,
)
from .judge import GeminiJudge
from .rules import process_turn, resolve_call_result, validate_tool_offer_or_deal
from .session import CallSession, TurnRecord, utc_now_iso
from .store import SessionStore, is_valid_session_id, start_internal_server
from .telemetry import TelemetryClient
from .thought import ThoughtAndTranslitService
from .timers import CallTimers
from .trace import DevTracer

logger = logging.getLogger("callback.main")

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.?!।])\s+")
MIC_PUBLISH_TIMEOUT_S = 45.0
LAST_THOUGHT_AWAIT_CAP_S = 2.5

# Lightweight probe detector for unlocking backstory in `llm_tools` mode after a clue was dropped
_CLUE_PROBE_HINTS: Dict[str, tuple[str, ...]] = {
    "raise": ("boss", "who else", "who decides", "leadership", "approval", "last time", "up to", "manager", "किसके हाथ", "कौन"),
    "papa": ("business", "happened", "experience", "why", "know so much", "knowledge", "बिज़नेस", "बिजनेस", "क्या हुआ", "कैसे पता"),
    "deposit": ("last tenant", "previous tenant", "what happened", "why", "trusted", "पिछले", "किरायेदार", "क्या हुआ"),
}


def _load_env() -> None:
    root = Path(__file__).resolve().parent.parent
    for candidate in (root / "agent" / ".env", root / ".env", root / "scripts" / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)


def _parse_call_metadata(ctx: JobContext) -> Dict[str, str]:
    raw_sources: List[str] = []
    if getattr(ctx, "job", None) and getattr(ctx.job, "metadata", None):
        raw_sources.append(str(ctx.job.metadata))
    if getattr(ctx, "room", None) and getattr(ctx.room, "metadata", None):
        raw_sources.append(str(ctx.room.metadata))
    for p in getattr(ctx.room, "remote_participants", {}).values():
        if getattr(p, "metadata", None):
            raw_sources.append(str(p.metadata))

    parsed: Dict[str, Any] = {}
    for src in raw_sources:
        try:
            obj = json.loads(src)
            if isinstance(obj, dict):
                parsed.update(obj)
        except json.JSONDecodeError:
            continue

    scenario_id = str(parsed.get("scenario_id") or os.environ.get("PROBE_SCENARIO", "raise")).lower()
    if scenario_id not in ("raise", "papa", "deposit"):
        scenario_id = "raise"

    character = str(parsed.get("character") or os.environ.get("PROBE_CHARACTER", "aditi")).lower()
    if character not in CHARACTERS:
        character = "aditi"

    session_id = str(parsed.get("session_id") or "")
    if not is_valid_session_id(session_id):
        session_id = f"sess_{ULID()}"

    distinct_id = str(parsed.get("distinct_id") or session_id)
    return {
        "session_id": session_id,
        "scenario_id": scenario_id,
        "character": character,
        "distinct_id": distinct_id,
    }


def _extract_message_text(message: Any) -> str:
    content = getattr(message, "text_content", None)
    if callable(content):
        val = content()
        if isinstance(val, str):
            return val.strip()
    elif isinstance(content, str):
        return content.strip()
    raw = getattr(message, "content", "")
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, list):
        parts = [str(p) for p in raw if isinstance(p, str)]
        return " ".join(parts).strip()
    return str(raw or "").strip()


async def _send_rpc(room: rtc.Room, method: str, payload: Dict[str, Any]) -> bool:
    """Send reliable LiveKit RPC to the first remote participant (browser)."""
    remotes = list(getattr(room, "remote_participants", {}).values())
    if not remotes:
        return False
    target = remotes[0].identity
    try:
        await room.local_participant.perform_rpc(
            destination_identity=target,
            method=method,
            payload=json.dumps(payload, ensure_ascii=False),
            response_timeout=5.0,
        )
        return True
    except Exception as exc:
        logger.debug("RPC %s to %s failed: %s", method, target, exc)
        return False


async def _wait_for_player_audio(room: rtc.Room, timeout_s: float = MIC_PUBLISH_TIMEOUT_S) -> bool:
    """Wait until the remote browser publishes an audio track (or skip in console mock room)."""
    if getattr(room, "name", "") == "console-room":
        return True

    def _has_remote_audio() -> bool:
        for p in room.remote_participants.values():
            for pub in p.track_publications.values():
                if pub.kind == rtc.TrackKind.KIND_AUDIO:
                    return True
        return False

    if _has_remote_audio():
        return True

    ready = asyncio.Event()

    def _check(*_args: Any) -> None:
        if _has_remote_audio():
            ready.set()

    room.on("track_subscribed", _check)
    room.on("track_published", _check)
    room.on("participant_connected", _check)
    try:
        await asyncio.wait_for(ready.wait(), timeout=timeout_s)
        return True
    except asyncio.TimeoutError:
        return False


class CallbackVoiceAgent(Agent):
    """
    LiveKit Voice Agent supporting dual engines via `settings.engine.mode`:
      - `llm_tools` (default): Direct LLM + `@function_tool` (`update_deal_progress`, `end_call`) +
        5 lightweight Python guardrails (zero judge latency, staged clue/backstory context,
        anti-sycophancy turn floor, hard deal bounds, dynamic `en-IN`/`hi-IN` TTS).
      - `rules_judge`: Deterministic 20-flag Gemini Decision 2 judge + `rules.py` + `guard.py` +
        `end_call` tool for clean farewell disconnection.
    """

    def __init__(
        self,
        *,
        ctx: JobContext,
        call_session: CallSession,
        scenario: ScenarioConfig,
        settings: Settings,
        tts_plugin: Any,
        judge: Optional[GeminiJudge],
        thought_svc: ThoughtAndTranslitService,
        store: SessionStore,
        telemetry: TelemetryClient,
        tracer: DevTracer,
    ) -> None:
        self.ctx = ctx
        self.call_session = call_session
        self.scenario = scenario
        self.settings = settings
        self.tts_plugin = tts_plugin
        self.judge = judge
        self.thought_svc = thought_svc
        self.store = store
        self.telemetry = telemetry
        self.tracer = tracer

        self.timers: Optional[CallTimers] = None
        self._pending_bg_tasks: List[asyncio.Task[Any]] = []
        self._end_lock = asyncio.Lock()
        self._ended = False
        self._pending_end_reason: Optional[str] = None
        self._farewell_finished_ev = asyncio.Event()
        self._suppress_turn_capture = False
        self._current_tts_lang = "en-IN"
        self._clue_ready_injected = False
        self._secret_open_injected = False

        self._connect_started_mono = time.monotonic()
        self._user_speech_started_mono: Optional[float] = None
        self._last_turn_end_mono: float = 0.0
        self._agent_was_speaking_on_user_start: bool = False
        self._agent_speaking: bool = False
        self._current_turn: Optional[TurnRecord] = None
        self._clue_dropped_on_prev_npc_turn: bool = False
        self._turn_guard_rewrites: int = 0
        self._turn_clue_dropped_now: bool = False

        instructions = build_character_system_prompt(
            scenario=scenario,
            player_character=call_session.character,
            secret_open=False,
            clue_ready=False,
            engine_mode=call_session.engine_mode,
        )
        super().__init__(instructions=instructions)

    def _track_bg(self, coro: Any, name: str) -> None:
        task = asyncio.create_task(coro, name=name)
        self._pending_bg_tasks.append(task)
        task.add_done_callback(lambda t: self._pending_bg_tasks.remove(t) if t in self._pending_bg_tasks else None)

    def _set_tts_lang_for_text(self, text: str) -> None:
        """
        Switch Sarvam TTS dynamically between `en-IN` (default — pronounces all numbers in
        Indian English!) and `hi-IN` (only when the reply actually contains Devanagari Hindi).
        """
        want = "hi-IN" if has_devanagari(text) else "en-IN"
        if want != self._current_tts_lang:
            try:
                self.tts_plugin.update_options(target_language_code=want)
                self._current_tts_lang = want
                logger.debug("Switched TTS target_language_code -> %s", want)
            except Exception as exc:
                logger.debug("TTS update_options(%s) failed: %s", want, exc)

    async def say_system_line(self, line: str, allow_interruptions: bool = False) -> None:
        """Speak an opening, timer, or forced-exit line without overwriting the last turn's npc_raw."""
        self._set_tts_lang_for_text(line)
        self._suppress_turn_capture = True
        try:
            await self.session.say(line, allow_interruptions=allow_interruptions)
        finally:
            self._suppress_turn_capture = False

    async def _sync_staged_instructions(self) -> None:
        """Context-staged clue & backstory injection (Guardrail #1)."""
        need_update = False
        clue_ready = len(self.call_session.turns) >= self.settings.engine.min_turns_before_clue
        secret_open = self.call_session.secret_state == "OPEN"

        if secret_open and not self._secret_open_injected:
            self._secret_open_injected = True
            self._clue_ready_injected = True
            need_update = True
        elif clue_ready and not self._clue_ready_injected:
            self._clue_ready_injected = True
            need_update = True

        if need_update:
            await self.update_instructions(
                build_character_system_prompt(
                    scenario=self.scenario,
                    player_character=self.call_session.character,
                    secret_open=self._secret_open_injected,
                    clue_ready=self._clue_ready_injected,
                    engine_mode=self.call_session.engine_mode,
                )
            )

    @function_tool(
        name="update_deal_progress",
        description=(
            "Call this whenever you genuinely move your offer/stance during negotiation or share your deeper backstory. "
            "For Raise pass a percentage like '12%' or '20%'; for Deposit pass rupees like '₹1,52,000' or '₹1,75,000'; "
            "for Papa pass 'keep_job', 'weekends_or_think', or 'one_year'."
        ),
    )
    async def tool_update_deal_progress(
        self,
        context: RunContext,
        new_offer: str,
        backstory_revealed: bool = False,
    ) -> str:
        tidx = self._current_turn.turn_index if self._current_turn else len(self.call_session.turns)
        allowed, norm_val, msg = validate_tool_offer_or_deal(
            self.call_session, self.scenario, self.settings, new_offer
        )
        self.tracer.tool_call(
            tidx,
            "update_deal_progress",
            {"new_offer": new_offer, "backstory_revealed": backstory_revealed},
            accepted=allowed,
            message=msg,
        )
        if not allowed:
            return f"REJECTED BY GUARDRAIL: {msg}"

        self.call_session.current_offer = norm_val
        self.call_session.limit = norm_val
        self.call_session.last_npc_made_offer = True
        if self.scenario.id == "papa" and norm_val == "weekends_or_think":
            self.call_session.reached_sochta_hoon = True
        if backstory_revealed and self.call_session.secret_state != "OPEN":
            self.call_session.secret_state = "OPEN"
            await self._sync_staged_instructions()
        return f"Offer updated to {format_limit_display(self.scenario.id, norm_val)}."

    @function_tool(
        name="end_call",
        description=(
            "Call this to end and disconnect the phone call cleanly AFTER saying a brief natural goodbye, whenever: "
            "(1) a deal/outcome is mutually agreed ('deal'), "
            "(2) the caller says bye or walks away ('player_walked_away'), or "
            "(3) the caller is abusive/rude and you decide to hang up ('character_hung_up')."
        ),
    )
    async def tool_end_call(
        self,
        context: RunContext,
        end_reason: str,
        agreed_deal: str = "",
    ) -> str:
        tidx = self._current_turn.turn_index if self._current_turn else len(self.call_session.turns)
        clean_reason = (end_reason or "player_walked_away").strip().lower()
        if clean_reason not in ("deal", "player_walked_away", "character_hung_up", "time_up", "no_response"):
            clean_reason = "player_walked_away"

        if clean_reason == "deal" and agreed_deal.strip():
            allowed, norm_val, msg = validate_tool_offer_or_deal(
                self.call_session, self.scenario, self.settings, agreed_deal
            )
            if not allowed:
                self.tracer.tool_call(
                    tidx,
                    "end_call",
                    {"end_reason": clean_reason, "agreed_deal": agreed_deal},
                    accepted=False,
                    message=msg,
                )
                return f"REJECTED BY GUARDRAIL: {msg} Do NOT end the call yet."
            self.call_session.agreed_deal = norm_val
            self.call_session.current_offer = norm_val
            self.call_session.limit = norm_val
        elif clean_reason == "deal" and self.call_session.agreed_deal is None:
            self.call_session.agreed_deal = self.call_session.current_offer

        self.tracer.tool_call(
            tidx,
            "end_call",
            {"end_reason": clean_reason, "agreed_deal": agreed_deal},
            accepted=True,
            message="disconnect scheduled after farewell audio",
        )
        if self.timers:
            self.timers.mark_ending()
        self._pending_end_reason = clean_reason
        self._farewell_finished_ev.clear()
        asyncio.create_task(self._disconnect_after_farewell(clean_reason), name="disconnect-after-farewell")
        return "Call ending confirmed. Say one short natural goodbye sentence if you have not already."

    async def _disconnect_after_farewell(self, reason: str) -> None:
        """Wait for the farewell TTS audio to finish playing, then cleanly end & disconnect the call."""
        # Give the LLM a moment to start speaking its farewell after the tool returns
        await asyncio.sleep(0.6)
        try:
            await asyncio.wait_for(self._farewell_finished_ev.wait(), timeout=7.0)
        except asyncio.TimeoutError:
            pass
        await asyncio.sleep(0.35)
        await self.end_call_flow(reason)

    async def on_enter(self) -> None:
        has_audio = await _wait_for_player_audio(self.ctx.room, timeout_s=MIC_PUBLISH_TIMEOUT_S)
        if not has_audio:
            logger.info("Player never published mic within %ss; exiting job", MIC_PUBLISH_TIMEOUT_S)
            await self.end_call_flow("disconnected")
            return

        connect_wait_ms = int(round((time.monotonic() - self._connect_started_mono) * 1000))
        self.telemetry.capture_call_started(self.call_session, connect_wait_ms=connect_wait_ms)
        self.tracer.call_start(self.call_session, self.scenario, self.settings, connect_wait_ms=connect_wait_ms)

        player_name = CHARACTERS[self.call_session.character]["name_en"]
        opening_line = self.scenario.fixed_lines["opens"].format(player_name=player_name)

        # Notify browser immediately as the character picks up so ringtone stops right before speech
        await _send_rpc(self.ctx.room, "call_started", {"startedAtMs": int(time.time() * 1000)})
        await self.say_system_line(opening_line, allow_interruptions=True)
        if self.timers:
            self.timers.start_call_clock()
            self.timers.on_agent_listening()

    async def on_user_turn_completed(self, turn_ctx: Any, new_message: Any) -> None:
        if self._ended or self._pending_end_reason is not None:
            raise StopResponse()

        self._last_turn_end_mono = time.perf_counter()
        if self.timers:
            self.timers.cancel_silence_timers()

        user_raw = _extract_message_text(new_message)
        if not user_raw:
            raise StopResponse()

        if has_devanagari(user_raw):
            self.call_session.user_initiated_hindi = True

        # Timing flags
        speech_dur_s = 0.0
        if self._user_speech_started_mono is not None:
            speech_dur_s = max(0.0, time.monotonic() - self._user_speech_started_mono)
            self._user_speech_started_mono = None
        timing_flags = {
            "held_silence": bool(self.call_session.pending_silence_bonus),
            "over_40s": speech_dur_s > 40.0,
            "interrupted": bool(self._agent_was_speaking_on_user_start and len(user_raw.split()) >= 2),
        }
        self.call_session.pending_silence_bonus = False
        self._agent_was_speaking_on_user_start = False

        next_turn_idx = len(self.call_session.turns) + 1
        extracted = extract_amounts(user_raw, scenario_unit=self.scenario.unit)
        self.tracer.stt(
            turn_index=next_turn_idx,
            user_raw=user_raw,
            timing_flags=timing_flags,
            extracted_amounts=extracted,
            speech_dur_s=speech_dur_s,
        )

        # Track substantive turns (>=5 words, excluding pure short greetings) for anti-sycophancy guardrail
        if len(user_raw.split()) >= 5:
            self.call_session.substantive_turns += 1

        # ------------------------------------------------------------------
        # ENGINE MODE A/B: `llm_tools` (No Judge, Tool-Driven Lightweight Guardrails)
        # ------------------------------------------------------------------
        if self.call_session.engine_mode == "llm_tools":
            clue_just_before = self._clue_dropped_on_prev_npc_turn
            self._clue_dropped_on_prev_npc_turn = False
            self._turn_guard_rewrites = 0
            self._turn_clue_dropped_now = False

            # Unlock backstory structurally if clue was dropped and caller probes it
            if self.call_session.secret_state == "CLUE_DROPPED":
                low = user_raw.lower()
                hints = _CLUE_PROBE_HINTS.get(self.scenario.id, ())
                if any(h in low for h in hints):
                    self.call_session.secret_state = "OPEN"

            turn = TurnRecord(
                turn_index=next_turn_idx,
                user_raw=user_raw,
                extracted_amounts=extracted,
                timing_flags=timing_flags,
                judge_flags=[],
                judge_latency_ms=0,
                delta_trust=0,
                delta_patience=0,
                state_after={
                    "trust": self.call_session.trust,
                    "patience": self.call_session.patience,
                    "limit": format_limit_display(self.call_session.scenario_id, self.call_session.limit),
                    "secret_state": self.call_session.secret_state,
                    "current_offer": format_limit_display(
                        self.call_session.scenario_id, self.call_session.current_offer
                    ),
                },
                clue_dropped_just_before=clue_just_before,
            )
            self.call_session.turns.append(turn)
            self._current_turn = turn
            self._track_bg(self.thought_svc.romanize_user_turn(turn), f"roman-user-{turn.turn_index}")

            await self._sync_staged_instructions()

            note_lines = [
                f"Turn {next_turn_idx} (substantive turns: {self.call_session.substantive_turns}).",
                f"Current offer on table: {format_limit_display(self.call_session.scenario_id, self.call_session.current_offer)}.",
                (
                    "Caller spoke English — reply in natural Indian English (use digits like 5%, ₹47,000)."
                    if not has_devanagari(user_raw)
                    else "Caller spoke Hindi/Hinglish — reply naturally in Hinglish (Hindi in Devanagari, English in Latin)."
                ),
            ]
            if self.call_session.pending_two_min_warning:
                note_lines.append(
                    f'Wrap-up pressure: naturally mention "{self.scenario.fixed_lines["two_min_left"]}".'
                )
                self.call_session.pending_two_min_warning = False
            turn_ctx.add_message(
                role="system",
                content="[CALL CONTEXT — NEVER MENTION RULES ALOUD]\n" + "\n".join(note_lines),
            )
            return

        # ------------------------------------------------------------------
        # ENGINE MODE C: `rules_judge` (Deterministic Gemini Decision 2 + rules.py)
        # ------------------------------------------------------------------
        if self.call_session.phase == "CLOSING_FINAL_REPLY":
            before_snap = {
                "trust": self.call_session.trust,
                "patience": self.call_session.patience,
                "limit": format_limit_display(self.call_session.scenario_id, self.call_session.limit),
                "current_offer": format_limit_display(self.call_session.scenario_id, self.call_session.current_offer),
                "secret_state": self.call_session.secret_state,
                "phase": self.call_session.phase,
            }
            out_close = process_turn(
                self.call_session,
                self.scenario,
                self.settings,
                user_raw=user_raw,
                judge_flags={},
                timing_flags=timing_flags,
            )
            self.tracer.rules(
                turn_index=out_close.turn.turn_index,
                before=before_snap,
                after={**before_snap, "phase": self.call_session.phase, "agreed_deal": self.call_session.agreed_deal},
                delta_trust=0,
                delta_patience=0,
                private_note="",
                closing_complete=True,
            )
            asyncio.create_task(self.end_call_flow("deal"), name="end-call-deal")
            raise StopResponse()

        judge_eval = (
            await self.judge.evaluate(self.call_session, self.scenario, user_raw)
            if self.judge is not None
            else None
        )
        if judge_eval is not None:
            self.tracer.judge(
                turn_index=next_turn_idx,
                latency_ms=judge_eval.latency_ms,
                input_text=judge_eval.input_text,
                probabilities=judge_eval.probabilities,
                thresholds=self.settings.judge.thresholds,
                flags=judge_eval.flags,
                suppressed=judge_eval.suppressed,
                timed_out=judge_eval.timed_out,
                error=judge_eval.error,
            )

        before_state = {
            "trust": self.call_session.trust,
            "patience": self.call_session.patience,
            "limit": format_limit_display(self.call_session.scenario_id, self.call_session.limit),
            "current_offer": format_limit_display(self.call_session.scenario_id, self.call_session.current_offer),
            "secret_state": self.call_session.secret_state,
            "phase": self.call_session.phase,
        }
        clue_just_before = self._clue_dropped_on_prev_npc_turn
        self._clue_dropped_on_prev_npc_turn = False
        self._turn_guard_rewrites = 0
        self._turn_clue_dropped_now = False
        outcome = process_turn(
            self.call_session,
            self.scenario,
            self.settings,
            user_raw=user_raw,
            judge_flags=judge_eval.flags if judge_eval else {},
            timing_flags=timing_flags,
            judge_latency_ms=judge_eval.latency_ms if judge_eval else 0,
            clue_dropped_just_before=clue_just_before,
        )
        self._current_turn = outcome.turn
        after_state = {
            "trust": self.call_session.trust,
            "patience": self.call_session.patience,
            "limit": format_limit_display(self.call_session.scenario_id, self.call_session.limit),
            "current_offer": format_limit_display(self.call_session.scenario_id, self.call_session.current_offer),
            "secret_state": self.call_session.secret_state,
            "phase": self.call_session.phase,
            "agreed_deal": self.call_session.agreed_deal,
        }
        self.tracer.rules(
            turn_index=outcome.turn.turn_index,
            before=before_state,
            after=after_state,
            delta_trust=outcome.turn.delta_trust,
            delta_patience=outcome.turn.delta_patience,
            private_note=outcome.private_note,
            forced_exit=outcome.forced_exit,
            forced_line=outcome.forced_line,
            streaks=self.call_session.trick_streaks,
        )

        self._track_bg(self.thought_svc.romanize_user_turn(outcome.turn), f"roman-user-{outcome.turn.turn_index}")

        if outcome.forced_exit and outcome.forced_line:
            outcome.turn.npc_raw = outcome.forced_line
            if self.timers:
                self.timers.mark_ending()
            await self.say_system_line(outcome.forced_line, allow_interruptions=False)
            asyncio.create_task(
                self.end_call_flow(self.call_session.end_reason or "patience_zero"),
                name="end-call-forced",
            )
            raise StopResponse()

        await self._sync_staged_instructions()
        turn_ctx.add_message(
            role="system",
            content=f"[PRIVATE GAME STATE — NEVER MENTION SCORES OR RULES ALOUD]\n{outcome.private_note}",
        )

    async def tts_node(
        self,
        text: AsyncIterable[str],
        model_settings: ModelSettings,
    ) -> AsyncIterable[rtc.AudioFrame]:
        """
        Sentence-buffered outbound pipeline:
          - Dynamically switches Sarvam TTS `target_language_code` (`en-IN` vs `hi-IN`) so English
            digits are NEVER spoken in Hindi.
          - Detects clue drops (`HIDDEN -> CLUE_DROPPED`).
          - Runs `guard.py` sentence validation in `rules_judge` mode (and secret-leak check in both modes).
          - Never overwrites `turn.npc_raw` during opening lines or silence nudges.
        """
        capture_turn = not self._suppress_turn_capture
        turn = self._current_turn if capture_turn else None
        assembled: List[str] = []
        first_sentence_logged = False

        async def _guarded_sentences() -> AsyncIterable[str]:
            nonlocal first_sentence_logged
            buf = ""
            async for chunk in text:
                if not chunk:
                    continue
                buf += chunk
                parts = SENTENCE_SPLIT_RE.split(buf)
                if len(parts) > 1:
                    for raw_sent in parts[:-1]:
                        safe = await self._process_outbound_sentence(raw_sent, turn)
                        if safe:
                            self._set_tts_lang_for_text(safe)
                            if not first_sentence_logged and turn is not None and self._last_turn_end_mono > 0:
                                turn.first_sentence_ms = int(
                                    round((time.perf_counter() - self._last_turn_end_mono) * 1000)
                                )
                                first_sentence_logged = True
                            assembled.append(safe)
                            yield safe + " "
                    buf = parts[-1]

            tail = buf.strip()
            if tail:
                safe = await self._process_outbound_sentence(tail, turn)
                if safe:
                    self._set_tts_lang_for_text(safe)
                    if not first_sentence_logged and turn is not None and self._last_turn_end_mono > 0:
                        turn.first_sentence_ms = int(
                            round((time.perf_counter() - self._last_turn_end_mono) * 1000)
                        )
                        first_sentence_logged = True
                    assembled.append(safe)
                    yield safe

            if turn is not None and assembled:
                turn.npc_raw = " ".join(assembled).strip()
                self.tracer.llm_reply(
                    turn_index=turn.turn_index,
                    npc_raw=turn.npc_raw,
                    first_sentence_ms=turn.first_sentence_ms,
                    clue_dropped=self._turn_clue_dropped_now,
                    rewrites=self._turn_guard_rewrites,
                )
                self._track_bg(
                    self._finalize_turn_bg(turn),
                    f"thought-turn-{turn.turn_index}",
                )

        async for frame in Agent.default.tts_node(self, _guarded_sentences(), model_settings):
            yield frame

    async def _process_outbound_sentence(self, sentence: str, turn: Optional[TurnRecord]) -> str:
        s = sentence.strip()
        if not s:
            return ""

        if self._suppress_turn_capture:
            return s

        tidx = turn.turn_index if turn else len(self.call_session.turns)

        # In `rules_judge` mode, run full numeric/deal/secret guard; in `llm_tools` mode,
        # tool calls enforce deal bounds cleanly so we only block unopened secret keyword leaks.
        if self.call_session.engine_mode == "rules_judge":
            def _on_blocked(orig: str, reason: str, bad_val: Optional[str], safe_txt: str) -> None:
                self._turn_guard_rewrites += 1
                self.tracer.guard_rewrite(
                    turn_index=tidx,
                    original=orig,
                    rewritten=safe_txt,
                    reason=reason,
                    bad_value=bad_val,
                )

            safe, _rewritten = await guard_and_maybe_rewrite(
                s,
                scenario=self.scenario,
                current_offer=self.call_session.current_offer,
                limit=self.call_session.limit,
                user_extracted_amounts=turn.extracted_amounts if turn else (),
                secret_open=(self.call_session.secret_state == "OPEN"),
                rewrite_fn=self.thought_svc.rewrite_over_limit_sentence,
                on_blocked=_on_blocked,
            )
        else:
            safe = s

        if sentence_contains_clue(safe, self.scenario):
            if self.call_session.mark_clue_dropped():
                self._clue_dropped_on_prev_npc_turn = True
                self._turn_clue_dropped_now = True
                logger.info("Clue dropped on turn %d", len(self.call_session.turns))
        return safe

    async def _finalize_turn_bg(self, turn: TurnRecord) -> None:
        t0 = time.perf_counter()
        await asyncio.gather(
            self.thought_svc.generate_thought(self.call_session, self.scenario, turn),
            self.thought_svc.romanize_npc_turn(turn),
            return_exceptions=True,
        )
        thought_ms = int(round((time.perf_counter() - t0) * 1000))
        self.tracer.thought(
            turn_index=turn.turn_index,
            thought_raw=turn.thought_raw,
            user_roman=turn.user_roman or turn.user_raw,
            npc_roman=turn.npc_roman,
            latency_ms=thought_ms,
        )
        self.telemetry.capture_turn_logged(self.call_session, turn)

    async def end_call_flow(self, reason: str) -> None:
        async with self._end_lock:
            if self._ended:
                return
            self._ended = True

        if self.timers:
            duration_s = self.timers.elapsed_seconds()
            self.timers.cancel_all()
        else:
            duration_s = 0

        self.call_session.phase = "ENDED"
        self.call_session.ended_at = utc_now_iso()
        self.call_session.status = "ended"

        # Await brief background thought tasks up to 1.2s BEFORE computing wait_faces if in llm_tools mode
        if self.call_session.engine_mode == "llm_tools" and self._pending_bg_tasks:
            await asyncio.wait(list(self._pending_bg_tasks), timeout=1.2)

        result = resolve_call_result(
            self.call_session,
            self.scenario,
            duration_seconds=duration_s,
            min_debrief_seconds=self.settings.call.min_debrief_seconds,
            end_reason=reason,
        )
        self.tracer.call_end(self.call_session, result, reason=reason)

        try:
            self.store.save(self.call_session, self.settings)
        except Exception as exc:
            logger.error("Failed saving ended session %s: %s", self.call_session.session_id, exc)

        await _send_rpc(
            self.ctx.room,
            "call_ended",
            {
                "outcome": result["outcome"],
                "color": result["color"],
                "headline": result["headline"],
                "durationSec": duration_s,
                "debriefEligible": result["debrief_eligible"],
                "minDebriefSec": self.settings.call.min_debrief_seconds,
                "waitFaces": result["wait_faces"],
            },
        )

        try:
            if result["debrief_eligible"]:
                if self._pending_bg_tasks:
                    await asyncio.wait(list(self._pending_bg_tasks), timeout=LAST_THOUGHT_AWAIT_CAP_S)

                debrief_t0 = time.perf_counter()
                debrief_trace: Dict[str, Any] = {}
                debrief, fallback_used = await generate_debrief(
                    self.call_session,
                    self.scenario,
                    self.settings,
                    transliterate_fn=self.thought_svc.transliterate_to_roman,
                    trace_out=debrief_trace,
                )
                debrief_ms = int(round((time.perf_counter() - debrief_t0) * 1000))
                self.call_session.debrief_fallback_used = fallback_used
                if debrief is not None:
                    self.call_session.debrief = debrief
                    self.call_session.status = "debrief_ready"
                    self.store.save(self.call_session, self.settings)
                    self.tracer.debrief(
                        latency_ms=debrief_ms,
                        status="debrief_ready",
                        fallback_used=fallback_used,
                        prompt_input=str(debrief_trace.get("prompt_input", "")),
                        raw_output=debrief_trace.get("raw_output", {}),
                        validated_output=debrief,
                    )
                    await _send_rpc(
                        self.ctx.room,
                        "debrief_ready",
                        {
                            "moments": debrief["moments"],
                            "nextTimeTrick": debrief["next_time_trick"],
                        },
                    )
                else:
                    self.call_session.status = "debrief_failed"
                    self.store.save(self.call_session, self.settings)
                    self.tracer.debrief(
                        latency_ms=debrief_ms,
                        status="debrief_failed",
                        fallback_used=fallback_used,
                        prompt_input=str(debrief_trace.get("prompt_input", "")),
                        raw_output=debrief_trace.get("raw_output", {}),
                        validated_output=None,
                    )
                    await _send_rpc(self.ctx.room, "debrief_failed", {})
            else:
                self.store.save(self.call_session, self.settings)
        finally:
            self.telemetry.capture_call_completed(self.call_session)
            self.telemetry.flush()


async def entrypoint(ctx: JobContext) -> None:
    _load_env()
    await ctx.connect()

    settings = load_settings()
    meta = _parse_call_metadata(ctx)
    scenario = load_scenario(meta["scenario_id"])
    engine_mode = os.environ.get("ENGINE_MODE", settings.engine.mode).strip().lower()
    if engine_mode not in ("llm_tools", "rules_judge"):
        engine_mode = "llm_tools"

    call_session = CallSession.create(
        session_id=meta["session_id"],
        scenario=scenario,
        character=meta["character"],
        distinct_id=meta["distinct_id"],
        engine_mode=engine_mode,
    )

    judge = GeminiJudge(settings) if engine_mode == "rules_judge" else None
    thought_svc = ThoughtAndTranslitService(settings)
    store = SessionStore()
    telemetry = TelemetryClient()
    tracer = DevTracer(session_id=call_session.session_id, log_dir=store.log_dir)

    stt = sarvam.STTRealtime(
        model=settings.stt.model,
        language=settings.stt.language,
        mode=settings.stt.mode,
        stream_type=settings.stt.stream_type,
        sample_rate=16000,
        endpointing="vad",
        vad_min_silence_ms=settings.silence.vad_min_silence_ms,
        vad_min_speech_ms=80,
        vad_sot_threshold=0.5,
    )
    # Default to `en-IN` so English numbers are pronounced in Indian English;
    # dynamically switches to `hi-IN` only when Devanagari Hindi is spoken.
    tts = sarvam.TTS(
        model=settings.voices.model,
        speaker=settings.voices.speaker_for(scenario.id),
        target_language_code="en-IN",
        speech_sample_rate=24000,
        output_audio_codec="linear16",
        min_buffer_size=30,
    )
    llm = lk_openai.responses.LLM(
        model=settings.character.model,
        reasoning={"effort": settings.character.effort},
        store=False,
    )

    session = AgentSession(
        stt=stt,
        llm=llm,
        tts=tts,
        vad=None,
        user_away_timeout=None,
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"mode": "fixed", "min_delay": 0.25, "max_delay": 2.0},
            "interruption": {"mode": "vad", "min_words": 2},
            "preemptive_generation": {"enabled": False},
        },
    )

    agent = CallbackVoiceAgent(
        ctx=ctx,
        call_session=call_session,
        scenario=scenario,
        settings=settings,
        tts_plugin=tts,
        judge=judge,
        thought_svc=thought_svc,
        store=store,
        telemetry=telemetry,
        tracer=tracer,
    )

    async def _say_line(line: str, allow_interruptions: bool) -> None:
        if not agent._ended:
            await agent.say_system_line(line, allow_interruptions=allow_interruptions)

    async def _send_no_sound(active: bool) -> None:
        await _send_rpc(ctx.room, "no_sound", {"active": active})

    async def _on_silence_nudge(strike: int) -> None:
        if agent._ended or agent._pending_end_reason is not None:
            return
        agent._suppress_turn_capture = True
        try:
            if strike == 1:
                prompt = (
                    "The caller has been silent for about 10 seconds. Say ONE short, natural, context-aware "
                    "check-in sentence in character (match the language used so far, do NOT use their name, "
                    "do NOT repeat stock phrases)."
                )
            else:
                prompt = (
                    "The caller is still silent after your first check-in. Say ONE short, natural sentence "
                    "noting you may have to drop soon if they are busy, and ask if they are still on the line."
                )
            await session.generate_reply(instructions=prompt, tool_choice="none", allow_interruptions=True)
        except Exception:
            fallback = scenario.fixed_lines["go_quiet"] if strike == 1 else scenario.fixed_lines["two_min_left"]
            await agent.say_system_line(fallback, allow_interruptions=True)
        finally:
            agent._suppress_turn_capture = False

    async def _on_silence_hangup() -> None:
        if agent._ended:
            return
        await agent.say_system_line(scenario.fixed_lines["time_up"], allow_interruptions=False)
        await agent.end_call_flow("no_response")

    async def _on_time_up() -> None:
        if not agent._ended:
            await agent.say_system_line(scenario.fixed_lines["time_up"], allow_interruptions=False)
            await agent.end_call_flow("time_up")

    async def _on_disconnect_timeout() -> None:
        await agent.end_call_flow("disconnected")

    timers = CallTimers(
        session=call_session,
        scenario=scenario,
        settings=settings,
        say_fn=_say_line,
        send_no_sound_fn=_send_no_sound,
        on_time_up=_on_time_up,
        on_disconnect_timeout=_on_disconnect_timeout,
        on_silence_nudge=_on_silence_nudge,
        on_silence_hangup=_on_silence_hangup,
        on_timer_event=tracer.timer_event,
    )
    agent.timers = timers

    @ctx.room.local_participant.register_rpc_method("end_call")
    async def _handle_end_call(_data: Any) -> str:
        timers.mark_ending()
        asyncio.create_task(agent.end_call_flow("player_ended"), name="rpc-end-call")
        return json.dumps({"ok": True})

    @session.on("user_state_changed")
    def _on_user_state(ev: Any) -> None:
        new_state = str(getattr(ev, "new_state", ""))
        if new_state == "speaking":
            agent._user_speech_started_mono = time.monotonic()
            agent._agent_was_speaking_on_user_start = agent._agent_speaking
            asyncio.create_task(timers.on_user_started_speaking())

    @session.on("agent_state_changed")
    def _on_agent_state(ev: Any) -> None:
        new_state = str(getattr(ev, "new_state", ""))
        agent._agent_speaking = new_state == "speaking"
        if new_state == "speaking" and agent._last_turn_end_mono > 0 and agent._current_turn is not None:
            e2e_ms = int(round((time.perf_counter() - agent._last_turn_end_mono) * 1000))
            agent._current_turn.turn_e2e_ms = e2e_ms
            tracer.tts_speak(
                turn_index=agent._current_turn.turn_index,
                speaker=settings.voices.speaker_for(scenario.id),
                turn_e2e_ms=e2e_ms,
                lang=agent._current_tts_lang,
            )
            agent._last_turn_end_mono = 0.0
        elif new_state == "listening":
            if agent._pending_end_reason is not None:
                agent._farewell_finished_ev.set()
            else:
                timers.on_agent_listening()

    @ctx.room.on("participant_disconnected")
    def _on_participant_disconnected(_p: Any) -> None:
        timers.on_participant_disconnected()

    @ctx.room.on("participant_connected")
    def _on_participant_connected(_p: Any) -> None:
        timers.on_participant_reconnected()

    @session.on("close")
    def _on_session_close(_ev: Any) -> None:
        if not agent._ended:
            asyncio.create_task(agent.end_call_flow("disconnected"))

    await session.start(agent=agent, room=ctx.room)


def main() -> None:
    _load_env()
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    if os.environ.get("DISABLE_DEBRIEF_HTTP", "").lower() not in ("1", "true"):
        try:
            start_internal_server()
        except OSError as exc:
            logger.warning("Private debrief HTTP server could not bind (continuing): %s", exc)

    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name=os.environ.get("LIVEKIT_AGENT_NAME", "callback-agent"),
        )
    )


if __name__ == "__main__":
    main()
