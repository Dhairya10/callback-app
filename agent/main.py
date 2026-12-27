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
from livekit.agents import Agent, AgentSession, JobContext, ModelSettings, WorkerOptions, cli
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
from .guard import guard_and_maybe_rewrite, sentence_contains_clue
from .judge import GeminiJudge
from .rules import process_turn, resolve_call_result
from .session import CallSession, TurnRecord, utc_now_iso
from .store import SessionStore, is_valid_session_id, start_internal_server
from .telemetry import TelemetryClient
from .thought import ThoughtAndTranslitService
from .timers import CallTimers

logger = logging.getLogger("callback.main")

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.?!।])\s+")
MIC_PUBLISH_TIMEOUT_S = 45.0
LAST_THOUGHT_AWAIT_CAP_S = 2.5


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
    """LiveKit Agent implementing deterministic negotiation rules, sentence guard, and async thoughts."""

    def __init__(
        self,
        *,
        ctx: JobContext,
        call_session: CallSession,
        scenario: ScenarioConfig,
        settings: Settings,
        judge: GeminiJudge,
        thought_svc: ThoughtAndTranslitService,
        store: SessionStore,
        telemetry: TelemetryClient,
    ) -> None:
        self.ctx = ctx
        self.call_session = call_session
        self.scenario = scenario
        self.settings = settings
        self.judge = judge
        self.thought_svc = thought_svc
        self.store = store
        self.telemetry = telemetry

        self.timers: Optional[CallTimers] = None
        self._pending_bg_tasks: List[asyncio.Task[Any]] = []
        self._end_lock = asyncio.Lock()
        self._ended = False
        self._connect_started_mono = time.monotonic()
        self._user_speech_started_mono: Optional[float] = None
        self._last_turn_end_mono: float = 0.0
        self._agent_was_speaking_on_user_start: bool = False
        self._agent_speaking: bool = False
        self._current_turn: Optional[TurnRecord] = None
        self._clue_dropped_on_prev_npc_turn: bool = False

        instructions = build_character_system_prompt(
            scenario=scenario,
            player_character=call_session.character,
            secret_open=False,
        )
        super().__init__(instructions=instructions)

    def _track_bg(self, coro: Any, name: str) -> None:
        task = asyncio.create_task(coro, name=name)
        self._pending_bg_tasks.append(task)
        task.add_done_callback(lambda t: self._pending_bg_tasks.remove(t) if t in self._pending_bg_tasks else None)

    async def on_enter(self) -> None:
        has_audio = await _wait_for_player_audio(self.ctx.room, timeout_s=MIC_PUBLISH_TIMEOUT_S)
        if not has_audio:
            logger.info("Player never published mic within %ss; exiting job", MIC_PUBLISH_TIMEOUT_S)
            await self.end_call_flow("disconnected")
            return

        connect_wait_ms = int(round((time.monotonic() - self._connect_started_mono) * 1000))
        self.telemetry.capture_call_started(self.call_session, connect_wait_ms=connect_wait_ms)

        # Speak fixed opening line non-interruptibly, then start call clock & notify browser
        await self.session.say(self.scenario.fixed_lines["opens"], allow_interruptions=False)
        if self.timers:
            self.timers.start_call_clock()
            self.timers.on_agent_listening()
        await _send_rpc(self.ctx.room, "call_started", {"startedAtMs": int(time.time() * 1000)})

    async def on_user_turn_completed(self, turn_ctx: Any, new_message: Any) -> None:
        if self._ended:
            raise StopResponse()

        self._last_turn_end_mono = time.perf_counter()
        if self.timers:
            self.timers.cancel_silence_timers()

        user_raw = _extract_message_text(new_message)
        if not user_raw:
            raise StopResponse()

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

        # Step 1: Closing-turn short-circuit
        if self.call_session.phase == "CLOSING_FINAL_REPLY":
            process_turn(
                self.call_session,
                self.scenario,
                self.settings,
                user_raw=user_raw,
                judge_flags={},
                timing_flags=timing_flags,
            )
            asyncio.create_task(self.end_call_flow("deal"), name="end-call-deal")
            raise StopResponse()

        # Step 2: Sync judge classification (<=0.8s timeout)
        judge_eval = await self.judge.evaluate(self.call_session, self.scenario, user_raw)

        # Step 3: Deterministic state transition
        clue_just_before = self._clue_dropped_on_prev_npc_turn
        self._clue_dropped_on_prev_npc_turn = False
        outcome = process_turn(
            self.call_session,
            self.scenario,
            self.settings,
            user_raw=user_raw,
            judge_flags=judge_eval.flags,
            timing_flags=timing_flags,
            judge_latency_ms=judge_eval.latency_ms,
            clue_dropped_just_before=clue_just_before,
        )
        self._current_turn = outcome.turn

        # Kick off background user-line transliteration right away
        self._track_bg(self.thought_svc.romanize_user_turn(outcome.turn), f"roman-user-{outcome.turn.turn_index}")

        # Step 4: Forced scripted exit (abuse or patience == 0)
        if outcome.forced_exit and outcome.forced_line:
            outcome.turn.npc_raw = outcome.forced_line
            await self.session.say(outcome.forced_line, allow_interruptions=False)
            asyncio.create_task(
                self.end_call_flow(self.call_session.end_reason or "patience_zero"),
                name="end-call-forced",
            )
            raise StopResponse()

        # Step 5: Update system instructions if secret opened + inject fresh [PRIVATE GAME STATE]
        if self.call_session.secret_state == "OPEN":
            await self.update_instructions(
                build_character_system_prompt(
                    scenario=self.scenario,
                    player_character=self.call_session.character,
                    secret_open=True,
                )
            )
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
        Sentence-buffered outbound guard (Spec §4.3):
          - Detects clue lines (`HIDDEN -> CLUE_DROPPED`).
          - Blocks/rewrites any above-limit offer or unopened secret leak before TTS.
          - Spawns background 3-step thought + NPC romanization once full reply finishes.
        """
        turn = self._current_turn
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
                    if not first_sentence_logged and turn is not None and self._last_turn_end_mono > 0:
                        turn.first_sentence_ms = int(
                            round((time.perf_counter() - self._last_turn_end_mono) * 1000)
                        )
                        first_sentence_logged = True
                    assembled.append(safe)
                    yield safe

            # Assemble complete reply and kick off background thought + telemetry
            if turn is not None and assembled:
                turn.npc_raw = " ".join(assembled).strip()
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
        safe, _rewritten = await guard_and_maybe_rewrite(
            s,
            scenario=self.scenario,
            current_offer=self.call_session.current_offer,
            limit=self.call_session.limit,
            user_extracted_amounts=turn.extracted_amounts if turn else (),
            secret_open=(self.call_session.secret_state == "OPEN"),
            rewrite_fn=self.thought_svc.rewrite_over_limit_sentence,
        )
        if sentence_contains_clue(safe, self.scenario):
            if self.call_session.mark_clue_dropped():
                self._clue_dropped_on_prev_npc_turn = True
                logger.info("Clue dropped on turn %d", len(self.call_session.turns))
        return safe

    async def _finalize_turn_bg(self, turn: TurnRecord) -> None:
        await asyncio.gather(
            self.thought_svc.generate_thought(self.call_session, self.scenario, turn),
            self.thought_svc.romanize_npc_turn(turn),
            return_exceptions=True,
        )
        self.telemetry.capture_turn_logged(self.call_session, turn)

    async def end_call_flow(self, reason: str) -> None:
        """
        End-of-call -> Result -> WaitReact -> Debrief handoff (Spec §3.3):
          1. Stop timers & audio; compute deterministic result + wait_faces.
          2. Save `status: "ended"` atomically and send `call_ended` RPC (<100ms).
          3. If eligible (>=60s): await in-flight thought (<=2.5s), run GPT-6.3 Astra debrief,
             save `status: "debrief_ready"` / `"debrief_failed"`, send RPC.
          4. Flush PostHog telemetry.
        """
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

        result = resolve_call_result(
            self.call_session,
            self.scenario,
            duration_seconds=duration_s,
            min_debrief_seconds=self.settings.call.min_debrief_seconds,
            end_reason=reason,
        )

        # Save initial ended state immediately so HTTP fallback sees the session
        try:
            self.store.save(self.call_session, self.settings)
        except Exception as exc:
            logger.error("Failed saving ended session %s: %s", self.call_session.session_id, exc)

        # Send `call_ended` RPC to browser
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
                # Await any in-flight last-turn thought/romanization up to 2.5s
                if self._pending_bg_tasks:
                    await asyncio.wait(list(self._pending_bg_tasks), timeout=LAST_THOUGHT_AWAIT_CAP_S)

                debrief, fallback_used = await generate_debrief(
                    self.call_session,
                    self.scenario,
                    self.settings,
                    transliterate_fn=self.thought_svc.transliterate_to_roman,
                )
                self.call_session.debrief_fallback_used = fallback_used
                if debrief is not None:
                    self.call_session.debrief = debrief
                    self.call_session.status = "debrief_ready"
                    self.store.save(self.call_session, self.settings)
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
    call_session = CallSession.create(
        session_id=meta["session_id"],
        scenario=scenario,
        character=meta["character"],
        distinct_id=meta["distinct_id"],
    )

    judge = GeminiJudge(settings)
    thought_svc = ThoughtAndTranslitService(settings)
    store = SessionStore()
    telemetry = TelemetryClient()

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
    tts = sarvam.TTS(
        model=settings.voices.model,
        speaker=settings.voices.speaker_for(scenario.id),
        target_language_code="hi-IN",
        speech_sample_rate=24000,
        output_audio_codec="linear16",
        min_buffer_size=30,
    )
    # Direct OpenAI Responses API over persistent WebSocket (NEVER LiveKit Inference)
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
        judge=judge,
        thought_svc=thought_svc,
        store=store,
        telemetry=telemetry,
    )

    async def _say_line(line: str, allow_interruptions: bool) -> None:
        if not agent._ended:
            await session.say(line, allow_interruptions=allow_interruptions)

    async def _send_no_sound(active: bool) -> None:
        await _send_rpc(ctx.room, "no_sound", {"active": active})

    async def _on_time_up() -> None:
        if not agent._ended:
            await session.say(scenario.fixed_lines["time_up"], allow_interruptions=False)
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
    )
    agent.timers = timers

    # RPC handler: browser confirmed "End"
    @ctx.room.local_participant.register_rpc_method("end_call")
    async def _handle_end_call(_data: Any) -> str:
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
            agent._current_turn.turn_e2e_ms = int(round((time.perf_counter() - agent._last_turn_end_mono) * 1000))
            agent._last_turn_end_mono = 0.0
        elif new_state == "listening":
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

    # Start private `:8082` debrief HTTP reader ONCE in main supervisor process
    # (never inside entrypoint/prewarm; leaves `:8081` free for LiveKit's worker health server).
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
