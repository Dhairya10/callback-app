from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, AsyncIterable, Dict, List, Optional

from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import Agent, AgentSession, JobContext, ModelSettings, RunContext, WorkerOptions, cli, function_tool
from livekit.agents.llm import StopResponse
from ulid import ULID

from .config import (
    BUILT_IN_IDS,
    CharacterSheet,
    PlayerProfile,
    Settings,
    build_character_system_prompt,
    custom_character_sheet,
    load_character,
    load_settings,
)
from .creator import run_creator_call
from .debrief import finalize_debrief, select_moments
from .evaluation import build_wait_faces, judge_outcome
from .guard import has_devanagari
from .rtc_utils import (
    Voice,
    build_llm,
    build_stt,
    hold_first_sentence,
    message_text,
    parse_metadata,
    send_rpc,
    stop_listening,
    wait_for_player_audio,
)
from .sealing import open_sheet
from .session import CallSession, ReplySegment, TurnRecord, compute_call_state, utc_now_iso
from .store import SessionStore, is_valid_session_id, start_internal_server
from .telemetry import TelemetryClient
from .thought import ThoughtAndTranslitService
from .timers import CallTimers
from .trace import DevTracer

logger = logging.getLogger("callback.main")

LAST_THOUGHT_WAIT_S = 2.5
GOODBYE_WAIT_S = 12.0


def _load_env() -> None:
    root = Path(__file__).resolve().parent.parent
    for candidate in (root / "agent" / ".env", root / ".env", root / "scripts" / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)


def read_call_metadata(ctx: JobContext) -> Dict[str, Any]:
    """What `web` sent with the dispatch, server to server. The browser never sees it."""
    meta = parse_metadata(getattr(getattr(ctx, "job", None), "metadata", None))
    if not is_valid_session_id(str(meta.get("session_id") or "")):
        meta["session_id"] = f"sess_{ULID()}"
    meta["mode"] = "create" if meta.get("mode") == "create" else "call"
    meta["distinct_id"] = str(meta.get("distinct_id") or meta["session_id"])
    return meta


def sheet_from_metadata(meta: Dict[str, Any]) -> CharacterSheet:
    character_id = str(meta.get("character_id") or os.environ.get("PROBE_CHARACTER") or "meera").lower()
    if character_id in BUILT_IN_IDS:
        return load_character(character_id)
    custom = meta.get("custom_character")
    if isinstance(custom, dict):
        return custom_character_sheet(custom, open_sheet(custom.get("sealedSheet")))
    logger.warning("Unknown character %r, using Meera", character_id)
    return load_character("meera")


def private_note(session: CallSession, turn: TurnRecord) -> str:
    """
    Decided before they speak: may they say yes in this reply? Only earlier replies count, and if the
    check on the last one isn't back yet, the answer is "not yet".
    """
    earlier = [t for t in session.turns if t.turn_index < turn.turn_index]
    st = compute_call_state(earlier)
    ready = session.eval_ready_for_next_reply(turn)
    turn.yes_allowed = ready and st.yes_allowed

    lines: List[str] = []
    if turn.yes_allowed:
        lines.append(
            "You may agree now, if they ask for something specific that you can really give, unless what they just "
            f"said hurts you. The most you can agree to: {session.sheet.authority_ceiling}"
        )
        if st.main_ask:
            lines.append(f"What they want: {st.main_ask}.")
        lines.append("Say exactly what you agree to, with the number, day or time. Never agree to more than you can.")
    else:
        missing = st.missing_for_yes()
        lines.append(
            "You can't agree yet" + (f", because {'; '.join(missing)}." if missing else ".")
            + " Don't promise it or say it's decided."
        )
        if st.hurt_count < 2:
            if not st.pushed_back and len(earlier) >= 1:
                lines.append("Push back now, in your own way.")
            elif st.pushed_back and not st.brush_off_tried:
                lines.append("Try your polite brush-off soon, in your own words.")
    if st.agreed:
        lines.append(f"You have already agreed to this: {st.agreed}. Stick to it, and wrap up when it feels done.")
    if st.hurt_count >= 2:
        lines.append("They have hurt you more than once. Say a clear no, say bye, and use `end_call`.")
    elif st.hurt_count == 1:
        lines.append("They have already hurt you once. If they do it again, say a clear no and wrap up.")
    if session.wrap_up_due:
        lines.append("This call has gone on for a long time. Wrap it up naturally in the next reply or two.")
    lines.append(
        "They are speaking Hindi or a mix. Answer the same way."
        if has_devanagari(turn.user_raw)
        else "They just spoke English. Answer in Indian English."
    )
    return "[PRIVATE NOTE FOR THIS REPLY. NEVER MENTION IT.]\n" + "\n".join(f"- {x}" for x in lines)


