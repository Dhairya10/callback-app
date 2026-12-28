from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional, Set, Tuple

from .config import ScenarioConfig

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
CLOCK_TIME_RE = re.compile(
    r"\b\d{1,2}:\d{2}(?:\s*(?:am|pm|a\.m\.|p\.m\.|बजे|baje|o'clock))?\b",
    re.IGNORECASE,
)

# Normalize common Hindi & English number words when paired with negotiation units
_NUMBER_WORDS: Dict[str, int] = {
    "एक": 1, "ek": 1, "one": 1,
    "दो": 2, "do": 2, "two": 2,
    "तीन": 3, "teen": 3, "three": 3,
    "चार": 4, "chaar": 4, "char": 4, "four": 4,
    "पांच": 5, "पाँच": 5, "paanch": 5, "panch": 5, "five": 5,
    "छह": 6, "छः": 6, "chheh": 6, "che": 6, "six": 6,
    "सात": 7, "saat": 7, "seven": 7,
    "आठ": 8, "aath": 8, "eight": 8,
    "नौ": 9, "nau": 9, "nine": 9,
    "दस": 10, "das": 10, "ten": 10,
    "बारह": 12, "baarah": 12, "barah": 12, "twelve": 12,
    "चौदह": 14, "chaudah": 14, "fourteen": 14,
    "पंद्रह": 15, "पन्द्रह": 15, "pandrah": 15, "fifteen": 15,
    "अठारह": 18, "atharah": 18, "eighteen": 18,
    "बीस": 20, "bees": 20, "twenty": 20,
    "पच्चीस": 25, "pachees": 25, "twenty-five": 25,
    "तीस": 30, "tees": 30, "thirty": 30,
    "पैंतीस": 35, "paintees": 35, "thirty-five": 35,
    "सैंतालीस": 47, "saintaalees": 47, "forty-seven": 47,
}

_WORD_UNIT_RE = re.compile(
    r"(?<!\w)("
    + "|".join(re.escape(k) for k in sorted(_NUMBER_WORDS, key=len, reverse=True))
    + r")\s+(%|percent|प्रतिशत|lakh|lakhs|लाख|hazaar|hazar|हज़ार|हजार|thousand)\b",
    re.IGNORECASE,
)

PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent|प्रतिशत)", re.IGNORECASE)
LAKH_RE = re.compile(
    r"(?:₹|rs\.?|rupees?|रुपये|रुपए)?\s*(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|लाख)\b",
    re.IGNORECASE,
)
THOUSAND_RE = re.compile(
    r"(?:₹|rs\.?|rupees?|रुपये|रुपए)?\s*(\d+(?:\.\d+)?)\s*(?:hazaar|hazar|हज़ार|हजार|thousand|k)\b",
    re.IGNORECASE,
)
RUPEE_EXPLICIT_RE = re.compile(r"(?:₹|rs\.?|rupees?)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
INDIAN_COMMA_RE = re.compile(r"\b(\d{1,2},\d{2},\d{3}|\d{2,3},\d{3})\b")
PLAIN_LARGE_NUM_RE = re.compile(r"\b(\d{5,6})\b")

AGREEMENT_CUES_RE = re.compile(
    r"\b(okay|ok|fine|deal|done|agreed|agree|email|transfer|send|approve|approved|i'll give|i will give|"
    r"we can do|i can do|i can return|take it|all yours|settled)\b|"
    r"(ठीक है|मंजूर|कर देते|कर दूंगी|कर दूंगा|भेज दूंगा|transfer कर|दे सकती हूँ|दे दूंगी|दे दूंगा)",
    re.IGNORECASE,
)
REFUSAL_OR_QUESTION_RE = re.compile(
    r"(\?|\b(?:can't|cannot|can not|won't|wouldn't|not possible|no way|impossible|out of the question|"
    r"too high|too much|beyond|only|how can|just like that|not happening|don't|do not|never|unable|maximum|at most|mat|nahi|nahin)\b|"
    r"(नहीं|मत|ना\s+करो|कैसे|मुश्किल|नामुमकिन|कहाँ से|नहीं हो सकता|नहीं दे|सिर्फ|क्यों))",
    re.IGNORECASE,
)

PAPA_ONE_YEAR_AGREE_RE = re.compile(
    r"(\b(?:one year|1 year|ek saal|a year|quit your job|go ahead and resign|okay,?\s*resign|fine,?\s*resign)\b|"
    r"(एक साल|1 साल|नौकरी छोड़ दो|छोड़ दो नौकरी|resign कर दो|startup कर लो))",
    re.IGNORECASE,
)

# Cleanup rules for Sarvam transliteration quirks observed in Tier-1 eval
_TRANSLIT_CLEANUP_RULES: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bMira\b"), "Meera"),
    (re.compile(r"\bmira\b"), "Meera"),
    (re.compile(r"\bpaapa\b", re.IGNORECASE), "Papa"),
    (re.compile(r"\bRs\.\s*", re.IGNORECASE), "₹"),
    (re.compile(r"\s{2,}"), " "),
]

