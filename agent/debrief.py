"""
After the call: the primary model reads the whole transcript, and gives the result and the debrief.
The secondary model completes the debrief when any part of it is missing.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from contextlib import aclosing
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import TRICK_DISPLAY_TO_SLUG, TRICK_SLUGS, ModelSettings, Settings, fixed_line, prompt
from .guard import TransliterateFn, ensure_roman
from .llm_json import TextStreamer, safe_parse_json, stream_text
from .session import CallSession

logger = logging.getLogger("callback.debrief")

COLOR_FOR_OUTCOME = {
    "strong": "green",
    "partial": "amber",
    "no_ask": "amber",
    "too_little": "amber",
    "no_deal": "red",
}
COLOR_FOR_MARK = {"worked": "green", "missed": "amber", "hurt": "red"}
MAX_MOMENTS = 3
MAX_HEADLINE_CHARS = 40  # what the prompt asks for. A longer one is still shown, on an extra line
REAL_PAUSE_S = 3.0  # shorter pauses are normal, so the AI isn't told about them

# The prompt around it is in config.yaml. The order matters: the outcome and headline are shown as
# soon as they are written, while the rest is still coming.
ANSWER_FORMAT = (
    '{"outcome": "strong|partial|no_ask|no_deal|too_little", "headline": "", '
    '"moments": [{"line": 3, "mark": "worked|missed|hurt", "thoughts": ["<what they heard>", '
    '"<what it means to them>", "<what they decided>"]}], '
    '"next_time_trick": "label|ask_how_what|exact_numbers|hold_silence"}'
)

_OUTCOME_RE = re.compile(r'"outcome"\s*:\s*"([a-z_]+)"')
_HEADLINE_RE = re.compile(r'"headline"\s*:\s*("(?:[^"\\]|\\.)*")')


def instructions() -> str:
    return prompt("debrief", answer_format=ANSWER_FORMAT)


def call_payload(call: CallSession, shown: Optional[Tuple[str, str]] = None) -> str:
    """Who they are, and every line that was said, numbered. `shown` is the result already on screen."""
    sheet = call.sheet
    pauses = {t.turn_index: round(t.silence_before_s) for t in call.turns if t.silence_before_s >= REAL_PAUSE_S}
    lines: List[Dict[str, Any]] = []
    for number, item in enumerate(call.transcript, start=1):
        said_by_caller = item["who"] == "player"
        line = {"line": number, "who": "caller" if said_by_caller else sheet.name, "text": item["text"]}
        if said_by_caller and item.get("turn") in pauses:
            line["quiet_seconds_before"] = pauses[item["turn"]]
        elif item.get("silence_before_s", 0) >= REAL_PAUSE_S:
            line["quiet_seconds_before"] = round(item["silence_before_s"])
        lines.append(line)
    return json.dumps(
        {
            "other_person": {
                "name": sheet.name,
                "who": sheet.relation,
                "personality": sheet.personality,
                "what_moves_them": sheet.what_moves_them,
                "what_shuts_them_down": sheet.what_shuts_them_down,
                "usual_brush_off": sheet.polite_brush_off,
                "most_they_can_agree_to": sheet.authority_ceiling,
            },
            "transcript": lines,
            **({"already_shown": {"outcome": shown[0], "headline": shown[1]}} if shown else {}),
        },
        ensure_ascii=False,
    )


# ---------------------------------------------------------------------------
# Asking
# ---------------------------------------------------------------------------


def _result_so_far(text: str) -> Optional[Tuple[str, str]]:
    """The outcome and headline, once both are complete."""
    start = text.split('"moments"', 1)[0]
    outcome, headline = _OUTCOME_RE.search(start), _HEADLINE_RE.search(start)
    if not outcome or outcome.group(1) not in COLOR_FOR_OUTCOME:
        return None
    if outcome.group(1) == "too_little":
        return "too_little", ""
    try:
        words = str(json.loads(headline.group(1))).strip() if headline else ""
    except json.JSONDecodeError:
        return None
    return (outcome.group(1), words) if words else None


async def _read_once(
    ask: TextStreamer, model: ModelSettings, orders: str, payload: str, shown: List[Tuple[str, str]],
    on_result: Callable[[str, str], None], trace: Dict[str, Any],
) -> Dict[str, Any]:
    """
    One model's answer. While nothing is `shown` yet, the outcome and headline are passed on as soon as
    they are written, and that buys as much time again for the rest.
    """
    text, limit = "", model.timeout_seconds
    trace["tries"] = trace.get("tries", 0) + 1
    try:
        async with asyncio.timeout(limit) as clock, aclosing(ask(model, orders, payload)) as pieces:
            async for piece in pieces:
                text += piece
                found = None if shown else _result_so_far(text)
                if found is None:
                    continue
                shown.append(found)
                trace["result_by"] = model.model
                on_result(*found)
                if found[0] == "too_little":
                    return {}
                clock.reschedule(asyncio.get_running_loop().time() + limit)
        if not shown:
            raise ValueError("no outcome or headline in the answer")
        return safe_parse_json(text)
    finally:
        trace["raw_output"] = text


async def read_call(
    call: CallSession,
    settings: Settings,
    *,
    on_result: Callable[[str, str], None],
    stream: Optional[TextStreamer] = None,
    trace_out: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Calls `on_result(outcome, headline)` once, as soon as those two are written, and returns the whole
    answer when it is finished. The secondary model writes what the primary didn't: everything, or only
    the moments. It never changes a result the player has already seen.
    """
    if not call.player_spoke:
        on_result("too_little", "")
        return {}

    ask = stream or stream_text
    trace = trace_out if trace_out is not None else {}
    problems: List[str] = trace.setdefault("problems", [])
    shown: List[Tuple[str, str]] = []

    for model in (settings.debrief, settings.debrief_secondary):
        orders, payload = instructions(), call_payload(call, shown[0] if shown else None)
        if shown:
            orders += "\n\n" + prompt("debrief_finish")
        trace["prompt_input"] = payload
        try:
            answer = await _read_once(ask, model, orders, payload, shown, on_result, trace)
            if shown[0][0] == "too_little":
                return {}
            if _usable_moments(call, answer):
                trace["moments_by"] = model.model
                return answer
            problem = "no usable moments in the answer"
        except Exception as exc:
            problem = str(exc) or type(exc).__name__
        problems.append(f"{model.model}: {problem[:200]}")
        logger.warning("Reading the call, %s", problems[-1])
    return {}


