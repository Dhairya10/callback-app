from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable, Optional

from .config import Settings
from .session import CallSession

logger = logging.getLogger("callback.timers")

AsyncVoidFn = Callable[[], Awaitable[None]]
AsyncBoolFn = Callable[[bool], Awaitable[None]]
AsyncStepFn = Callable[[int], Awaitable[None]]


class CallTimers:
    """
    There is no time limit on a call. These only cover what the character can't notice alone:
      - nobody is there: mic check (6s), check-in (10s), second check (12s), goodbye (13s)
      - 20 minutes in: sets `session.wrap_up_due`, which becomes one nudge to wrap up, never a cut-off
      - the connection dropped: waits 20s for the player to come back
    The silence steps start over whenever the player speaks.
    """

    def __init__(
        self,
        session: CallSession,
        settings: Settings,
        *,
        send_no_sound_fn: AsyncBoolFn,
        on_mic_check: AsyncVoidFn,
        on_silence_step: AsyncStepFn,
        on_silence_goodbye: AsyncVoidFn,
        on_disconnect_timeout: AsyncVoidFn,
        on_timer_event: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self._send_no_sound = send_no_sound_fn
        self._on_mic_check = on_mic_check
        self._on_silence_step = on_silence_step
        self._on_silence_goodbye = on_silence_goodbye
        self._on_disconnect_timeout = on_disconnect_timeout
        self._on_timer_event = on_timer_event

        self._clock_started_at: Optional[float] = None
        self._paused_at: Optional[float] = None
        self._total_paused_s = 0.0
        self._heard_player = False
        self._mic_checked = False
        self._no_sound_active = False
        self._stopped = False
        self._quiet_steps = 0

        self._silence_task: Optional[asyncio.Task[None]] = None
        self._clock_task: Optional[asyncio.Task[None]] = None
        self._disconnect_task: Optional[asyncio.Task[None]] = None

    def _note(self, name: str, detail: str = "") -> None:
        if self._on_timer_event:
            self._on_timer_event(name, detail)

    # -- call clock ----------------------------------------------------------

    def start_call_clock(self) -> None:
        """Starts when the character picks up, the same moment the timer on screen starts."""
        if self._clock_started_at is None:
            self._clock_started_at = time.monotonic()
            self._clock_task = asyncio.create_task(self._run_clock(), name="call-clock")

    def elapsed_seconds(self) -> int:
        if self._clock_started_at is None:
            return 0
        now = self._paused_at if self._paused_at is not None else time.monotonic()
        return int(max(0.0, now - self._clock_started_at - self._total_paused_s))

    async def _run_clock(self) -> None:
        limit = self.settings.call.wrap_up_after_seconds
        while not self._stopped and not self.session.wrap_up_due:
            await asyncio.sleep(1.0)
            if self._paused_at is None and self.elapsed_seconds() >= limit:
                self.session.wrap_up_due = True
                self._note("wrap_up_due", f"elapsed={self.elapsed_seconds()}s")

    # -- silence -------------------------------------------------------------

    def cancel_silence_timers(self) -> None:
        task, self._silence_task = self._silence_task, None
        # A step that is being spoken right now must not cancel itself.
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()

    async def on_user_started_speaking(self) -> None:
        self._heard_player = True
        self._quiet_steps = 0
        self.cancel_silence_timers()
        if self._no_sound_active:
            self._no_sound_active = False
            await self._send_no_sound(False)

    def on_agent_listening(self) -> None:
        """Start waiting once the character has finished speaking."""
        if self._stopped or self._paused_at is not None or self.session.ended:
            return
        self.cancel_silence_timers()
        self._silence_task = asyncio.create_task(self._run_silence_step(), name="silence-step")

    async def _run_silence_step(self) -> None:
        sil = self.settings.silence
        if not self._heard_player and not self._mic_checked:
            await asyncio.sleep(sil.mic_check)
            if self._stopped or self._heard_player:
                return
            self._mic_checked = True
            self._no_sound_active = True
            self._quiet_steps = 1
            self._note("no_sound", "nothing heard since pickup")
            await self._send_no_sound(True)
            await self._on_mic_check()
            return

        waits = (sil.check_in, sil.second_check, sil.goodbye)
        await asyncio.sleep(waits[min(self._quiet_steps, 2)])
        if self._stopped or self.session.ended:
            return
        self._quiet_steps += 1
        if self._quiet_steps <= 2:
            self._note(f"silence_step_{self._quiet_steps}")
            await self._on_silence_step(self._quiet_steps)
        else:
            self._stopped = True
            self._note("silence_goodbye")
            await self._on_silence_goodbye()

    # -- connection ----------------------------------------------------------

    def on_participant_disconnected(self) -> None:
        if self._stopped or self.session.ended:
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
            if self._clock_started_at is not None:
                self.on_agent_listening()

    async def _run_disconnect_grace(self) -> None:
        await asyncio.sleep(self.settings.call.reconnect_seconds)
        if not self._stopped and not self.session.ended:
            self._note("disconnect_timeout")
            await self._on_disconnect_timeout()

    # -- end -----------------------------------------------------------------

    def mark_ending(self) -> None:
        """No more check-ins once somebody is saying goodbye."""
        self._stopped = True
        self.cancel_silence_timers()

    def cancel_all(self) -> None:
        self.mark_ending()
        current = asyncio.current_task()
        for task in (self._clock_task, self._disconnect_task):
            if task and not task.done() and task is not current:
                task.cancel()
