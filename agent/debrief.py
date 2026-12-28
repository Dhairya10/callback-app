from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from .config import ScenarioConfig, Settings, TRICK_DISPLAY_TO_SLUG, TRICK_SLUGS
from .guard import clean_roman_text, fallback_romanize, has_devanagari
from .session import CallSession, TurnRecord

logger = logging.getLogger("callback.debrief")

TransliterateFn = Callable[[str], Awaitable[str]]

DEBRIEF_SYSTEM_PROMPT = """You are selecting debrief moments from a voice negotiation call log.
You NEVER invent or rewrite the player's quote — code attaches the real quote from `turn_index`.

Return STRICT JSON matching this exact schema:
{
  "moments": [
    {
      "turn_index": 2,
      "thoughts": ["<what they heard>", "<what it means>", "<what they decided>"]
    }
  ],
  "next_time_trick": "label" | "ask_how_what" | "exact_numbers" | "hold_silence" | null
}

Rules:
- Pick between 1 and 3 moments from the provided candidate turns, in strictly ascending `turn_index` order.
- Always include at least 1 positive ("worked") moment (`net_delta > 0`) if one exists in the candidate turns.
- If `missed_clue_turn` is set (secret stayed locked), you MUST include that `turn_index` and its thoughts MUST NOT reveal the unopened secret.
- Lightly tidy each turn's `thought_raw` into 3 short, punchy strings (3-14 words each) in English letters ONLY (Romanized Hindi is fine for Papa; NEVER Devanagari).
- Never mention trust, patience, scores, rules, or tricks inside `thoughts`.
- If `outcome == "strong"`, set `next_time_trick` to null.
- Otherwise pick ONE slug from ["label", "ask_how_what", "exact_numbers", "hold_silence"] that would have helped most.
"""

_DOUBLE_TRICK_TO_SLUG = {
    "label_feeling": "label",
    "ask_how_what": "ask_how_what",
    "exact_numbers": "exact_numbers",
    "hold_silence": "hold_silence",
}


