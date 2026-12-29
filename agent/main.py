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
from livekit.agents.llm import ChatContext, StopResponse
from ulid import ULID

from .config import (
    BUILT_IN_IDS,
    CharacterSheet,
    PlayerProfile,
    Settings,
    build_character_system_prompt,
    custom_character_sheet,
    fixed_line,
    greeting_instructions,
    load_character,
    load_settings,
    pick_greeting,
    prompt,
)
from .creator import run_creator_call
from .debrief import build_debrief, build_result, read_call
from .rtc_utils import (
    NO_WORDS_AFTER_S,
    Voice,
    build_llm,
    build_stt,
    build_turn_taking,
    hold_first_sentence,
    log_mic,
    message_text,
    parse_metadata,
    send_rpc,
    stop_listening,
    wait_for_player_audio,
)
from .sealing import open_sheet
from .speech import speakable_reply
from .session import CallSession, ReplySegment, TurnRecord, utc_now_iso
from .store import SessionStore, is_valid_session_id, start_internal_server
from .telemetry import TelemetryClient
from .timers import CallTimers
from .trace import DevTracer
from .transliterate import Transliterator

logger = logging.getLogger("callback.main")

GOODBYE_WAIT_S = 12.0
GREETING_WAIT_S = 3.0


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


class CallbackVoiceAgent(Agent):
    """The person on the phone. `end_call` is the only tool they have."""

    def __init__(
        self,
        *,
        ctx: JobContext,
        call: CallSession,
        settings: Settings,
        voice: Voice,
        letters: Transliterator,
        store: SessionStore,
        telemetry: TelemetryClient,
        tracer: DevTracer,
    ) -> None:
        super().__init__(instructions=build_character_system_prompt(call.sheet, call.player))
        self.ctx = ctx
        self.call = call
        self.settings = settings
        self.voice = voice
        self.letters = letters
        self.store = store
        self.telemetry = telemetry
        self.tracer = tracer
        self.timers: Optional[CallTimers] = None

        self._tasks: set[asyncio.Task[Any]] = set()
        # Saying goodbye. Until `_ended`, the player can still say something, and then the call goes on.
        self._ending = False
        self._line_open = False  # the goodbye was said, and we wait a moment before hanging up
        self._said_over_goodbye = ""
        self._answering_goodbye: Optional[TurnRecord] = None  # what the player said after the goodbye
        self._ended = False
        self._goodbye_heard = asyncio.Event()
        self._saved = False
        self._nudged = False

        # The turn the character is answering. None while they say hello or a check-in.
        self.replying_to: Optional[TurnRecord] = None
        self._connect_started = time.monotonic()
        self._turn_ended_at = 0.0
        self._quiet_since: Optional[float] = None
        self._silence_before = 0.0
        self._quiet_before_line: Optional[float] = None  # the silence they broke themselves

    def spawn(self, coro: Any, name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # -- pick up -------------------------------------------------------------

    async def _write_greeting(self) -> str:
        """Their own hello, different on every call. Written while the phone is still ringing."""
        ctx = ChatContext.empty()
        ctx.add_message(role="system", content=str(self.instructions))
        ctx.add_message(role="user", content=greeting_instructions(self.call.player))
        try:
            reply = await asyncio.wait_for(self.session.llm.chat(chat_ctx=ctx).collect(), timeout=GREETING_WAIT_S)
            return pick_greeting(reply.text)
        except Exception as exc:
            logger.warning("No greeting in time: %s", exc or type(exc).__name__)
            return fixed_line("greeting_backup")

    async def on_enter(self) -> None:
        greeting = self.spawn(self._write_greeting(), "greeting")
        if not await wait_for_player_audio(self.ctx.room):
            logger.info("The player never turned their mic on")
            greeting.cancel()
            await self.finish_call("disconnected")
            return
        hello = await greeting  # the player hears ringing until this is ready
        wait_ms = int((time.monotonic() - self._connect_started) * 1000)
        self.telemetry.capture_call_started(self.call, connect_wait_ms=wait_ms)
        self.tracer.call_start(self.call, self.settings, speaker=self.voice.speaker, connect_wait_ms=wait_ms)
        await send_rpc(self.ctx.room, "call_started", {"startedAtMs": int(time.time() * 1000)})
        if self._ended:
            return
        if self.timers:
            self.timers.start_call_clock()
        await self.say_line(hello)

    async def say_line(self, line: str, allow_interruptions: bool = True) -> None:
        """A fixed line that isn't a reply: the hello, a check-in, the last goodbye."""
        self.replying_to = None
        await self.session.say(line, allow_interruptions=allow_interruptions)

    # -- the player's turn ---------------------------------------------------

    def on_player_started_speaking(self) -> None:
        if self._quiet_since is not None:
            self._silence_before = max(self._silence_before, time.monotonic() - self._quiet_since)
            self._quiet_since = None

    def on_speaking_first(self) -> None:
        """They break the silence themselves. How long it was still counts for the debrief."""
        if self._quiet_since is not None:
            self._quiet_before_line = time.monotonic() - self._quiet_since
            self._quiet_since = None

    async def on_user_turn_completed(self, turn_ctx: Any, new_message: Any) -> None:
        if self._ended or (self._ending and not self._line_open):
            raise StopResponse()
        said = message_text(new_message)
        if not said:
            raise StopResponse()
        turn = self._take_turn(said)
        if turn is self._answering_goodbye:
            turn_ctx.add_message(role="system", content=prompt("after_goodbye"))

        if self.call.wrap_up_due and not self._nudged:
            # Apart from the note after a goodbye, the only thing code ever tells them. It stays in their memory, so once is enough.
            self._nudged = True
            nudge = prompt("wrap_up_nudge")
            turn_ctx.add_message(role="system", content=nudge)
            memory = self.chat_ctx.copy()
            memory.add_message(role="system", content=nudge)
            await self.update_chat_ctx(memory)

    def _take_turn(self, said: str) -> TurnRecord:
        """Write down what they said, and get ready to answer it."""
        self._turn_ended_at = time.perf_counter()
        if self.timers:
            self.timers.cancel_silence_timers()

        # LiveKit has already stopped any reply they talked over, so what they heard is known here.
        turn = self.call.add_player_text(said, silence_before_s=self._silence_before)
        self._silence_before = 0.0
        self.replying_to = turn
        turn.turn_e2e_ms = turn.first_sentence_ms = None
        self.tracer.stt(turn.turn_index, turn.user_raw, turn.silence_before_s)
        if self._ending:
            self._ending = self._line_open = False
            self._answering_goodbye = turn
            self.tracer.timer_event("spoke_after_goodbye", f"turn {turn.turn_index}")
        return turn

    # -- the reply -----------------------------------------------------------

    def llm_node(self, chat_ctx: ChatContext, tools: list, model_settings: ModelSettings) -> AsyncIterable[Any]:
        return speakable_reply(Agent.default.llm_node(self, chat_ctx, tools, model_settings))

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
                self.tracer.llm_reply(turn.turn_index, turn.npc_raw, turn.first_sentence_ms)

        async for frame in Agent.default.tts_node(self, watched(), model_settings):
            yield frame

    def on_reply_heard(self, text: str, interrupted: bool) -> None:
        """LiveKit tells us what was actually played. That is what counts from here on."""
        turn = self.call.add_heard_reply(text, silence_before_s=self._quiet_before_line or 0.0)
        self._quiet_before_line = None
        if self._ending:
            self._goodbye_heard.set()
        if turn is None:
            return
        if interrupted:
            self.tracer.llm_reply(turn.turn_index, turn.npc_raw, turn.first_sentence_ms, interrupted=True)
        self.telemetry.capture_turn_logged(self.call, turn)

    # -- goodbye -------------------------------------------------------------

    @function_tool(name="end_call", description=prompt("hang_up"))
    async def tool_end_call(self, context: RunContext) -> Optional[str]:
        turn = self.replying_to
        try:
            context.disallow_interruptions()
        except RuntimeError:
            # The player talked over the goodbye, so the call isn't over. Hear them out.
            self.tracer.tool_call(turn.turn_index if turn else None, "end_call", accepted=False)
            return None
        self.begin_goodbye()
        self.tracer.tool_call(turn.turn_index if turn else None, "end_call")

        await context.wait_for_playout()
        if turn is not None and turn.npc_raw:
            self.spawn(self.hang_up("character_ended"), "hang-up")
            return None
        if turn is not None and turn is self._answering_goodbye:
            # They only said "bye" back. Both have said it now, so there is nothing to add.
            self.spawn(self.finish_call("character_ended"), "finish-call")
            return None

        # Nothing was said with it. Let them say goodbye first.
        self._goodbye_heard.clear()

        async def after_goodbye() -> None:
            try:
                await asyncio.wait_for(self._goodbye_heard.wait(), timeout=GOODBYE_WAIT_S)
            except asyncio.TimeoutError:
                pass
            await self.hang_up("character_ended")

        self.spawn(after_goodbye(), "finish-after-goodbye")
        return prompt("say_goodbye")

    def begin_goodbye(self) -> None:
        self._ending = True
        self._line_open = False
        self._said_over_goodbye = ""
        if self.timers:
            self.timers.cancel_silence_timers()

    def on_words_over_goodbye(self, said: str) -> None:
        """LiveKit doesn't ask for a reply to what is said over a goodbye, so `hang_up` does."""
        if self._ending and not self._ended and said:
            self._said_over_goodbye = f"{self._said_over_goodbye} {said}".strip()

    async def hang_up(self, reason: str) -> None:
        """
        The goodbye has been said. Keep the line open a moment, so its last word is heard and the player
        can still say something. If they do, the character answers and decides again.
        """
        self._line_open = True
        quiet_until = time.monotonic() + self.settings.call.goodbye_pause_seconds
        while self._line_open and not self._ended:
            if self._said_over_goodbye:
                self._take_turn(self._said_over_goodbye)
                self.session.generate_reply(instructions=prompt("after_goodbye"))
                return
            if self.session.user_state == "speaking":
                quiet_until = max(quiet_until, time.monotonic() + NO_WORDS_AFTER_S)  # their words come a little later
            elif time.monotonic() >= quiet_until:
                await self.finish_call(reason)
                return
            await asyncio.sleep(0.05)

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
        # Reading the call takes a few seconds, so tell the screen it is over right away.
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

    def save_late_note(self) -> None:
        """The phone's last report can arrive after the call was saved."""
        if self._saved:
            self._save()

    def _save(self) -> None:
        try:
            self.store.save(self.call, self.settings)
            self._saved = True
        except Exception as exc:
            logger.error("Could not save %s: %s", self.call.session_id, exc)

    async def _show_results(self, reason: str) -> None:
        call = self.call
        t0 = time.perf_counter()
        trace: Dict[str, Any] = {}
        showing: List[asyncio.Task[None]] = []

        def on_result(outcome: str, headline: str) -> None:
            # The rest of the answer is still being written, so don't hold it up.
            showing.append(self.spawn(self._show_result(reason, outcome, headline, t0), "result"))

        answer = await read_call(call, self.settings, on_result=on_result, trace_out=trace)
        call.debrief_tries = int(trace.get("tries", 0))
        call.debrief_problems = trace.get("problems", [])
        call.result_by, call.moments_by = trace.get("result_by"), trace.get("moments_by")
        if showing:
            await showing[0]
            if call.outcome == "too_little":
                return
            call.debrief = await build_debrief(call, answer, str(call.outcome), self.letters.to_roman)
        call.status = "debrief_ready" if call.debrief else "debrief_failed"
        self._save()
        self.tracer.debrief(
            latency_ms=int((time.perf_counter() - t0) * 1000),
            status=call.status,
            tries=call.debrief_tries,
            prompt_input=str(trace.get("prompt_input", "")),
            raw_output=str(trace.get("raw_output", "")),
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

    async def _show_result(self, reason: str, outcome: str, headline: str, t0: float) -> None:
        call = self.call
        result = await build_result(call, outcome, headline, self.letters.to_roman)
        call.outcome, call.result_payload = outcome, result
        self._save()
        self.tracer.call_end(call, reason, int((time.perf_counter() - t0) * 1000))
        await send_rpc(
            self.ctx.room,
            "call_ended",
            {
                "outcome": result["outcome"],
                "color": result["color"],
                "headline": result["headline"],
                "durationSec": call.duration_seconds,
                "debriefEligible": result["debrief_eligible"],
            },
        )


async def run_rehearsal_call(ctx: JobContext, settings: Settings, meta: Dict[str, Any]) -> None:
    sheet = sheet_from_metadata(meta)
    player = PlayerProfile.from_raw(meta.get("player_name"), meta.get("player_gender"))
    call = CallSession(
        session_id=meta["session_id"],
        sheet=sheet,
        player=player,
        distinct_id=meta["distinct_id"],
        livekit_session_id=ctx.job.room.sid,
    )
    voice = Voice(settings, settings.voices.speaker_for(sheet))
    # How Sarvam spells मीरा
    letters = Transliterator({"Mira": "Meera", "mira": "Meera"} if sheet.id == "meera" else None)
    store = SessionStore()
    tracer = DevTracer(session_id=call.session_id, log_dir=store.log_dir)
    call.voice, call.log = voice.speaker, tracer.log

    agent = CallbackVoiceAgent(
        ctx=ctx,
        call=call,
        settings=settings,
        voice=voice,
        letters=letters,
        store=store,
        telemetry=TelemetryClient(),
        tracer=tracer,
    )
    session = AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=voice.tts,
        user_away_timeout=None,
        transcription_timeout=NO_WORDS_AFTER_S,  # only for the log
        **build_turn_taking(settings),
    )

    async def _no_sound(active: bool) -> None:
        await send_rpc(ctx.room, "no_sound", {"active": active})

    async def _mic_check() -> None:
        await agent.say_line(sheet.lines["no_sound"])

    async def _silence_step(step: int) -> None:
        if agent._ending:
            return
        agent.replying_to = None
        ask = prompt("check_in_first" if step == 1 else "check_in_second")
        try:
            await session.generate_reply(instructions=ask, tool_choice="none", allow_interruptions=True)
        except Exception:
            await agent.say_line(sheet.lines["check_in" if step == 1 else "second_check"])

    async def _silence_goodbye() -> None:
        async def go() -> None:
            await agent.say_line(sheet.lines["goodbye"], allow_interruptions=False)
            await agent.hang_up("no_response")

        if not agent._ending:
            agent.begin_goodbye()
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
    log_mic(session, ctx.room, tracer, on_note=agent.save_late_note)

    @ctx.room.local_participant.register_rpc_method("end_call")
    async def _on_end(_data: Any) -> str:
        agent.spawn(agent.finish_call("player_ended"), "finish-player-ended")
        return json.dumps({"ok": True})

    @session.on("user_state_changed")
    def _on_user_state(ev: Any) -> None:
        if str(getattr(ev, "new_state", "")) == "speaking":
            agent.on_player_started_speaking()
            agent.spawn(timers.on_user_started_speaking(), "player-speaking")
        elif session.agent_state == "listening" and not agent._ending:
            timers.on_agent_listening()  # a cough or some noise must not stop the check-ins for good

    @session.on("agent_state_changed")
    def _on_agent_state(ev: Any) -> None:
        state = str(getattr(ev, "new_state", ""))
        turn = agent.replying_to
        if state == "speaking" and turn is not None and turn.turn_e2e_ms is None and agent._turn_ended_at:
            turn.turn_e2e_ms = int((time.perf_counter() - agent._turn_ended_at) * 1000)
            tracer.tts_speak(turn.turn_index, voice.speaker, turn.turn_e2e_ms, voice.lang)
        elif state == "speaking" and turn is None:
            agent.on_speaking_first()
        elif state == "listening":
            if agent._quiet_since is None:
                agent._quiet_since = time.monotonic()
            if not agent._ending:
                timers.on_agent_listening()

    @session.on("conversation_item_added")
    def _on_item(ev: Any) -> None:
        item = getattr(ev, "item", None)
        if getattr(item, "role", None) == "assistant":
            agent.on_reply_heard(message_text(item), bool(getattr(item, "interrupted", False)))
        elif getattr(item, "role", None) == "user":
            agent.on_words_over_goodbye(message_text(item))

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
    # We never use the local end-of-turn model, and loading it early costs about 450 MB.
    os.environ.setdefault("LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE", "0")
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