class CallbackVoiceAgent(Agent):
    """The person on the phone. `end_call` is the only tool they have."""

    def __init__(
        self,
        *,
        ctx: JobContext,
        call: CallSession,
        settings: Settings,
        voice: Voice,
        thoughts: ThoughtAndTranslitService,
        store: SessionStore,
        telemetry: TelemetryClient,
        tracer: DevTracer,
    ) -> None:
        super().__init__(instructions=build_character_system_prompt(call.sheet, call.player))
        self.ctx = ctx
        self.call = call
        self.settings = settings
        self.voice = voice
        self.thoughts = thoughts
        self.store = store
        self.telemetry = telemetry
        self.tracer = tracer
        self.timers: Optional[CallTimers] = None

        self._tasks: set[asyncio.Task[Any]] = set()
        self._thought_tasks: set[asyncio.Task[Any]] = set()
        self._ending = False  # somebody is saying goodbye
        self._ended = False
        self._goodbye_heard = asyncio.Event()

        # The turn the character is answering. None while they say the opening or a check-in.
        self.replying_to: Optional[TurnRecord] = None
        self._connect_started = time.monotonic()
        self._turn_ended_at = 0.0
        self._quiet_since: Optional[float] = None
        self._silence_before = 0.0

    def spawn(self, coro: Any, name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # -- pick up -------------------------------------------------------------

    async def on_enter(self) -> None:
        if not await wait_for_player_audio(self.ctx.room):
            logger.info("The player never turned their mic on")
            await self.finish_call("disconnected")
            return
        wait_ms = int((time.monotonic() - self._connect_started) * 1000)
        self.telemetry.capture_call_started(self.call, connect_wait_ms=wait_ms)
        self.tracer.call_start(self.call, self.settings, speaker=self.voice.speaker, connect_wait_ms=wait_ms)
        await send_rpc(self.ctx.room, "call_started", {"startedAtMs": int(time.time() * 1000)})
        if self._ended:
            return
        if self.timers:
            self.timers.start_call_clock()
        await self.say_line(self.call.sheet.opening_for(self.call.player))

    async def say_line(self, line: str, allow_interruptions: bool = True) -> None:
        """A fixed line that isn't a reply: the opening, a check-in, the last goodbye."""
        self.replying_to = None
        await self.session.say(line, allow_interruptions=allow_interruptions)

    # -- before each reply ---------------------------------------------------

    def on_player_started_speaking(self) -> None:
        if self._quiet_since is not None:
            self._silence_before = max(self._silence_before, time.monotonic() - self._quiet_since)
            self._quiet_since = None

    async def on_user_turn_completed(self, turn_ctx: Any, new_message: Any) -> None:
        if self._ending or self._ended:
            raise StopResponse()
        said = message_text(new_message)
        if not said:
            raise StopResponse()
        self._turn_ended_at = time.perf_counter()
        if self.timers:
            self.timers.cancel_silence_timers()

        # LiveKit has already stopped any reply they talked over, so what they heard is known here.
        turn = self.call.add_player_text(said, silence_before_s=self._silence_before)
        self._silence_before = 0.0
        self.replying_to = turn
        turn.turn_e2e_ms = turn.first_sentence_ms = None
        self.tracer.stt(turn.turn_index, turn.user_raw, turn.silence_before_s)
        self.spawn(self.thoughts.romanize_user_turn(turn), f"roman-{turn.turn_index}")

        note = private_note(self.call, turn)
        state = compute_call_state([t for t in self.call.turns if t.turn_index < turn.turn_index])
        self.tracer.state(turn.turn_index, state, turn.yes_allowed, note)
        turn_ctx.add_message(role="system", content=note)

    # -- the reply -----------------------------------------------------------

    async def tts_node(self, text: AsyncIterable[str], model_settings: ModelSettings) -> AsyncIterable[rtc.AudioFrame]:
        turn = self.replying_to
        first, everything = await hold_first_sentence(text)
        if not first.strip():
            return
        self.voice.match_language(first)
        segment = ReplySegment()
        if turn is not None:
            turn.segments.append(segment)
            if turn.first_sentence_ms is None and self._turn_ended_at:
                turn.first_sentence_ms = int((time.perf_counter() - self._turn_ended_at) * 1000)

        async def watched() -> AsyncIterable[str]:
            async for chunk in everything:
                segment.generated += chunk
                yield chunk
            if turn is not None:
                # The whole reply is written, though they are still speaking. Start thinking now, so
                # the answer is ready before the player's next turn.
                self.tracer.llm_reply(turn.turn_index, turn.npc_raw, turn.first_sentence_ms)
                self._start_thought(turn)

        async for frame in Agent.default.tts_node(self, watched(), model_settings):
            yield frame

    def on_reply_heard(self, text: str, interrupted: bool) -> None:
        """LiveKit tells us what was actually played. That is what counts from here on."""
        turn = self.call.add_heard_reply(text)
        if self._ending:
            self._goodbye_heard.set()
        if turn is None:
            return
        if interrupted:
            self.tracer.llm_reply(turn.turn_index, turn.npc_raw, turn.first_sentence_ms, interrupted=True)
        if interrupted or turn.eval_status == "none":
            self._start_thought(turn)

    def _start_thought(self, turn: TurnRecord) -> None:
        task = self.spawn(self._think(turn), f"thought-{turn.turn_index}")
        self._thought_tasks.add(task)
        task.add_done_callback(self._thought_tasks.discard)

    async def _think(self, turn: TurnRecord) -> None:
        turn.held_silence = turn.silence_before_s >= self.settings.silence.held_silence and self._pushed_before(turn)
        t0 = time.perf_counter()
        if not await self.thoughts.evaluate_turn(self.call, turn):
            return  # replaced by a newer run
        turn.thought_ms = int((time.perf_counter() - t0) * 1000)
        turn.npc_roman = await self.thoughts.transliterate_to_roman(turn.npc_raw)
        self.tracer.thought(turn, compute_call_state(self.call.turns))
        if turn.eval is not None and not self._ended:
            await send_rpc(self.ctx.room, "face_updated", {"turnIndex": turn.turn_index, "face": turn.eval.mood})
        self.telemetry.capture_turn_logged(self.call, turn)

    def _pushed_before(self, turn: TurnRecord) -> bool:
        prev = next((t for t in reversed(self.call.turns) if t.turn_index < turn.turn_index), None)
        return bool(prev and prev.eval and (prev.eval.pushed_back or prev.eval.brush_off))

    # -- goodbye -------------------------------------------------------------

    @function_tool(
        name="end_call",
        description=(
            "Hang up. Use it in the same reply as your short goodbye, once the conversation is really over: you "
            "agreed and confirmed it, you gave a clear no, they accepted your brush-off, they said bye, it is going "
            "in circles, or they are abusive."
        ),
    )
    async def tool_end_call(self, context: RunContext) -> Optional[str]:
        turn = self.replying_to
        try:
            context.disallow_interruptions()
        except RuntimeError:
            # The player talked over the goodbye, so the call isn't over. Hear them out.
            self.tracer.tool_call(turn.turn_index if turn else None, "end_call", accepted=False)
            return None
        self._ending = True
        if self.timers:
            self.timers.mark_ending()
        self.tracer.tool_call(turn.turn_index if turn else None, "end_call")

        await context.wait_for_playout()
        if turn is not None and turn.npc_raw:
            self.spawn(self.finish_call("character_ended"), "finish-call")
            return None

        # Nothing was said with it. Let them say goodbye first.
        self._goodbye_heard.clear()

        async def after_goodbye() -> None:
            try:
                await asyncio.wait_for(self._goodbye_heard.wait(), timeout=GOODBYE_WAIT_S)
            except asyncio.TimeoutError:
                pass
            await self.finish_call("character_ended")

        self.spawn(after_goodbye(), "finish-after-goodbye")
        return "Say one short, natural goodbye now. Nothing else."

    # -- after the call ------------------------------------------------------

    async def finish_call(self, reason: str) -> None:
        if self._ended:
            return
        self._ended = True
        self._ending = True
        call = self.call
        call.duration_seconds = self.timers.elapsed_seconds() if self.timers else 0
        if self.timers:
            self.timers.cancel_all()
        call.ended = True
        call.ended_at = utc_now_iso()
        call.end_reason = reason
        call.status = "ended"
        stop_listening(self.session)
        # Writing the result takes a few seconds, so tell the screen the call is over right away.
        self.spawn(send_rpc(self.ctx.room, "call_ending", {"durationSec": call.duration_seconds}), "call-ending")
        if reason != "character_ended":
            try:
                # Stop mid-word, and wait until we know how much of it was heard.
                await asyncio.wait_for(self.session.interrupt(force=True), timeout=2.0)
            except Exception as exc:
                logger.debug("Nothing to interrupt: %s", exc)
        else:
            call.settle_last_reply()

        try:
            await self._show_results(reason)
        finally:
            self.telemetry.capture_call_completed(call)
            self.telemetry.flush()

    def _save(self) -> None:
        try:
            self.store.save(self.call, self.settings)
        except Exception as exc:
            logger.error("Could not save %s: %s", self.call.session_id, exc)

    async def _show_results(self, reason: str) -> None:
        call = self.call
        to_roman = self.thoughts.transliterate_to_roman
        t0 = time.perf_counter()
        trace: Dict[str, Any] = {}

        async def debrief_draft() -> Any:
            if not call.player_spoke:
                return None, False
            pending = list(self._thought_tasks)
            if pending:
                await asyncio.wait(pending, timeout=LAST_THOUGHT_WAIT_S)
            return await select_moments(call, self.settings, trace_out=trace)

        draft_task = self.spawn(debrief_draft(), "debrief")
        result, call.outcome_fallback_used = await judge_outcome(call, self.settings, transliterate_fn=to_roman)
        outcome_ms = int((time.perf_counter() - t0) * 1000)
        eligible = result["outcome"] != "too_little"
        call.outcome = result["outcome"]
        call.result_payload = {**result, "debrief_eligible": eligible, "wait_faces": build_wait_faces(call)}
        self._save()
        self.tracer.call_end(call, reason, outcome_ms)
        await send_rpc(
            self.ctx.room,
            "call_ended",
            {
                "outcome": result["outcome"],
                "color": result["color"],
                "headline": result["headline"],
                "durationSec": call.duration_seconds,
                "debriefEligible": eligible,
                "waitFaces": call.result_payload["wait_faces"],
            },
        )
        if not eligible:
            draft_task.cancel()
            return

        draft: Optional[Dict[str, Any]] = None
        try:
            draft, call.debrief_fallback_used = await draft_task
            if draft is not None:
                call.debrief = await finalize_debrief(call, draft, result["outcome"], to_roman)
        except Exception:
            logger.exception("Debrief failed")
        call.status = "debrief_ready" if call.debrief else "debrief_failed"
        self._save()
        self.tracer.debrief(
            latency_ms=int((time.perf_counter() - t0) * 1000),
            status=call.status,
            fallback_used=call.debrief_fallback_used,
            prompt_input=str(trace.get("prompt_input", "")),
            raw_output=trace.get("raw_output") or {},
            validated_output=call.debrief,
        )
        if call.debrief:
            await send_rpc(
                self.ctx.room,
                "debrief_ready",
                {"moments": call.debrief["moments"], "nextTimeTrick": call.debrief["next_time_trick"]},
            )
        else:
            await send_rpc(self.ctx.room, "debrief_failed", {})


async def run_rehearsal_call(ctx: JobContext, settings: Settings, meta: Dict[str, Any]) -> None:
    sheet = sheet_from_metadata(meta)
    player = PlayerProfile.from_raw(meta.get("player_name"), meta.get("player_gender"))
    call = CallSession(session_id=meta["session_id"], sheet=sheet, player=player, distinct_id=meta["distinct_id"])
    voice = Voice(settings, settings.voices.speaker_for(sheet))
    thoughts = ThoughtAndTranslitService(settings)
    if sheet.id == "meera":
        thoughts.name_fixes = {"Mira": "Meera", "mira": "Meera"}  # how Sarvam spells मीरा
    store = SessionStore()
    tracer = DevTracer(session_id=call.session_id, log_dir=store.log_dir)

    agent = CallbackVoiceAgent(
        ctx=ctx,
        call=call,
        settings=settings,
        voice=voice,
        thoughts=thoughts,
        store=store,
        telemetry=TelemetryClient(),
        tracer=tracer,
    )
    session = AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=voice.tts,
        vad=None,
        user_away_timeout=None,
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"mode": "fixed", "min_delay": 0.25, "max_delay": 2.0},
            "interruption": {"mode": "vad", "min_words": 2},
            "preemptive_generation": {"enabled": False},
        },
    )

    async def _no_sound(active: bool) -> None:
        await send_rpc(ctx.room, "no_sound", {"active": active})

    async def _mic_check() -> None:
        await agent.say_line(sheet.lines["no_sound"])

    async def _silence_step(step: int) -> None:
        if agent._ending:
            return
        agent.replying_to = None
        ask = (
            "The caller has gone quiet for about ten seconds. Say one short, natural check-in, in character and in "
            "the language of the call. Don't use their name. Don't agree to anything."
            if step == 1
            else "The caller is still quiet. Say one short, natural sentence: you may have to go soon, and are they "
            "still there? Don't agree to anything."
        )
        try:
            await session.generate_reply(instructions=ask, tool_choice="none", allow_interruptions=True)
        except Exception:
            await agent.say_line(sheet.lines["check_in" if step == 1 else "second_check"])

    async def _silence_goodbye() -> None:
        async def go() -> None:
            await agent.say_line(sheet.lines["goodbye"], allow_interruptions=False)
            await agent.finish_call("no_response")

        if not agent._ending:
            agent._ending = True
            agent.spawn(go(), "silence-goodbye")

    async def _connection_lost() -> None:
        agent.spawn(agent.finish_call("disconnected"), "finish-disconnected")

    timers = CallTimers(
        call,
        settings,
        send_no_sound_fn=_no_sound,
        on_mic_check=_mic_check,
        on_silence_step=_silence_step,
        on_silence_goodbye=_silence_goodbye,
        on_disconnect_timeout=_connection_lost,
        on_timer_event=tracer.timer_event,
    )
    agent.timers = timers

    @ctx.room.local_participant.register_rpc_method("end_call")
    async def _on_end(_data: Any) -> str:
        agent.spawn(agent.finish_call("player_ended"), "finish-player-ended")
        return json.dumps({"ok": True})

    @session.on("user_state_changed")
    def _on_user_state(ev: Any) -> None:
        if str(getattr(ev, "new_state", "")) == "speaking":
            agent.on_player_started_speaking()
            agent.spawn(timers.on_user_started_speaking(), "player-speaking")

    @session.on("agent_state_changed")
    def _on_agent_state(ev: Any) -> None:
        state = str(getattr(ev, "new_state", ""))
        turn = agent.replying_to
        if state == "speaking" and turn is not None and turn.turn_e2e_ms is None and agent._turn_ended_at:
            turn.turn_e2e_ms = int((time.perf_counter() - agent._turn_ended_at) * 1000)
            tracer.tts_speak(turn.turn_index, voice.speaker, turn.turn_e2e_ms, voice.lang)
        elif state == "listening":
            if agent._quiet_since is None:
                agent._quiet_since = time.monotonic()
            timers.on_agent_listening()

    @session.on("conversation_item_added")
    def _on_item(ev: Any) -> None:
        item = getattr(ev, "item", None)
        if getattr(item, "role", None) == "assistant":
            agent.on_reply_heard(message_text(item), bool(getattr(item, "interrupted", False)))

    @ctx.room.on("participant_disconnected")
    def _on_left(_p: Any) -> None:
        timers.on_participant_disconnected()

    @ctx.room.on("participant_connected")
    def _on_back(_p: Any) -> None:
        timers.on_participant_reconnected()

    @session.on("close")
    def _on_close(_ev: Any) -> None:
        if not agent._ended:
            agent.spawn(agent.finish_call("disconnected"), "finish-closed")

    await session.start(agent=agent, room=ctx.room)


async def entrypoint(ctx: JobContext) -> None:
    _load_env()
    await ctx.connect()
    settings = load_settings()
    meta = read_call_metadata(ctx)
    if meta["mode"] == "create":
        await run_creator_call(ctx, settings, meta)
    else:
        await run_rehearsal_call(ctx, settings, meta)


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
            logger.warning("The private server could not start (continuing): %s", exc)
    cli.run_app(
        WorkerOptions(entrypoint_fnc=entrypoint, agent_name=os.environ.get("LIVEKIT_AGENT_NAME", "callback-agent"))
    )


if __name__ == "__main__":
    main()
