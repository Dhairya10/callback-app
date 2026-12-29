"""
What the voice gets: only words and simple punctuation. The voice reads a row of dots out loud as
"ellipsis", and the AI likes to write them for a pause, so asking it not to isn't enough.
"""
from __future__ import annotations

import re
from contextlib import aclosing
from typing import Any, AsyncGenerator, AsyncIterator, Optional

# Letters, digits and Hindi vowel signs, which Python's \w leaves out
_LETTER = r"[\w\u0900-\u097F]"
_NOTE_WORDS = (
    "sigh|laugh|chuckl|giggl|smil|paus|silen|whisper|groan|gasp|cough|sniff|sob|cry|nod|shrug|"
    "clears|breath|soft|quiet|हँस|हंस|चुप|आह"
)
_BRACKETS_RE = re.compile(r"\([^()]{0,60}\)|\[[^\[\]]{0,60}\]")  # (sighs) [laughs]
_STARRED_NOTE_RE = re.compile(rf"\*[^*\n]{{0,20}}(?:{_NOTE_WORDS})[^*\n]{{0,40}}\*", re.IGNORECASE)
_LEFTOVERS_RE = re.compile(r"[*`#_~()\[\]\"“”„«»‘]")
_QUOTE_RE = re.compile(rf"(?<!{_LETTER})['’]|['’](?!{_LETTER})")
_RANGE_RE = re.compile(r"(?<=\d)\s*[–—]\s*(?=\d)")  # 10–12
_DASH_RE = re.compile(r"\s*(?:[–—―]+|-{2,})\s*|\s+-\s+")
_DOTS_RE = re.compile(r"\s*(?:…|\.\s?\.)[\s.…]*")
_STOPS = ".,?!।"
# What may still turn into one of the above with the next few letters, so it waits for them
_WAIT_RE = re.compile(r"(?:\([^()]{0,60}|\[[^\[\]]{0,60}|[\s.…,?!।–—―\-'\"’‘“”]+)$")


def _pause(match: "re.Match[str]") -> str:
    """Dots or a dash become the comma or full stop that belongs there."""
    text = match.string
    before, after = text[: match.start()].rstrip(), text[match.end() :]
    if not before:
        return ""
    if not after:
        hindi = "\u0900" <= before[-1] <= "\u097F" and before[-1] != "।"
        return "" if before[-1] in _STOPS else "।" if hindi else "."
    if after[0] in _STOPS:
        return ""
    if before[-1] in _STOPS:
        return " "
    return ". " if "A" <= after[0] <= "Z" else ", "


def _clean(text: str) -> str:
    text = _BRACKETS_RE.sub(" ", text)
    text = _STARRED_NOTE_RE.sub(" ", text)
    text = _LEFTOVERS_RE.sub("", text)
    text = _QUOTE_RE.sub("", text)
    text = _RANGE_RE.sub("-", text)
    text = _DOTS_RE.sub(_pause, text)
    text = _DASH_RE.sub(_pause, text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+(?=[.,?!।])", "", text)
    return re.sub(r",(?:\s*,)+", ",", text)


class SpeechCleaner:
    """Cleans a reply while it is being written. Hands on each part once it can't change any more."""

    def __init__(self) -> None:
        self._waiting = ""
        self._last = ""  # the last letter handed on, because what follows depends on it

    def _hand_on(self, text: str) -> str:
        out = _clean(self._last + text)[len(self._last) :]
        if not self._last:
            out = out.lstrip(" ,.।")
        self._last = out[-1:] or self._last
        return out

    def add(self, text: str) -> str:
        self._waiting += text
        tail = _WAIT_RE.search(self._waiting)
        ready = self._waiting[: tail.start()] if tail else self._waiting
        star = self._waiting.rfind("*")
        if self._waiting.count("*") % 2 and len(self._waiting) - star <= 60:
            ready = ready[:star]  # *sighs* isn't closed yet
        self._waiting = self._waiting[len(ready) :]
        return self._hand_on(ready) if ready else ""

    def finish(self) -> str:
        rest, self._waiting = self._waiting, ""
        return self._hand_on(rest).rstrip() if rest.strip() else ""


def speakable(text: str) -> str:
    """The same, for a line that is already complete."""
    cleaner = SpeechCleaner()
    return (cleaner.add(text or "") + cleaner.finish()).strip()


async def speakable_reply(chunks: AsyncGenerator[Any, None]) -> AsyncIterator[Any]:
    """
    Clean what the AI writes before anything else sees it: the voice, the character's own memory of the
    call, and our logs. Tool calls and the rest pass through untouched.
    """
    cleaner = SpeechCleaner()
    async with aclosing(chunks):  # if they are interrupted, stop the request too
        async for chunk in chunks:
            if isinstance(chunk, str):
                chunk = cleaner.add(chunk)
                if chunk:
                    yield chunk
                continue
            delta: Optional[Any] = getattr(chunk, "delta", None)
            if delta is not None and delta.content:
                delta.content = cleaner.add(delta.content)
            if delta is None or (delta.tool_calls and not delta.content):
                rest = cleaner.finish()  # the end of a sentence comes before what follows it
                if rest:
                    yield rest
            yield chunk
    rest = cleaner.finish()
    if rest:
        yield rest
