"""Text helpers: keep everything the player reads in English letters."""
from __future__ import annotations

import re
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TransliterateFn = Callable[[str], Awaitable[str]]

# Cleanup rules for Sarvam transliteration quirks observed in Tier-1 eval
_TRANSLIT_CLEANUP_RULES: List[Tuple[re.Pattern[str], str]] = [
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


async def ensure_roman(text: str, transliterate_fn: Optional[TransliterateFn] = None) -> str:
    """English letters only, whatever happens."""
    if not has_devanagari(text):
        return clean_roman_text(text)
    if transliterate_fn is not None:
        try:
            converted = await transliterate_fn(text)
            if converted:
                text = converted
        except Exception:
            pass
    return fallback_romanize(text)
