from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, Dict, Optional

import httpx

from .config import ScenarioConfig, Settings
from .debrief import safe_parse_json
from .guard import clean_roman_text, fallback_romanize, format_limit_display, has_devanagari
from .session import CallSession, TurnRecord

logger = logging.getLogger("callback.thought")

THOUGHT_SYSTEM_PROMPT = (
    "You write a character's silent private reaction right after hearing one player line on a phone call.\n"
    "Output STRICT JSON with exactly 5 keys:\n"
    '{"heard": "...", "means": "...", "decided": "...", "mood": "pleased|won_over|surprised|hurt|unmoved", "impact": "worked|hurt|missed_clue|neutral"}\n'
    "Rules:\n"
    "- heard, means, decided: each is 1 punchy sentence (3 to 12 words), written in first person in English letters ONLY "
    "(NEVER Devanagari; match the language the character spoke — Indian English by default, Romanized Hindi only if they spoke Hindi).\n"
    "- Follow the chain: what they heard -> what it means to them -> what they decide.\n"
    "- mood: 'hurt' if pushed/dismissed/threatened; 'surprised' if asked a sharp open question or probed a hint; 'won_over' if strong proof/empathy landed deeply; 'pleased' if positive rapport; 'unmoved' if neutral/small talk.\n"
    "- impact: 'worked' if the line helped the caller, 'hurt' if it pushed the character back, 'missed_clue' if the character had just dropped a hint and the caller walked past it, 'neutral' for small talk/greetings/goodbyes.\n"
    "- Never mention trust, patience, scores, rules, or tricks.\n"
    "- Never reveal an unopened secret."
)