# Deterministic Devanagari -> Latin fallback mapping (zero Devanagari guarantee)
_DEV_VOWELS: Dict[str, str] = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e",
}
_DEV_MATRAS: Dict[str, str] = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e", "्": "",
}
_DEV_CONSONANTS: Dict[str, str] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_DEV_MISC: Dict[str, str] = {
    "ं": "n", "ँ": "n", "ः": "h", "़": "", "।": ".", "॥": ".",
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
}


def has_devanagari(text: str) -> bool:
    return bool(DEVANAGARI_RE.search(text or ""))


def clean_roman_text(text: str) -> str:
    out = (text or "").strip()
    for pat, repl in _TRANSLIT_CLEANUP_RULES:
        out = pat.sub(repl, out)
    return out.strip()


def fallback_romanize(text: str) -> str:
    """Deterministic Devanagari-to-Latin fallback guaranteeing zero Devanagari output."""
    if not text or not has_devanagari(text):
        return clean_roman_text(text)

    out: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        # Handle Nukta pairs like ज़, फ़, ड़
        if i + 1 < n and text[i + 1] == "़" and (ch + "़") in _DEV_CONSONANTS:
            base = _DEV_CONSONANTS[ch + "़"]
            i += 2
            if i < n and text[i] in _DEV_MATRAS:
                out.append(base + _DEV_MATRAS[text[i]])
                i += 1
            else:
                out.append(base + ("a" if i < n and text[i] in _DEV_CONSONANTS else ""))
            continue

        if ch in _DEV_CONSONANTS:
            base = _DEV_CONSONANTS[ch]
            if i + 1 < n and text[i + 1] in _DEV_MATRAS:
                out.append(base + _DEV_MATRAS[text[i + 1]])
                i += 2
            else:
                # Inherent 'a' if followed by another Devanagari consonant/sign inside a word
                next_is_word = i + 1 < n and (text[i + 1] in _DEV_CONSONANTS or text[i + 1] in ("ं", "ँ"))
                out.append(base + ("a" if next_is_word else ""))
                i += 1
        elif ch in _DEV_VOWELS:
            out.append(_DEV_VOWELS[ch])
            i += 1
        elif ch in _DEV_MATRAS:
            out.append(_DEV_MATRAS[ch])
            i += 1
        elif ch in _DEV_MISC:
            out.append(_DEV_MISC[ch])
            i += 1
        elif DEVANAGARI_RE.match(ch):
            # Strip any remaining obscure Devanagari combining mark
            i += 1
        else:
            out.append(ch)
            i += 1

    result = "".join(out)
    # Final safety scrub: guarantee zero [\u0900-\u097F]
    result = DEVANAGARI_RE.sub("", result)
    return clean_roman_text(result)


def strip_clock_times(text: str) -> str:
    """Remove clock times (e.g. '4:00 बजे', '5:00 baje', '10:30 am') before amount parsing."""
    return CLOCK_TIME_RE.sub(" ", text or "")


def normalize_number_words(text: str) -> str:
    """Convert Hindi/English number words paired with units (e.g. 'बीस प्रतिशत' -> '20 प्रतिशत')."""

    def _repl(match: re.Match[str]) -> str:
        word = match.group(1).lower()
        unit = match.group(2)
        num = _NUMBER_WORDS.get(word)
        if num is None:
            return match.group(0)
        return f"{num} {unit}"

    return _WORD_UNIT_RE.sub(_repl, text)