def safe_parse_json(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else {}
            except json.JSONDecodeError:
                pass
    return {}


def _thought_impact(turn: TurnRecord) -> str:
    tr = turn.thought_raw if isinstance(turn.thought_raw, dict) else {}
    imp = str(tr.get("impact", "neutral")).strip().lower()
    return imp if imp in ("worked", "hurt", "missed_clue", "neutral") else "neutral"


def is_missed_clue_turn(turn: TurnRecord, secret_state: str) -> bool:
    if secret_state == "OPEN":
        return False
    if turn.clue_dropped_just_before and "ask_about_clue" not in turn.judge_flags:
        return True
    return _thought_impact(turn) == "missed_clue"


def filter_candidate_turns(session: CallSession) -> List[TurnRecord]:
    """
    Spec §6.2 candidate filter (supports both `rules_judge` and `llm_tools` modes):
      - Exclude turns with < 3 words unless explicit `accept_offer` or `abusive`
      - In `rules_judge` mode: exclude `net_delta == 0` unless `is_missed_clue`
      - In `llm_tools` mode (where deltas are 0): include turns with non-neutral background `thought_raw.impact`
        (or any substantive >=4-word turn with a thought if all impacts were neutral)
    """
    has_any_deltas = any(t.net_delta != 0 for t in session.turns)
    candidates: List[TurnRecord] = []
    for t in session.turns:
        words = [w for w in (t.user_raw or "").strip().split() if w]
        is_special = "accept_offer" in t.judge_flags or "abusive" in t.judge_flags
        if len(words) < 3 and not is_special:
            continue
        missed_clue = is_missed_clue_turn(t, session.secret_state)
        if has_any_deltas or session.engine_mode == "rules_judge":
            if t.net_delta == 0 and not missed_clue:
                continue
        else:
            impact = _thought_impact(t)
            if impact == "neutral" and not missed_clue:
                continue
        candidates.append(t)
    return candidates


def normalize_trick_slug(raw: Any, scenario: ScenarioConfig, outcome: Optional[str]) -> Optional[str]:
    if outcome == "strong":
        return None
    if isinstance(raw, str):
        key = raw.strip().lower()
        if key in TRICK_SLUGS:
            return key
        if key in TRICK_DISPLAY_TO_SLUG:
            return TRICK_DISPLAY_TO_SLUG[key]
    return _DOUBLE_TRICK_TO_SLUG.get(scenario.double_trick, "ask_how_what")


def _mark_for_turn(turn: TurnRecord, secret_state: str) -> str:
    if is_missed_clue_turn(turn, secret_state):
        return "amber"
    if turn.net_delta > 0:
        return "green"
    if turn.net_delta < 0:
        return "red"
    impact = _thought_impact(turn)
    if impact == "worked":
        return "green"
    if impact == "missed_clue":
        return "amber"
    return "red"


def _thoughts_from_saved(turn: TurnRecord) -> Optional[List[str]]:
    tr = turn.thought_raw
    if not isinstance(tr, dict):
        return None
    vals = [str(tr.get("heard", "")).strip(), str(tr.get("means", "")).strip(), str(tr.get("decided", "")).strip()]
    if all(vals):
        return vals
    return None


def _scrub_secret_leak(thoughts: List[str], turn: TurnRecord, scenario: ScenarioConfig, secret_state: str) -> List[str]:
    if secret_state == "OPEN":
        return thoughts
    saved = _thoughts_from_saved(turn) or [
        "They moved right past what I just hinted.",
        "I'm not opening up about that unless they ask.",
        "Better to keep my guard up for now.",
    ]
    cleaned: List[str] = []
    for idx, line in enumerate(thoughts):
        lower = line.lower()
        if any(kw.lower() in lower for kw in scenario.secret_keywords):
            fallback_line = saved[idx] if idx < len(saved) else saved[-1]
            if any(kw.lower() in fallback_line.lower() for kw in scenario.secret_keywords):
                fallback_line = "I'm not getting into that right now."
            cleaned.append(fallback_line)
        else:
            cleaned.append(line)
    return cleaned


async def _ensure_roman_text(text: str, transliterate_fn: Optional[TransliterateFn]) -> str:
    if not text:
        return ""
    if not has_devanagari(text):
        return clean_roman_text(text)
    if transliterate_fn is not None:
        try:
            converted = await transliterate_fn(text)
            if converted and not has_devanagari(converted):
                return clean_roman_text(converted)
            if converted:
                text = converted
        except Exception as exc:
            logger.warning("Sarvam transliteration fallback triggered: %s", exc)
    return fallback_romanize(text)


def deterministic_fallback_selection(
    session: CallSession,
    scenario: ScenarioConfig,
    candidates: List[TurnRecord],
) -> Optional[Dict[str, Any]]:
    """
    Spec §6.5 deterministic fallback when GPT-6.3 Astra times out or errors.
    Picks up to 3 candidate turns (best positive, missed clue, worst negative) using saved `thought_raw`.
    Returns None ONLY if `thought_raw` is missing on all candidate turns.
    """
    with_thoughts = [t for t in candidates if _thoughts_from_saved(t) is not None]
    if not with_thoughts:
        return None

    chosen: List[TurnRecord] = []
    chosen_ids: set[int] = set()

    def _pick(t: Optional[TurnRecord]) -> None:
        if t is not None and t.turn_index not in chosen_ids and len(chosen) < 3:
            chosen.append(t)
            chosen_ids.add(t.turn_index)

    # 1. Best positive turn
    positives = [t for t in with_thoughts if _mark_for_turn(t, session.secret_state) == "green"]
    if positives:
        _pick(max(positives, key=lambda t: (t.net_delta, t.turn_index)))

    # 2. Missed clue turn if secret stayed locked
    missed = [t for t in with_thoughts if is_missed_clue_turn(t, session.secret_state)]
    if missed:
        _pick(missed[0])

    # 3. Worst negative turn
    negatives = [t for t in with_thoughts if _mark_for_turn(t, session.secret_state) == "red"]
    if negatives:
        _pick(min(negatives, key=lambda t: (t.net_delta, -t.turn_index)))

    # Fill up to 3 by magnitude if still slots left
    for t in sorted(with_thoughts, key=lambda x: abs(x.delta_trust) + abs(x.delta_patience), reverse=True):
        _pick(t)

    chosen.sort(key=lambda t: t.turn_index)
    return {
        "moments": [
            {"turn_index": t.turn_index, "thoughts": _thoughts_from_saved(t)}
            for t in chosen
        ],
        "next_time_trick": normalize_trick_slug(None, scenario, session.outcome),
    }


async def validate_and_hydrate_debrief(
    session: CallSession,
    scenario: ScenarioConfig,
    candidates: List[TurnRecord],
    raw_parsed: Dict[str, Any],
    transliterate_fn: Optional[TransliterateFn] = None,
) -> Optional[Dict[str, Any]]:
    """
    Enforce all Spec §6.4 invariants and run the Zero-Devanagari transliteration gate.
    """
    if not candidates:
        return {
            "moments": [],
            "next_time_trick": normalize_trick_slug(raw_parsed.get("next_time_trick"), scenario, session.outcome),
        }

    cand_by_idx = {t.turn_index: t for t in candidates}
    raw_moments = raw_parsed.get("moments")
    selected: Dict[int, List[str]] = {}

    if isinstance(raw_moments, list):
        for m in raw_moments:
            if not isinstance(m, dict):
                continue
            tidx = m.get("turn_index", m.get("turn"))
            if not isinstance(tidx, int) or tidx not in cand_by_idx or tidx in selected:
                continue
            thoughts = m.get("thoughts")
            if (
                isinstance(thoughts, list)
                and len(thoughts) == 3
                and all(isinstance(x, str) and x.strip() for x in thoughts)
            ):
                selected[tidx] = [x.strip() for x in thoughts]
            else:
                saved = _thoughts_from_saved(cand_by_idx[tidx])
                if saved:
                    selected[tidx] = saved
            if len(selected) >= 3:
                break

    # If model returned nothing usable, fall back to deterministic selection
    if not selected:
        fb = deterministic_fallback_selection(session, scenario, candidates)
        if fb is None:
            return None
        for m in fb["moments"]:
            selected[m["turn_index"]] = m["thoughts"]

    # Invariant 1: Guarantee at least one positive ("green") moment if one exists
    positives = [t for t in candidates if _mark_for_turn(t, session.secret_state) == "green"]
    if positives and not any(_mark_for_turn(cand_by_idx[i], session.secret_state) == "green" for i in selected):
        best_pos = max(positives, key=lambda t: t.net_delta)
        pos_thoughts = _thoughts_from_saved(best_pos) or [
            "That landed well with me.",
            "They are actually listening instead of pushing.",
            "I can give them a little more room here.",
        ]
        if len(selected) >= 3:
            # Swap out weakest non-amber moment
            removable = [
                i for i in selected if _mark_for_turn(cand_by_idx[i], session.secret_state) != "amber"
            ]
            victim = min(
                removable or list(selected.keys()),
                key=lambda i: abs(cand_by_idx[i].delta_trust) + abs(cand_by_idx[i].delta_patience),
            )
            del selected[victim]
        selected[best_pos.turn_index] = pos_thoughts

    # Invariant 2: Guarantee missed-clue ("amber") turn when secret stayed locked
    missed_turns = [t for t in candidates if is_missed_clue_turn(t, session.secret_state)]
    if missed_turns and not any(t.turn_index in selected for t in missed_turns):
        mt = missed_turns[0]
        mt_thoughts = _thoughts_from_saved(mt) or [
            "I dropped a hint, and they moved right past it.",
            "If they don't ask, I'm not going to open up.",
            "I'll stay guarded on this.",
        ]
        if len(selected) >= 3:
            # Prefer replacing a red turn, preserving at least one green turn
            reds = [i for i in selected if _mark_for_turn(cand_by_idx[i], session.secret_state) == "red"]
            victim = min(
                reds or list(selected.keys()),
                key=lambda i: abs(cand_by_idx[i].delta_trust) + abs(cand_by_idx[i].delta_patience),
            )
            del selected[victim]
        selected[mt.turn_index] = mt_thoughts

    # Hydrate moments in chronological order + Zero-Devanagari gate
    hydrated: List[Dict[str, Any]] = []
    for tidx in sorted(selected.keys())[:3]:
        turn = cand_by_idx[tidx]
        mark = _mark_for_turn(turn, session.secret_state)
        raw_thoughts = _scrub_secret_leak(selected[tidx], turn, scenario, session.secret_state)

        quote_src = turn.user_roman if turn.user_roman else turn.user_raw
        player_quote = await _ensure_roman_text(quote_src, transliterate_fn)
        roman_thoughts = [await _ensure_roman_text(line, transliterate_fn) for line in raw_thoughts]

        hydrated.append(
            {
                "turn_index": tidx,
                "mark": mark,
                "player_quote": player_quote,
                "thoughts": roman_thoughts,
            }
        )

    next_trick = normalize_trick_slug(raw_parsed.get("next_time_trick"), scenario, session.outcome)
    return {"moments": hydrated, "next_time_trick": next_trick}


def _build_debrief_user_prompt(
    session: CallSession,
    scenario: ScenarioConfig,
    candidates: List[TurnRecord],
) -> str:
    missed_turns = [t.turn_index for t in candidates if is_missed_clue_turn(t, session.secret_state)]
    payload = {
        "scenario": scenario.internal_name,
        "npc_name": scenario.npc_name,
        "player_character": session.character,
        "outcome": session.outcome,
        "secret_unlocked": session.secret_state == "OPEN",
        "missed_clue_turn": missed_turns[0] if missed_turns else None,
        "candidate_turns": [
            {
                "turn_index": t.turn_index,
                "user_quote": t.user_roman or t.user_raw,
                "npc_reply": t.npc_raw,
                "judge_flags": t.judge_flags,
                "net_delta": t.net_delta,
                "is_missed_clue": is_missed_clue_turn(t, session.secret_state),
                "thought_raw": t.thought_raw,
            }
            for t in candidates
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


async def _call_gpt_debrief(
    session: CallSession,
    scenario: ScenarioConfig,
    settings: Settings,
    candidates: List[TurnRecord],
) -> Dict[str, Any]:
    from openai import AsyncOpenAI  # type: ignore

    client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    user_prompt = _build_debrief_user_prompt(session, scenario, candidates)
    resp = await asyncio.wait_for(
        client.responses.create(
            model=settings.debrief.model,
            instructions=DEBRIEF_SYSTEM_PROMPT,
            input=user_prompt,
            reasoning={"effort": settings.debrief.effort},
            max_output_tokens=4096,
            store=False,
        ),
        timeout=settings.debrief.timeout_seconds,
    )
    text = getattr(resp, "output_text", None) or ""
    return safe_parse_json(text)


async def generate_debrief(
    session: CallSession,
    scenario: ScenarioConfig,
    settings: Settings,
    transliterate_fn: Optional[TransliterateFn] = None,
    llm_caller: Optional[Callable[[], Awaitable[Dict[str, Any]]]] = None,
    trace_out: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """
    Generate, validate, and transliterate the debrief payload.
    Returns `(debrief_dict_or_none, fallback_used)`.
    Returns `(None, True)` only when both LLM failed AND `thought_raw` is missing on all candidate turns.
    """
    candidates = filter_candidate_turns(session)
    prompt_input = _build_debrief_user_prompt(session, scenario, candidates) if candidates else ""
    if trace_out is not None:
        trace_out["prompt_input"] = prompt_input
        trace_out["raw_output"] = {}

    if not candidates:
        return (
            {
                "moments": [],
                "next_time_trick": normalize_trick_slug(None, scenario, session.outcome),
            },
            False,
        )

    fallback_used = False
    parsed: Dict[str, Any] = {}
    try:
        if llm_caller is not None:
            parsed = await asyncio.wait_for(llm_caller(), timeout=settings.debrief.timeout_seconds)
        else:
            parsed = await _call_gpt_debrief(session, scenario, settings, candidates)
        if trace_out is not None:
            trace_out["raw_output"] = parsed if isinstance(parsed, dict) else {}
        if not isinstance(parsed, dict) or not parsed.get("moments"):
            fallback_used = True
    except Exception as exc:
        logger.warning("Debrief LLM failed or timed out (%s); using deterministic fallback", exc)
        if trace_out is not None:
            trace_out["error"] = str(exc)
        fallback_used = True

    if fallback_used:
        fb = deterministic_fallback_selection(session, scenario, candidates)
        if fb is None:
            return None, True
        parsed = fb

    hydrated = await validate_and_hydrate_debrief(
        session=session,
        scenario=scenario,
        candidates=candidates,
        raw_parsed=parsed,
        transliterate_fn=transliterate_fn,
    )
    if hydrated is None:
        return None, True
    return hydrated, fallback_used
