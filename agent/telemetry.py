from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from .session import CallSession, TurnRecord

logger = logging.getLogger("callback.telemetry")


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
                "scenario_id": session.scenario_id,
                "character": session.character,
                "connect_wait_ms": connect_wait_ms,
            },
        )

    def capture_turn_logged(self, session: CallSession, turn: TurnRecord) -> None:
        self._capture(
            session.distinct_id or session.session_id,
            "call_turn_logged",
            {
                "call_session_id": session.session_id,
                "scenario_id": session.scenario_id,
                "turn_index": turn.turn_index,
                "user_roman": turn.user_roman or turn.user_raw,
                "npc_roman": turn.npc_roman,
                "judge_flags": list(turn.judge_flags),
                "delta_trust": turn.delta_trust,
                "delta_patience": turn.delta_patience,
                "trust_after": turn.state_after.get("trust"),
                "patience_after": turn.state_after.get("patience"),
                "limit_after": turn.state_after.get("limit"),
                "judge_ms": turn.judge_latency_ms,
                "first_sentence_ms": turn.first_sentence_ms,
                "turn_e2e_ms": turn.turn_e2e_ms,
                "thought_3step": turn.thought_raw,
            },
        )

    def capture_call_completed(self, session: CallSession) -> None:
        debrief_trick = None
        if isinstance(session.debrief, dict):
            debrief_trick = session.debrief.get("next_time_trick")
        self._capture(
            session.distinct_id or session.session_id,
            "call_completed",
            {
                "call_session_id": session.session_id,
                "scenario_id": session.scenario_id,
                "character": session.character,
                "outcome": session.outcome,
                "agreed_deal": session.agreed_deal,
                "duration_sec": session.duration_seconds,
                "end_reason": session.end_reason,
                "secret_unlocked": session.secret_state == "OPEN",
                "debrief_trick": debrief_trick,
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
