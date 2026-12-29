"""Layer 2: how the call went. Reads what was actually said, and never changes it afterwards."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple

from .guard import TransliterateFn, ensure_roman, has_devanagari
from .config import Settings, fixed_line, prompt
from .llm_json import JsonCaller, ask_json
from .session import CallSession

logger = logging.getLogger("callback.evaluation")

MAX_HEADLINE_CHARS = 40
COLOR_FOR_OUTCOME = {
    "strong": "green",
    "partial": "amber",
    "no_ask": "amber",
    "too_little": "amber",
    "no_deal": "red",
}

FORBIDDEN_HANGUP_RE = re.compile(
    r"\b(hung\s+up|hangs?\s+up|hanging\s+up|end(?:s|ed)\s+the\s+call|cuts?\s+the\s+call|dropped|disconnected|"
    r"walked\s+away)\b",
    re.IGNORECASE,
)

# The prompt around it is in config.yaml.
ANSWER_FORMAT = '{"outcome": "strong|partial|no_ask|no_deal|too_little", "headline": ""}'
REWRITE_FORMAT = '{"headline": ""}'
REWRITE_SECONDS = 4.0  # the player is looking at "Call ended" meanwhile


def instructions() -> str:
    return prompt("result", answer_format=ANSWER_FORMAT)


def backup_headline(key: str, session: CallSession) -> str:
    """One of the ready-made headlines in config.yaml."""
    text = fixed_line(f"headlines.{key}", name=session.sheet.name)
    if key == "too_short" and len(text) > MAX_HEADLINE_CHARS:
        return fixed_line("headlines.too_short_long_name")
    return text


def fallback_outcome(session: CallSession) -> Dict[str, str]:
    """If the model is late, use what we already knew while the call was going on."""
    st = session.state
    if st.agreed:
        return {"outcome": "strong", "headline": backup_headline("said_yes", session)}
    if st.refused:
        return {"outcome": "no_deal", "headline": backup_headline("said_no", session)}
    return {"outcome": "partial", "headline": backup_headline("no_clear_yes", session)}


def default_headline(outcome: str, session: CallSession) -> str:
    key = {"strong": "said_yes", "no_deal": "said_no", "no_ask": "never_asked", "too_little": "too_short"}
    return backup_headline(key.get(outcome, "no_clear_yes"), session)


def tidy_headline(raw: Any) -> str:
    text = " ".join(str(raw or "").split()).strip("\"'“” ").replace("'", "’")
    return text if not text or text[-1] in ".?!”" else text + "."


def headline_problem(text: str) -> Optional[str]:
    """Why this can't go on the screen, in words the model can act on. None if it can."""
    if not text:
        return "It is empty."
    if has_devanagari(text):
        return "It has Hindi letters. Use English letters only."
    if FORBIDDEN_HANGUP_RE.search(text):
        return "It says who ended the call or how. Say what came out of the call instead."
    if len(text) > MAX_HEADLINE_CHARS:
        return f"It is {len(text)} characters long. The limit is {MAX_HEADLINE_CHARS}."
    return None


def _payload(session: CallSession) -> str:
    sheet = session.sheet
    st = session.state
    return json.dumps(
        {
            "other_person": {
                "name": sheet.name,
                "who": sheet.relation,
                "most_they_can_agree_to": sheet.authority_ceiling,
                "usual_brush_off": sheet.polite_brush_off,
            },
            "notes_from_the_call": {
                "main_ask": st.main_ask,
                "agreed": st.agreed,
                "refused": st.refused,
                "still_hurt_at_the_end": st.temperature == "cold",
            },
            "transcript": [
                {"who": "caller" if i["who"] == "player" else sheet.name, "text": i["text"]}
                for i in session.transcript
            ],
        },
        ensure_ascii=False,
    )


async def judge_outcome(
    session: CallSession,
    settings: Settings,
    *,
    transliterate_fn: Optional[TransliterateFn] = None,
    caller: Optional[JsonCaller] = None,
) -> Tuple[Dict[str, str], bool]:
    """Returns `({outcome, color, headline}, fallback_used)`."""
    if not session.player_spoke:
        return _result("too_little", default_headline("too_little", session)), False

    try:
        parsed = await ask_json(
            settings.outcome, instructions(), _payload(session), caller=caller, max_output_tokens=2048
        )
    except Exception as exc:
        logger.warning("Outcome check failed: %s", exc or type(exc).__name__)
        parsed = {}

    outcome = str(parsed.get("outcome") or "").strip().lower()
    st = session.state
    if outcome not in COLOR_FOR_OUTCOME or (outcome == "too_little" and (st.agreed or st.refused)):
        fb = fallback_outcome(session)
        return _result(fb["outcome"], fb["headline"]), True

    if outcome == "too_little":
        return _result(outcome, default_headline(outcome, session)), False
    return _result(outcome, await _headline(parsed.get("headline"), outcome, session, settings, transliterate_fn, caller)), False


async def _headline(
    raw: Any,
    outcome: str,
    session: CallSession,
    settings: Settings,
    transliterate_fn: Optional[TransliterateFn],
    caller: Optional[JsonCaller],
) -> str:
    """The model's own headline. If it can't be shown, the model gets one chance to fix it."""

    async def ready(value: Any) -> str:
        if isinstance(value, str) and has_devanagari(value):
            value = await ensure_roman(value, transliterate_fn)
        return tidy_headline(value)

    text = await ready(raw)
    problem = headline_problem(text)
    if problem is None:
        return text
    logger.info("Asking for a new headline: %s", problem)
    ask = {**json.loads(_payload(session)), "how_it_ended": outcome, "headline": text, "problem": problem}
    try:
        parsed = await ask_json(
            replace(settings.outcome, timeout_seconds=min(REWRITE_SECONDS, settings.outcome.timeout_seconds)),
            prompt("rewrite_headline", answer_format=REWRITE_FORMAT),
            json.dumps(ask, ensure_ascii=False),
            caller=caller,
            max_output_tokens=1024,
        )
        text = await ready(parsed.get("headline"))
    except Exception as exc:
        logger.warning("No new headline: %s", exc or type(exc).__name__)
        text = ""
    return text if headline_problem(text) is None else default_headline(outcome, session)


def _result(outcome: str, headline: str) -> Dict[str, str]:
    return {"outcome": outcome, "color": COLOR_FOR_OUTCOME[outcome], "headline": headline}


def build_wait_faces(session: CallSession) -> List[str]:
    """Up to three different faces from this call, in order, for the waiting screen."""
    faces: List[str] = []
    for t in session.turns:
        mood = t.eval.mood if t.eval and t.eval_status == "done" else None
        if mood and mood != "unmoved" and (not faces or faces[-1] != mood):
            faces.append(mood)
    unique = list(dict.fromkeys(faces))
    return unique[-3:] if unique else ["unmoved"]
