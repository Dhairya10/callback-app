"""LiveKit plumbing shared by both kinds of call."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from typing import Any, AsyncIterable, Callable, Dict, Optional, Tuple

from livekit import rtc
from livekit.agents import inference
from livekit.plugins import openai as lk_openai
from livekit.plugins import sarvam

from .config import Settings

logger = logging.getLogger("callback.rtc")

MIC_PUBLISH_TIMEOUT_S = 45.0
MAX_RPC_BYTES = 14_000  # LiveKit allows 15 KB


async def send_rpc(room: rtc.Room, method: str, payload: Dict[str, Any]) -> bool:
    """Send to the browser. False if it isn't there or didn't answer."""
    remotes = list(getattr(room, "remote_participants", {}).values())
    if not remotes:
        return False
    try:
        await room.local_participant.perform_rpc(
            destination_identity=remotes[0].identity,
            method=method,
            payload=json.dumps(payload, ensure_ascii=False),
            response_timeout=5.0,
        )
        return True
    except Exception as exc:
        logger.debug("RPC %s failed: %s", method, exc)
        return False


async def wait_for_player_audio(room: rtc.Room, timeout_s: float = MIC_PUBLISH_TIMEOUT_S) -> bool:
    """Wait until the browser publishes its mic."""
    if getattr(room, "name", "") == "console-room":
        return True

    def has_audio() -> bool:
        return any(
            pub.kind == rtc.TrackKind.KIND_AUDIO
            for p in room.remote_participants.values()
            for pub in p.track_publications.values()
        )

    if has_audio():
        return True
    ready = asyncio.Event()

    def check(*_args: Any) -> None:
        if has_audio():
            ready.set()

    events = ("track_subscribed", "track_published", "participant_connected")
    for name in events:
        room.on(name, check)
    try:
        await asyncio.wait_for(ready.wait(), timeout=timeout_s)
        return True
    except asyncio.TimeoutError:
        return False
    finally:
        for name in events:
            room.off(name, check)


def message_text(message: Any) -> str:
    content = getattr(message, "text_content", None)
    if callable(content):
        content = content()
    if isinstance(content, str):
        return content.strip()
    raw = getattr(message, "content", "")
    if isinstance(raw, list):
        return " ".join(str(p) for p in raw if isinstance(p, str)).strip()
    return str(raw or "").strip()


def build_stt(settings: Settings) -> Any:
    return sarvam.STTRealtime(
        model=settings.stt.model,
        language=settings.stt.language,
        mode=settings.stt.mode,
        stream_type=settings.stt.stream_type,
        sample_rate=16000,
        endpointing="vad",
        vad_min_silence_ms=settings.silence.vad_min_silence_ms,
        vad_min_speech_ms=80,
        vad_sot_threshold=0.5,
    )


def build_turn_taking(settings: Settings) -> Dict[str, Any]:
    """
    Let people finish. LiveKit Cloud listens for whether they sound done, so a pause to think isn't
    taken as the end. Its local copy needs over 300 MB, too much for our server, so if the cloud can't
    be reached a turn simply ends after `min_delay`.
    """
    turns = settings.turns
    detector: Any = None
    if turns.smart_end_of_turn:
        try:
            detector = inference.TurnDetector(
                version="v1",
                local_fallback=False,
                # LiveKit's own cut-off for Hindi is 0.63, which made finished Hinglish lines wait too.
                unlikely_threshold=turns.finished_score,
            )
        except ValueError as exc:
            logger.warning("No end-of-turn detector: %s", exc)
    return {
        "vad": inference.VAD() if detector else None,  # the detector needs one
        "turn_handling": {
            "turn_detection": detector or "stt",
            "endpointing": {"mode": "fixed", "min_delay": turns.min_delay, "max_delay": turns.max_delay},
            # Goodbyes can't be interrupted, but what's said over them still counts, so keep listening.
            "interruption": {"mode": "vad", "min_words": 2, "discard_audio_if_uninterruptible": False},
            # Start writing the reply while waiting to be sure they've finished. If they go on, it is thrown
            # away: nothing is spoken, remembered or acted on until the turn is really over.
            "preemptive_generation": {"enabled": True},
        },
    }


def build_llm(settings: Settings) -> Any:
    return lk_openai.responses.LLM(
        model=settings.character.model,
        reasoning={"effort": settings.character.effort},
        store=False,
    )


def mostly_hindi(text: str) -> bool:
    hindi = len(re.findall(r"[\u0900-\u097F]+", text or ""))
    english = len(re.findall(r"[A-Za-z][A-Za-z'’]*", text or ""))
    return hindi > 0 and hindi >= english


class Voice:
    """
    The Sarvam voice. Starts in Indian English, so digits are read in English, and moves to Hindi
    when a reply is mostly in Hindi. One "अच्छा" isn't a switch.
    """

    def __init__(self, settings: Settings, speaker: str) -> None:
        self.speaker = speaker
        self.lang = "en-IN"
        self.tts = sarvam.TTS(
            model=settings.voices.model,
            speaker=speaker,
            target_language_code="en-IN",
            speech_sample_rate=24000,
            output_audio_codec="linear16",
            min_buffer_size=30,
        )

    def match_language(self, text: str) -> None:
        want = "hi-IN" if mostly_hindi(text) else "en-IN"
        if want == self.lang:
            return
        try:
            self.tts.update_options(target_language_code=want)
            self.lang = want
        except Exception as exc:
            logger.debug("Could not switch the voice to %s: %s", want, exc)


NO_WORDS_AFTER_S = 3.0  # a voice was heard, but no words came back in this time
_NOTE_RE = re.compile(r"^[a-z_]{1,40}$")
MAX_NOTE_AGE_S = 600.0


def _number(value: Any) -> Optional[float]:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def _note_facts(raw: Any) -> Dict[str, Any]:
    """Short, flat facts only. The browser is not trusted with more."""
    facts: Dict[str, Any] = {}
    for key, value in list(raw.items())[:30] if isinstance(raw, dict) else []:
        if not _NOTE_RE.match(key):
            continue
        if isinstance(value, bool) or _number(value) is not None:
            facts[key] = value
        elif isinstance(value, str):
            facts[key] = value[:160]
    return facts


def log_mic(session: Any, room: rtc.Room, tracer: Any, on_note: Optional[Callable[[], None]] = None) -> None:
    """
    Write down what happened to the player's mic and sound, to explain a silent call or a "can you hear
    me?" later. Never what they said. It only watches, and changes nothing about the call.
    """
    started: Dict[str, float] = {}

    @session.on("user_state_changed")
    def _on_state(ev: Any) -> None:
        if ev.new_state == "speaking":
            started["at"] = time.monotonic()
            tracer.mic("speech_start")
        elif ev.old_state == "speaking":
            tracer.mic("speech_end", f"{time.monotonic() - started.get('at', time.monotonic()):.1f}s")

    @session.on("user_transcription_timeout")
    def _on_no_words(ev: Any) -> None:
        tracer.mic("no_words", f"{ev.speech_duration:.1f}s of speech, nothing recognised")

    @room.local_participant.register_rpc_method("mic_note")
    async def _on_note(data: Any) -> str:
        note = parse_metadata(getattr(data, "payload", ""))
        name = str(note.get("name") or "")
        if _NOTE_RE.match(name):
            # The first notes are from before we were in the room, so they say how long ago it was.
            ago_s = min(max((_number(note.get("agoMs")) or 0) / 1000, 0.0), MAX_NOTE_AGE_S)
            tracer.mic(f"browser:{name}", str(note.get("detail") or "")[:160], _note_facts(note.get("data")), ago_s)
            if on_note:
                on_note()
        return json.dumps({"ok": True})

    @room.on("participant_disconnected")
    def _on_left(_p: Any) -> None:
        if session.input.audio_enabled:  # still on during a call, off once it is over
            tracer.mic("connection_lost")

    @room.on("participant_connected")
    def _on_back(_p: Any) -> None:
        tracer.mic("connection_back")


def stop_listening(session: Any) -> None:
    """The call is over: stop sending the player's mic to speech recognition."""
    try:
        session.input.set_audio_enabled(False)
    except Exception as exc:
        logger.debug("Could not stop audio input: %s", exc)


def parse_metadata(raw: Optional[str]) -> Dict[str, Any]:
    try:
        obj = json.loads(raw or "")
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        return {}


MIN_WORDS_FOR_LANGUAGE = 5
SENTENCE_END_RE = re.compile(r"(?<=[.?!।])\s+")


async def hold_first_sentence(text: AsyncIterable[str]) -> Tuple[str, AsyncIterable[str]]:
    """
    Read the first sentence, then hand back everything. The voice copies its settings when it starts
    speaking, so the language has to be right before the first word, not after. A very short start,
    like "अच्छा?", says little about the language, so read on until there are a few words.
    """
    it = text.__aiter__()
    first = ""
    async for chunk in it:
        first += chunk or ""
        if len(SENTENCE_END_RE.split(first, maxsplit=1)) > 1 and len(first.split()) >= MIN_WORDS_FOR_LANGUAGE:
            break

    async def everything() -> AsyncIterable[str]:
        if first:
            yield first
        async for chunk in it:
            if chunk:
                yield chunk

    return first, everything()