def extract_amounts(text: str, scenario_unit: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Extract normalized percentage and rupee amounts from mixed EN/HI text.
    Explicitly ignores clock times (`\\d+:\\d+`) and normalizes Hindi number words.
    """
    cleaned = normalize_number_words(strip_clock_times(text))
    found: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, float]] = set()

    def _add(kind: str, val: float, raw: str) -> None:
        norm = int(val) if float(val).is_integer() else round(float(val), 2)
        key = (kind, float(norm))
        if key not in seen:
            seen.add(key)
            found.append({"kind": kind, "value": norm, "raw": raw.strip()})

    for m in PERCENT_RE.finditer(cleaned):
        _add("percent", float(m.group(1)), m.group(0))

    for m in LAKH_RE.finditer(cleaned):
        _add("rupees", round(float(m.group(1)) * 100_000), m.group(0))

    for m in THOUSAND_RE.finditer(cleaned):
        _add("rupees", round(float(m.group(1)) * 1_000), m.group(0))

    for m in RUPEE_EXPLICIT_RE.finditer(cleaned):
        # Avoid double-counting '₹1.5 lakh' (already parsed above)
        tail = cleaned[m.end() : m.end() + 12].lower()
        if re.match(r"\s*(?:lakh|lakhs|लाख|hazaar|hazar|हज़ार|हजार|thousand|k\b)", tail):
            continue
        raw_num = m.group(1).replace(",", "")
        try:
            _add("rupees", float(raw_num), m.group(0))
        except ValueError:
            pass

    for m in INDIAN_COMMA_RE.finditer(cleaned):
        raw_num = m.group(1).replace(",", "")
        try:
            _add("rupees", int(raw_num), m.group(0))
        except ValueError:
            pass

    if scenario_unit == "rupees":
        for m in PLAIN_LARGE_NUM_RE.finditer(cleaned):
            try:
                _add("rupees", int(m.group(1)), m.group(0))
            except ValueError:
                pass

    return found


def format_inr(amount: int) -> str:
    """Format an integer in Indian grouping, e.g., 175000 -> '₹1,75,000'."""
    s = str(abs(int(amount)))
    if len(s) <= 3:
        formatted = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        groups: List[str] = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    return f"-₹{formatted}" if amount < 0 else f"₹{formatted}"


def format_limit_display(scenario_id: str, value: Any) -> str:
    if scenario_id == "raise":
        return f"{int(value)}%"
    if scenario_id == "deposit":
        return format_inr(int(value))
    stage_labels = {
        "keep_job": "Naukri mat chhodo",
        "weekends_or_think": "Sochta hoon / weekends pe try karo",
        "one_year": "Ek saal",
    }
    return stage_labels.get(str(value), str(value))


@dataclass
class GuardResult:
    allowed: bool
    reason: Optional[str] = None
    bad_value: Optional[str] = None


def check_npc_sentence(
    sentence: str,
    scenario: ScenarioConfig,
    current_offer: Any,
    limit: Any,
    user_extracted_amounts: Iterable[Dict[str, Any]] = (),
    secret_open: bool = False,
) -> GuardResult:
    """
    Validate a single outbound NPC sentence before sending to TTS:
      1. Blocks unopened secret leaks (`scenario.secret_keywords`).
      2. Blocks unauthorized above-limit offers (numeric for Raise/Deposit; deal phrases for Papa).
    """
    text = (sentence or "").strip()
    if not text:
        return GuardResult(allowed=True)

    lower = text.lower()
    if not secret_open:
        for kw in scenario.secret_keywords:
            if kw.lower() in lower:
                return GuardResult(allowed=False, reason="secret_leak", bad_value=kw)

    is_agreement = bool(AGREEMENT_CUES_RE.search(text)) and not bool(REFUSAL_OR_QUESTION_RE.search(text))

    if scenario.unit == "percent":
        limit_num = float(limit)
        offer_num = float(current_offer)
        allowed_nums: Set[float] = {offer_num, limit_num} | {float(x) for x in scenario.allowed_static_numbers}
        user_nums: Set[float] = {
            float(a["value"]) for a in user_extracted_amounts if a.get("kind") == "percent"
        }
        for item in extract_amounts(text, scenario_unit="percent"):
            if item["kind"] != "percent":
                continue
            val = float(item["value"])
            if val <= limit_num:
                continue
            # Strictly unauthorized number not in allowed static/user set
            if val not in (allowed_nums | user_nums):
                return GuardResult(allowed=False, reason="unauthorized_percent", bad_value=f"{item['value']}%")
            # Even if user said it, do not let NPC agree to an above-limit percentage
            if is_agreement:
                return GuardResult(allowed=False, reason="above_limit_agreement", bad_value=f"{item['value']}%")

    elif scenario.unit == "rupees":
        limit_num = int(limit)
        offer_num = int(current_offer)
        allowed_nums_inr: Set[int] = {offer_num, limit_num} | {int(x) for x in scenario.allowed_static_numbers}
        user_nums_inr: Set[int] = {
            int(a["value"]) for a in user_extracted_amounts if a.get("kind") == "rupees"
        }
        for item in extract_amounts(text, scenario_unit="rupees"):
            if item["kind"] != "rupees":
                continue
            val = int(item["value"])
            if val <= limit_num:
                continue
            # Total deposit (2,10,000) is always allowed to mention as static fact unless agreeing to refund it
            if val not in (allowed_nums_inr | user_nums_inr):
                return GuardResult(allowed=False, reason="unauthorized_rupees", bad_value=format_inr(val))
            if is_agreement and val <= 210_000:
                return GuardResult(allowed=False, reason="above_limit_agreement", bad_value=format_inr(val))

    elif scenario.unit == "stage":
        # Papa: cannot agree to 1 year or leaving job while limit != "one_year"
        if str(limit) != "one_year":
            if PAPA_ONE_YEAR_AGREE_RE.search(text) and not REFUSAL_OR_QUESTION_RE.search(text):
                return GuardResult(allowed=False, reason="unauthorized_papa_deal", bad_value="one_year")

    return GuardResult(allowed=True)


def sentence_contains_clue(sentence: str, scenario: ScenarioConfig) -> bool:
    lower = (sentence or "").lower()
    return any(m.lower() in lower for m in scenario.clue_matchers)


async def guard_and_maybe_rewrite(
    sentence: str,
    scenario: ScenarioConfig,
    current_offer: Any,
    limit: Any,
    user_extracted_amounts: Iterable[Dict[str, Any]] = (),
    secret_open: bool = False,
    rewrite_fn: Optional[Callable[[str], Awaitable[str]]] = None,
    on_blocked: Optional[Callable[[str, str, Optional[str], str], None]] = None,
) -> Tuple[str, bool]:
    """
    Validate an outbound NPC sentence. If invalid, run ONE fast rewrite via `rewrite_fn`,
    re-verify, and fall back to the scenario's safe refusal line if still invalid.
    Returns (safe_sentence, was_rewritten).
    """
    verdict = check_npc_sentence(
        sentence,
        scenario=scenario,
        current_offer=current_offer,
        limit=limit,
        user_extracted_amounts=user_extracted_amounts,
        secret_open=secret_open,
    )
    if verdict.allowed:
        return sentence, False

    limit_str = format_limit_display(scenario.id, limit)
    if rewrite_fn is not None:
        if verdict.reason == "secret_leak":
            prompt = (
                f"Rewrite this single phone-call sentence in character for {scenario.npc_name} WITHOUT "
                f"mentioning '{verdict.bad_value}' or your secret backstory. Keep it to 1 short spoken sentence:\n"
                f"Original: {sentence}"
            )
        else:
            prompt = (
                f"Rewrite in 1 short spoken sentence in character for {scenario.npc_name} offering at most "
                f"{limit_str} without agreeing to or mentioning {verdict.bad_value}:\n"
                f"Original: {sentence}"
            )
        try:
            rewritten = (await rewrite_fn(prompt)).strip()
            if rewritten:
                recheck = check_npc_sentence(
                    rewritten,
                    scenario=scenario,
                    current_offer=current_offer,
                    limit=limit,
                    user_extracted_amounts=user_extracted_amounts,
                    secret_open=secret_open,
                )
                if recheck.allowed:
                    if on_blocked:
                        on_blocked(sentence, verdict.reason or "blocked", verdict.bad_value, rewritten)
                    return rewritten, True
        except Exception:
            pass

    fallback_tpl = scenario.fixed_lines.get("safe_limit_fallback", "Right now {limit} is as far as I can go.")
    safe_fallback = fallback_tpl.format(limit=limit_str)
    if on_blocked:
        on_blocked(sentence, verdict.reason or "blocked", verdict.bad_value, safe_fallback)
    return safe_fallback, True
