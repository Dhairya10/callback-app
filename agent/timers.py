from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable, Optional

from .config import ScenarioConfig, Settings
from .session import CallSession

logger = logging.getLogger("callback.timers")

AsyncVoidFn = Callable[[], Awaitable[None]]
AsyncSayFn = Callable[[str, bool], Awaitable[None]]
AsyncBoolFn = Callable[[bool], Awaitable[None]]
AsyncNudgeFn = Callable[[int], Awaitable[None]]


class CallTimers:
    """
    Manages call timing & non-looping silence escalation (Post-Test RCA §4):
      - 6s initial mic check (`no_sound` RPC + `fixed_lines.no_sound`, 0 patience cost, max once)
      - 3s post-offer silence bonus (`pending_silence_bonus = True`)
      - Escalating contextual silence check-ins with a HARD STOP (counter resets ONLY when user speaks):
          • Strike 1 (~10s): contextual 1-sentence LLM check-in
          • Strike 2 (~12s later): contextual wrap-up nudge
          • Strike 3 (~13s later): natural goodbye + automatic hang-up (`no_response`)
      - 480s (2-min left) warning (`pending_two_min_warning = True`)
      - 600s hard cap (`on_time_up`)
      - 20s disconnect grace (`on_disconnect_timeout`, pauses call clock while disconnected)
    """

    def __init__(
        self,
        session: CallSession,
        scenario: ScenarioConfig,
        settings: Settings,
        say_fn: AsyncSayFn,
        send_no_sound_fn: AsyncBoolFn,
        on_time_up: AsyncVoidFn,
        on_disconnect_timeout: AsyncVoidFn,
        on_silence_nudge: Optional[AsyncNudgeFn] = None,
        on_silence_hangup: Optional[AsyncVoidFn] = None,
        on_timer_event: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self.session = session
        self.scenario = scenario
        self.settings = settings
        self._say = say_fn
        self._send_no_sound = send_no_sound_fn
        self._on_time_up = on_time_up
        self._on_disconnect_timeout = on_disconnect_timeout
        self._on_silence_nudge = on_silence_nudge
        self._on_silence_hangup = on_silence_hangup
        self._on_timer_event = on_timer_event

        self._clock_started_at: Optional[float] = None
        self._paused_at: Optional[float] = None
        self._total_paused_s: float = 0.0
        self._heard_any_user_speech: bool = False
        self._no_sound_active: bool = False
        self._no_sound_sent_once: bool = False
        self._warned_two_min: bool = False
        self._cancelled: bool = False
        self._ending: bool = False
        self._consecutive_silences: int = 0

        self._silence_task: Optional[asyncio.Task[None]] = None
        self._clock_task: Optional[asyncio.Task[None]] = None
        self._disconnect_task: Optional[asyncio.Task[None]] = None

    def mark_ending(self) -> None:
        """Stop all future silence nudges once a farewell/end_call begins."""
        self._ending = True
        self.cancel_silence_timers()

    def start_call_clock(self) -> None:
        """Start the 10-minute call clock once opening TTS finishes playing."""
        if self._clock_started_at is not None:
            return
        self._clock_started_at = time.monotonic()
        self.session.started_monotonic = self._clock_started_at
        self._clock_task = asyncio.create_task(self._run_call_clock(), name="call-clock")

    def elapsed_seconds(self) -> int:
        if self._clock_started_at is None:
            return 0
        now = self._paused_at if self._paused_at is not None else time.monotonic()
        elapsed = max(0.0, now - self._clock_started_at - self._total_paused_s)
        return int(round(elapsed))

    async def _run_call_clock(self) -> None:
        max_s = self.settings.call.max_seconds
        warn_at = max(0, max_s - self.settings.call.warn_at_seconds_left)
        try:
            while not self._cancelled and not self._ending and self.session.phase != "ENDED":
                await asyncio.sleep(1.0)
                if self._paused_at is not None:
                    continue
                elapsed = self.elapsed_seconds()
                if not self._warned_two_min and elapsed >= warn_at:
                    self._warned_two_min = True
                    self.session.pending_two_min_warning = True
                    if self._on_timer_event:
                        self._on_timer_event("two_min_warning", f"elapsed={elapsed}s")
                    logger.info("2-minute warning queued at %ds", elapsed)
                if elapsed >= max_s:
                    if self._on_timer_event:
                        self._on_timer_event("time_up", f"elapsed={elapsed}s")
                    logger.info("Hard time limit reached (%ds)", elapsed)
                    await self._on_time_up()
                    return
        except asyncio.CancelledError:
            return

    def cancel_silence_timers(self) -> None:
        if self._silence_task and not self._silence_task.done():
            self._silence_task.cancel()
        self._silence_task = None

    async def on_user_started_speaking(self) -> None:
        """Cancel silence timers and reset consecutive silence strike counter ONLY on real user speech."""
        self.cancel_silence_timers()
        self._heard_any_user_speech = True
        self._consecutive_silences = 0
        if self._no_sound_active:
            self._no_sound_active = False
            await self._send_no_sound(False)

    def on_agent_listening(self) -> None:
        """Start the next silence escalation step AFTER TTS playback finishes."""
        if self._cancelled or self._ending or self._paused_at is not None or self.session.phase == "ENDED":
            return
        self.cancel_silence_timers()
        self._silence_task = asyncio.create_task(self._run_silence_window(), name="silence-window")

    async def _run_silence_window(self) -> None:
        try:
            # Turn 0 initial mic check (6s, sent at most once, then escalates cleanly)
            if not self._heard_any_user_speech and len(self.session.turns) == 0 and not self._no_sound_sent_once:
                await asyncio.sleep(6.0)
                if not self._heard_any_user_speech and not self._cancelled and not self._ending:
                    self._no_sound_sent_once = True
                    self._no_sound_active = True
                    self._consecutive_silences = 1
                    if self._on_timer_event:
                        self._on_timer_event("no_sound_6s", "no mic speech detected")
                    await self._send_no_sound(True)
                    await self._say(self.scenario.fixed_lines["no_sound"], True)
                return

            # Post-offer silence bonus credit (3s) on Strike 0 only
            if self._consecutive_silences == 0 and self.session.last_npc_made_offer:
                counts_s = self.settings.silence.counts_after_offer
                await asyncio.sleep(counts_s)
                if self._cancelled or self._ending or self.session.phase == "ENDED":
                    return
                self.session.pending_silence_bonus = True
                self.session.last_npc_made_offer = False
                if self._on_timer_event:
                    self._on_timer_event("silence_bonus_3s", f"offer={self.session.current_offer}")
                rem = max(1.0, max(10.0, self.settings.silence.check_in) - counts_s)
                await asyncio.sleep(rem)
            elif self._consecutive_silences == 0:
                await asyncio.sleep(max(10.0, self.settings.silence.check_in))
            elif self._consecutive_silences == 1:
                await asyncio.sleep(12.0)
            else:
                await asyncio.sleep(13.0)

            if self._cancelled or self._ending or self.session.phase == "ENDED":
                return

            self._consecutive_silences += 1
            strike = self._consecutive_silences

            if strike == 1:
                if self._on_timer_event:
                    self._on_timer_event("silence_nudge_1", "contextual check-in")
                if self._on_silence_nudge is not None:
                    await self._on_silence_nudge(1)
                else:
                    await self._say(self.scenario.fixed_lines["go_quiet"], True)
            elif strike == 2:
                if self._on_timer_event:
                    self._on_timer_event("silence_nudge_2", "wrap-up warning")
                if self._on_silence_nudge is not None:
                    await self._on_silence_nudge(2)
                else:
                    await self._say(self.scenario.fixed_lines["two_min_left"], True)
            else:
                # Hard stop after 2 unanswered nudges — hang up naturally, NEVER loop!
                self._ending = True
                if self._on_timer_event:
                    self._on_timer_event("silence_hangup", "hard stop after unanswered nudges")
                if self._on_silence_hangup is not None:
                    await self._on_silence_hangup()
                else:
                    await self._say(self.scenario.fixed_lines["time_up"], False)
                    await self._on_time_up()
        except asyncio.CancelledError:
            return

    def on_participant_disconnected(self) -> None:
        """Pause call clock & silence timers; end session if player doesn't return within 20s."""
        if self._cancelled or self._ending or self.session.phase == "ENDED":
            return
        if self._paused_at is None:
            self._paused_at = time.monotonic()
        self.cancel_silence_timers()
        if self._disconnect_task and not self._disconnect_task.done():
            self._disconnect_task.cancel()
        self._disconnect_task = asyncio.create_task(self._run_disconnect_grace(), name="disconnect-grace")

    def on_participant_reconnected(self) -> None:
        if self._disconnect_task and not self._disconnect_task.done():
            self._disconnect_task.cancel()
        self._disconnect_task = None
        if self._paused_at is not None:
            self._total_paused_s += max(0.0, time.monotonic() - self._paused_at)
            self._paused_at = None

    async def _run_disconnect_grace(self) -> None:
        try:
            await asyncio.sleep(self.settings.call.reconnect_seconds)
            if not self._cancelled and not self._ending and self.session.phase != "ENDED":
                logger.info("Disconnect grace (%ds) expired", self.settings.call.reconnect_seconds)
                await self._on_disconnect_timeout()
        except asyncio.CancelledError:
            return

    def cancel_all(self) -> None:
        self._cancelled = True
        self._ending = True
        self.cancel_silence_timers()
        for task in (self._clock_task, self._disconnect_task):
            if task and not task.done():
                task.cancel()
        self._clock_task = None
        self._disconnect_task = None
