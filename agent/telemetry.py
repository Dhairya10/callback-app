from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from .session import CallSession, TurnRecord

logger = logging.getLogger("callback.telemetry")


def _character_label(session: CallSession) -> str:
    """Never send who a created character is, only that it was one."""
    return "custom" if session.sheet.is_custom else session.sheet.id


class TelemetryClient:
    """
    Non-blocking PostHog telemetry emitter (Engineering Spec §8).
    Queues events in memory (<0.1ms) and flushes asynchronously on a background thread.
    Silently no-ops when POSTHOG_API_KEY is unset.
    """

    def __init__(self, api_key: Optional[str] = None, host: Optional[str] = None) -> None:
        key = api_key or os.environ.get("POSTHOG_API_KEY") or os.environ.get("NEXT_PUBLIC_POSTHOG_KEY", "")
        self.host = host or os.environ.get("POSTHOG_HOST", "https://us.i.posthog.com")
        self._client: Any = None
        if key:
            try:
                from posthog import Posthog  # type: ignore

                self._client = Posthog(key, host=self.host)
            except Exception as exc:
                logger.warning("PostHog init failed (continuing without telemetry): %s", exc)

    def _capture(self, distinct_id: str, event: str, properties: Dict[str, Any]) -> None:
        if self._client is None:
            return
        try:
            self._client.capture(distinct_id=distinct_id, event=event, properties=properties)
        except Exception as exc:
            logger.debug("PostHog capture(%s) failed: %s", event, exc)

    def capture_call_started(self, session: CallSession, connect_wait_ms: int) -> None:
        self._capture(
            session.distinct_id or session.session_id,
            "call_started",
            {
                "call_session_id": session.session_id,
                "character_id": _character_label(session),
                "player_gender": session.player.gender,
                "connect_wait_ms": connect_wait_ms,
            },
        )

    def capture_turn_logged(self, session: CallSession, turn: TurnRecord) -> None:
        ev = turn.eval
        self._capture(
            session.distinct_id or session.session_id,
            "call_turn_logged",
            {
                "call_session_id": session.session_id,
                "character_id": _character_label(session),
                "turn_index": turn.turn_index,
                "mood": ev.mood if ev else None,
                "impact": ev.impact if ev else None,
                "yes_allowed": turn.yes_allowed,
                "held_silence": turn.held_silence,
                "first_sentence_ms": turn.first_sentence_ms,
                "turn_e2e_ms": turn.turn_e2e_ms,
                "thought_ms": turn.thought_ms,
            },
        )

    def capture_call_completed(self, session: CallSession) -> None:
        st = session.state
        self._capture(
            session.distinct_id or session.session_id,
            "call_completed",
            {
                "call_session_id": session.session_id,
                "character_id": _character_label(session),
                "outcome": session.outcome,
                "duration_sec": session.duration_seconds,
                "turns": len(session.turns),
                "end_reason": session.end_reason,
                "pushed_back": st.pushed_back,
                "brush_off_tried": st.brush_off_tried,
                "moved": bool(st.moved_by),
                "hurt_count": st.hurt_count,
                "debrief_trick": (session.debrief or {}).get("next_time_trick"),
                "outcome_fallback_used": session.outcome_fallback_used,
                "debrief_fallback_used": session.debrief_fallback_used,
            },
        )

    def flush(self) -> None:
        if self._client is None:
            return
        try:
            self._client.flush()
        except Exception as exc:
            logger.debug("PostHog flush failed: %s", exc)