class ThoughtAndTranslitService:
    """
    Background post-turn tasks (0ms added to voice latency):
      1. 3-step private thought via OpenAI `gpt-6.2-sol` (`effort=low`, `store=False`).
      2. Sarvam `/transliterate` (`hi-IN` -> `en-IN`) for user/NPC Romanization & debrief safety net.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.sarvam_api_key = os.environ.get("SARVAM_API_KEY", "")
        self.openai_api_key = os.environ.get("OPENAI_API_KEY", "")
        self._openai_client: Any = None
        self._sarvam_client: Any = None

        if self.openai_api_key:
            from openai import AsyncOpenAI  # type: ignore

            self._openai_client = AsyncOpenAI(api_key=self.openai_api_key)

        if self.sarvam_api_key:
            try:
                from sarvamai import SarvamAI  # type: ignore

                self._sarvam_client = SarvamAI(api_subscription_key=self.sarvam_api_key)
            except ImportError:
                self._sarvam_client = None

    def _sarvam_translit_sync(self, text: str) -> str:
        if self._sarvam_client is not None:
            try:
                resp = self._sarvam_client.text.transliterate(
                    input=text,
                    source_language_code="hi-IN",
                    target_language_code="en-IN",
                    spoken_form=False,
                )
                out = getattr(resp, "transliterated_text", None) or getattr(resp, "target_text", None)
                if isinstance(out, str) and out.strip():
                    return out
            except Exception as exc:
                logger.debug("Sarvam SDK transliterate failed, falling back to REST: %s", exc)

        r = httpx.post(
            "https://api.sarvam.ai/transliterate",
            headers={
                "api-subscription-key": self.sarvam_api_key,
                "Content-Type": "application/json",
            },
            json={
                "input": text,
                "source_language_code": "hi-IN",
                "target_language_code": "en-IN",
                "spoken_form": False,
            },
            timeout=6.0,
        )
        r.raise_for_status()
        body = r.json()
        return str(body.get("transliterated_text") or body.get("target_text") or "")

    async def transliterate_to_roman(self, text: str) -> str:
        """Convert any Devanagari to Latin via Sarvam /transliterate + cleanup + deterministic fallback."""
        if not text:
            return ""
        if not has_devanagari(text):
            return clean_roman_text(text)

        if self.sarvam_api_key:
            try:
                out = await asyncio.wait_for(asyncio.to_thread(self._sarvam_translit_sync, text), timeout=5.0)
                if out and not has_devanagari(out):
                    return clean_roman_text(out)
                if out:
                    text = out
            except Exception as exc:
                logger.warning("Sarvam transliterate failed (%s); using deterministic fallback", exc)

        return fallback_romanize(text)

    async def romanize_user_turn(self, turn: TurnRecord) -> None:
        turn.user_roman = await self.transliterate_to_roman(turn.user_raw)

    async def romanize_npc_turn(self, turn: TurnRecord) -> None:
        if turn.npc_raw:
            turn.npc_roman = await self.transliterate_to_roman(turn.npc_raw)

    async def generate_thought(
        self,
        session: CallSession,
        scenario: ScenarioConfig,
        turn: TurnRecord,
    ) -> Optional[Dict[str, str]]:
        """Generate `{"heard", "means", "decided"}` privately for `turn` and save on `turn.thought_raw`."""
        if self._openai_client is None:
            return None

        secret_note = (
            "Secret is OPEN."
            if session.secret_state == "OPEN"
            else "Secret is LOCKED — NEVER mention or hint at your hidden backstory."
        )
        direction = "positive (moved closer)" if turn.net_delta > 0 else (
            "negative (pulled back)" if turn.net_delta < 0 else "neutral"
        )
        payload = {
            "character": scenario.npc_name,
            "scenario": scenario.internal_name,
            "player_character": session.character,
            "secret_rule": secret_note,
            "current_offer": format_limit_display(session.scenario_id, session.current_offer),
            "reaction_tone": direction,
            "missed_clue": turn.clue_dropped_just_before and "ask_about_clue" not in turn.judge_flags,
            "player_said": turn.user_raw,
            "your_spoken_reply": turn.npc_raw,
        }

        try:
            resp = await asyncio.wait_for(
                self._openai_client.responses.create(
                    model=self.settings.thought.model,
                    instructions=THOUGHT_SYSTEM_PROMPT,
                    input=json.dumps(payload, ensure_ascii=False),
                    reasoning={"effort": self.settings.thought.effort},
                    max_output_tokens=2048,
                    store=False,
                ),
                timeout=12.0,
            )
            parsed = safe_parse_json(getattr(resp, "output_text", None) or "")
            heard = str(parsed.get("heard", "")).strip()
            means = str(parsed.get("means", "")).strip()
            decided = str(parsed.get("decided", "")).strip()
            mood = str(parsed.get("mood", "unmoved")).strip().lower()
            if mood not in ("hurt", "surprised", "won_over", "pleased", "unmoved"):
                mood = "unmoved"
            impact = str(parsed.get("impact", "neutral")).strip().lower()
            if impact not in ("worked", "hurt", "missed_clue", "neutral"):
                impact = "neutral"
            if heard and means and decided:
                thought = {
                    "heard": await self.transliterate_to_roman(heard),
                    "means": await self.transliterate_to_roman(means),
                    "decided": await self.transliterate_to_roman(decided),
                    "mood": mood,
                    "impact": impact,
                }
                turn.thought_raw = thought
                return thought
        except Exception as exc:
            logger.warning("Background thought generation failed on turn %d: %s", turn.turn_index, exc)
        return None

    async def rewrite_over_limit_sentence(self, prompt: str) -> str:
        """Fast single-sentence rewrite when `guard.py` catches an above-limit offer or secret leak."""
        if self._openai_client is None:
            return ""
        resp = await asyncio.wait_for(
            self._openai_client.responses.create(
                model=self.settings.character.model,
                instructions=(
                    "Rewrite into ONE short natural phone-call sentence staying strictly within the stated limit. "
                    "Write Hindi words in Devanagari and English words in Latin. No quotes or explanations."
                ),
                input=prompt,
                reasoning={"effort": self.settings.character.effort},
                max_output_tokens=1024,
                store=False,
            ),
            timeout=5.0,
        )
        return (getattr(resp, "output_text", None) or "").strip()