# ---------------------------------------------------------------------------
# What the screens get
# ---------------------------------------------------------------------------


def _too_short_headline(call: CallSession) -> str:
    text = fixed_line("headlines.too_short", name=call.sheet.name)
    return text if len(text) <= MAX_HEADLINE_CHARS else fixed_line("headlines.too_short_long_name")


async def build_result(
    call: CallSession, outcome: str, headline: str, to_roman: Optional[TransliterateFn] = None
) -> Dict[str, Any]:
    if outcome == "too_little":
        text = _too_short_headline(call)
    else:
        text = " ".join((await ensure_roman(headline, to_roman)).split()).strip("\"'“” ").replace("'", "’")
        text = text if text[-1:] in (".", "?", "!") else text + "."
    return {
        "outcome": outcome,
        "color": COLOR_FOR_OUTCOME[outcome],
        "headline": text,
        "debrief_eligible": outcome != "too_little",
    }


def _trick(raw: Any) -> Optional[str]:
    key = str(raw or "").strip().lower()
    return key if key in TRICK_SLUGS else TRICK_DISPLAY_TO_SLUG.get(key)


def _usable_moments(call: CallSession, answer: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The moments that point at something the player really said, in the order they happened."""
    picked: Dict[int, Dict[str, Any]] = {}
    raw = answer.get("moments")
    for m in raw if isinstance(raw, list) else []:
        if not isinstance(m, dict) or len(picked) >= MAX_MOMENTS:
            continue
        number, mark, thoughts = m.get("line"), m.get("mark"), m.get("thoughts")
        if type(number) is not int or not 1 <= number <= len(call.transcript) or number in picked:
            continue
        said = call.transcript[number - 1]
        good = isinstance(thoughts, list) and len(thoughts) == 3 and all(isinstance(x, str) and x.strip() for x in thoughts)
        if said["who"] != "player" or not isinstance(mark, str) or mark not in COLOR_FOR_MARK or not good:
            continue
        picked[number] = {"turn_index": said["turn"], "mark": mark, "quote": said["text"], "thoughts": thoughts}
    return [m for _, m in sorted(picked.items())]


async def build_debrief(
    call: CallSession, answer: Dict[str, Any], outcome: str, to_roman: Optional[TransliterateFn] = None
) -> Optional[Dict[str, Any]]:
    """The moments with the player's real words, or None if there isn't a single usable one."""
    moments = [
        {
            "turn_index": m["turn_index"],
            "mark": COLOR_FOR_MARK[m["mark"]],
            "player_quote": await ensure_roman(m["quote"], to_roman),
            "thoughts": [await ensure_roman(x.strip(), to_roman) for x in m["thoughts"]],
        }
        for m in _usable_moments(call, answer)
    ]
    if not moments:
        return None
    return {"moments": moments, "next_time_trick": None if outcome == "strong" else _trick(answer.get("next_time_trick"))}
