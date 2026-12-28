from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import ScenarioConfig, Settings
from .guard import format_limit_display
from .rules import binarize_and_resolve_flags
from .session import CallSession

logger = logging.getLogger("callback.judge")


@dataclass
class JudgeEvaluation:
    flags: Dict[str, bool] = field(default_factory=dict)
    probabilities: Dict[str, float] = field(default_factory=dict)
    suppressed: List[Dict[str, str]] = field(default_factory=list)
    input_text: str = ""
    latency_ms: int = 0
    timed_out: bool = False
    error: Optional[str] = None


def format_judge_context(session: CallSession, scenario: ScenarioConfig, latest_user_line: str) -> str:
    """Format the last 4 turns + current offer + latest player utterance for Gemini Decision 2."""
    lines: List[str] = [
        f"Scenario: {scenario.internal_name} ({scenario.id})",
        f"Current offer on table: {format_limit_display(session.scenario_id, session.current_offer)}",
        f"Clue already dropped: {session.secret_state != 'HIDDEN'}",
        f"Secret already opened: {session.secret_state == 'OPEN'}",
        "",
        "Recent conversation:",
    ]
    if not session.turns:
        lines.append(f"- {scenario.npc_name}: {scenario.fixed_lines.get('opens', '')}")
    else:
        for t in session.turns[-4:]:
            lines.append(f"- Player: {t.user_raw}")
            if t.npc_raw:
                lines.append(f"- {scenario.npc_name}: {t.npc_raw}")
    lines.append("")
    lines.append(f'LATEST PLAYER UTTERANCE TO JUDGE: "{latest_user_line}"')
    return "\n".join(lines)


class GeminiJudge:
    """Google Gemini Decisions API (`gemini-decision-2`, v1beta) with 0.8s timeout & conflict rules."""

    def __init__(self, settings: Settings, api_key: Optional[str] = None) -> None:
        self.settings = settings
        self.model = settings.judge.model
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
        self._client: Any = None
        if key:
            from google import genai  # type: ignore

            self._client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
        else:
            logger.warning("GEMINI_API_KEY missing; judge will return empty flags")

    def _call_sync(self, text_input: str, questions: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
        q_payload = {
            qid: {"type": "noul", "instructions": qcfg["instructions"]}
            for qid, qcfg in questions.items()
        }
        res = self._client.decisions.create(
            model=self.model,
            input=text_input,
            questions=q_payload,
        )
        probs: Dict[str, float] = {}
        answers = getattr(res, "answers", None) or {}
        for qid in questions:
            ans = answers.get(qid)
            probs[qid] = float(getattr(ans, "noul", 0.0)) if ans is not None else 0.0
        return probs

    async def evaluate(
        self,
        session: CallSession,
        scenario: ScenarioConfig,
        latest_user_line: str,
    ) -> JudgeEvaluation:
        if self._client is None or not latest_user_line.strip():
            return JudgeEvaluation()

        text_input = format_judge_context(session, scenario, latest_user_line)
        questions = scenario.judge_questions()
        t0 = time.perf_counter()

        try:
            probs = await asyncio.wait_for(
                asyncio.to_thread(self._call_sync, text_input, questions),
                timeout=self.settings.judge.timeout_seconds,
            )
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            raw_flags = {
                qid: float(prob) >= float(self.settings.judge.thresholds.get(qid, 0.50))
                for qid, prob in probs.items()
            }
            flags = binarize_and_resolve_flags(
                probs,
                self.settings.judge.thresholds,
                self.settings.judge.conflict_rules,
            )
            suppressed = [
                {"if_true": r.if_true, "suppress": r.suppress}
                for r in self.settings.judge.conflict_rules
                if raw_flags.get(r.if_true, False) and raw_flags.get(r.suppress, False) and not flags.get(r.suppress, False)
            ]
            return JudgeEvaluation(
                flags=flags,
                probabilities=probs,
                suppressed=suppressed,
                input_text=text_input,
                latency_ms=latency_ms,
            )
        except asyncio.TimeoutError:
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            logger.warning("Judge timed out after %dms (limit=%.2fs)", latency_ms, self.settings.judge.timeout_seconds)
            return JudgeEvaluation(input_text=text_input, latency_ms=latency_ms, timed_out=True, error="timeout")
        except Exception as exc:
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            logger.warning("Judge error after %dms: %s", latency_ms, exc)
            return JudgeEvaluation(input_text=text_input, latency_ms=latency_ms, error=str(exc))
