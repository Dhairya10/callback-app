"""LiveKit plumbing shared by both kinds of call."""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, AsyncIterable, Dict, Optional, Tuple

from livekit import rtc
from livekit.plugins import openai as lk_openai
from livekit.plugins import sarvam

from .config import Settings
from .guard import has_devanagari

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


def build_llm(settings: Settings) -> Any:
    return lk_openai.responses.LLM(
        model=settings.character.model,
        reasoning={"effort": settings.character.effort},
        store=False,
    )


class Voice:
    """
    The Sarvam voice. Starts in Indian English, so digits are read in English, and moves to Hindi
    only for text that has Hindi script in it.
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
        want = "hi-IN" if has_devanagari(text) else "en-IN"
        if want == self.lang:
            return
        try:
            self.tts.update_options(target_language_code=want)
            self.lang = want
        except Exception as exc:
            logger.debug("Could not switch the voice to %s: %s", want, exc)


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


SENTENCE_END_RE = re.compile(r"(?<=[.?!।])\s+")


async def hold_first_sentence(text: AsyncIterable[str]) -> Tuple[str, AsyncIterable[str]]:
    """
    Read the first sentence, then hand back everything. The voice copies its settings when it starts
    speaking, so the language has to be right before the first word, not after.
    """
    it = text.__aiter__()
    first = ""
    async for chunk in it:
        first += chunk or ""
        if len(SENTENCE_END_RE.split(first, maxsplit=1)) > 1:
            break

    async def everything() -> AsyncIterable[str]:
        if first:
            yield first
        async for chunk in it:
            if chunk:
                yield chunk

    return first, everything()
