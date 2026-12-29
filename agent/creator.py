"""
Create your own character: a friend asks a few easy questions, then one LLM call writes down what
the player said (for them to read) and a hidden sheet (for the character to act from).
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from contextlib import aclosing
from typing import Any, AsyncIterable, Callable, Dict, List, Optional

from livekit import rtc
from livekit.agents import Agent, AgentSession, JobContext, ModelSettings, RunContext, function_tool
from livekit.agents.llm import StopResponse
from ulid import ULID

from .config import (
    FACE_IDS,
    HIDDEN_FIELDS,
    HIDDEN_TEXT_FIELDS,
    MAX_NAME_CHARS,
    PlayerProfile,
    Settings,
    fixed_line,
    prompt,
)
from .guard import TransliterateFn, ensure_roman, has_devanagari
from .llm_json import JsonCaller, TextStreamer, ask_json, safe_parse_json, stream_text
from .rtc_utils import (
    MAX_RPC_BYTES,
    Voice,
    build_llm,
    build_stt,
    log_mic,
    message_text,
    send_rpc,
    stop_listening,
    wait_for_player_audio,
)
from .sealing import open_sheet, seal_sheet
from .session import utc_now_iso
from .speech import speakable_reply
from .store import SessionStore
from .transliterate import Transliterator
from .trace import DevTracer

logger = logging.getLogger("callback.creator")

NO_NAME = "No name yet"
ANYTHING_ELSE_RE = re.compile(r"\b(any\s?thing (else|more)|aur kuch|kuch aur)\b", re.IGNORECASE)
MAX_HOME_LINE = 32
MAX_DESCRIPTION = 1000


# ---------------------------------------------------------------------------
# What the code decides, never the LLM
# ---------------------------------------------------------------------------


def pick_avatar_face(
    gender: str,
    age: str,
    used_face_ids: Optional[List[str]] = None,
    rng: Optional[random.Random] = None,
) -> str:
    """Middle-aged if the age is unknown. A woman or a man at random if that is unknown, avoiding faces already used."""
    suffix = {"young": "young", "older": "older"}.get(age, "middle")
    if gender in ("woman", "man"):
        return f"{gender}_{suffix}"
    pool = [f for f in FACE_IDS if f.endswith(suffix)]
    fresh = [f for f in pool if f not in set(used_face_ids or [])]
    return (rng or random).choice(fresh or pool)


def fit_line(text: Any, limit: int, fallback: str = "") -> str:
    """Cut at a word, never in the middle of one."""
    clean = " ".join(str(text or "").split()).strip(" .\"'“”")
    if len(clean) <= limit:
        return clean or fallback
    cut = clean[: limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:-&")
    cut = re.sub(r"\s+(and|or|but|the|a|an|to|of|for|with|in|on|at)$", "", cut, flags=re.IGNORECASE)
    return cut[:limit] or fallback


def shown_role(role_label: str) -> str:
    role = fit_line(role_label, 24)
    return role[:1].upper() + role[1:]


def shown_name(name: str, role: str) -> str:
    return fit_line(name, MAX_NAME_CHARS) or role[:MAX_NAME_CHARS] or NO_NAME


def contact_title(name: str, role_label: str) -> str:
    if not role_label or role_label.lower() == name.lower() or name == NO_NAME:
        return name
    return f"{name} ({role_label})"


def clean_hidden(raw: Any) -> Dict[str, Any]:
    """Keep only the fields we know, with real content in them."""
    out: Dict[str, Any] = {}
    if not isinstance(raw, dict):
        return out
    for key in HIDDEN_TEXT_FIELDS:
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            out[key] = " ".join(val.split())[:600]
    for key, limit in (("sample_lines", 5), ("life_facts", 3)):
        val = raw.get(key)
        if isinstance(val, list):
            clean = [" ".join(str(x).split())[:200] for x in val if str(x).strip()]
            if clean:
                out[key] = clean[:limit]
    return out


# ---------------------------------------------------------------------------
# Writing the character
# ---------------------------------------------------------------------------

# The shapes the code below reads. The prompts around them are in config.yaml. The order of this one
# matters: everything up to the description is shown while it is being written, the hidden sheet is last.
WRITE_FORMAT = json.dumps(
    {
        "about_someone": True,
        "name": "",
        "role_label": "",
        "gender": "woman|man|unclear",
        "age": "young|middle-aged|older|unclear",
        "home_line": "",
        "description": "",
        "hidden_sheet": {
            "how_they_talk": "",
            "sample_lines": [""] * 4,
            **{key: "" for key in HIDDEN_TEXT_FIELDS if key != "how_they_talk"},
            "life_facts": [""] * 3,
        },
    }
)
UPDATE_FORMAT = '{"changed": {}, "home_line": null}'


def _writing_prompt(name: str, answer_format: str) -> str:
    return prompt(
        name,
        answer_format=answer_format,
        hidden_sheet_guide=prompt("hidden_sheet_guide"),
        max_home_line=MAX_HOME_LINE,
    )


def write_instructions() -> str:
    return _writing_prompt("write_character", WRITE_FORMAT)


def update_instructions() -> str:
    return _writing_prompt("update_character", UPDATE_FORMAT)


def _intake_payload(intake: List[Dict[str, str]]) -> List[Dict[str, str]]:
    return [
        {"who": "interviewer" if i.get("who") == "app" else "player", "text": str(i.get("text") or "")[:1200]}
        for i in intake[-40:]
        if isinstance(i, dict) and str(i.get("text") or "").strip()
    ]


def player_said_something(intake: List[Dict[str, str]]) -> bool:
    return any(i.get("who") == "you" and re.search(r"\w", str(i.get("text") or "")) for i in intake)


# What the player is shown while the rest is still being written: name, faceId, description so far
OnDraft = Callable[[Dict[str, str]], None]

_JSON_STRING = r'"((?:[^"\\]|\\.)*)'  # up to its closing quote, or as far as it has been written


def _written_so_far(text: str) -> Dict[str, str]:
    """The finished fields of a half-written answer, and the finished sentences of its description."""
    start = text.split('"hidden_sheet"', 1)[0]
    out: Dict[str, str] = {}
    for key in ("name", "role_label", "gender", "age", "description"):
        found = re.search(rf'"{key}"\s*:\s*{_JSON_STRING}("?)', start)
        if not found:
            continue
        raw, closed = found.group(1), bool(found.group(2))
        if not closed:
            if key != "description":
                continue
            ends = [m.end() for m in re.finditer(r"[.!?](?=\s|\\n)", raw)]
            raw = raw[: ends[-1]] if ends else ""
        try:
            out[key] = json.loads(f'"{raw}"')
        except json.JSONDecodeError:
            continue
    return out


async def _write_answer(settings: Settings, payload: str, stream: TextStreamer, on_text: Callable[[str], None]) -> Dict[str, Any]:
    """One request, read as it is written. Tried once more only if it fails before the first word."""
    async with asyncio.timeout(settings.creation.timeout_seconds):
        for attempt in (1, 2):
            text = ""
            try:
                async with aclosing(stream(settings.creation, write_instructions(), payload)) as pieces:
                    async for piece in pieces:
                        text += piece
                        on_text(text)
                return safe_parse_json(text)
            except Exception as exc:
                if text or attempt == 2:
                    raise
                logger.warning("Trying to write the character again: %s", exc or type(exc).__name__)
    raise RuntimeError("unreachable")


async def synthesize_character(
    settings: Settings,
    intake: List[Dict[str, str]],
    used_face_ids: Optional[List[str]] = None,
    *,
    transliterate_fn: Optional[TransliterateFn] = None,
    caller: Optional[JsonCaller] = None,
    stream: Optional[TextStreamer] = None,
    on_draft: Optional[OnDraft] = None,
    rng: Optional[random.Random] = None,
) -> Dict[str, Any]:
    """
    `{"empty": True}`, or `{"empty": False, "character": {...}}`. Raises if it couldn't be written.
    `on_draft` gets the name and face as soon as they are known, then the description, sentence by sentence.
    """
    if not player_said_something(intake):
        return {"empty": True}

    face: Dict[tuple[str, str], str] = {}

    def face_for(raw: Dict[str, Any]) -> str:
        """Picked once, so the face they saw first is the one that is saved."""
        key = (str(raw.get("gender") or "unclear").strip().lower(), str(raw.get("age") or "unclear").strip().lower())
        return face.setdefault(key, pick_avatar_face(*key, used_face_ids, rng))

    shown: Dict[str, str] = {}

    def on_text(text: str) -> None:
        if not on_draft or re.search(r'"about_someone"\s*:\s*false', text):
            return
        raw = _written_so_far(text)
        if not {"name", "role_label", "gender", "age"} <= raw.keys():
            return
        # Hindi letters still have to be turned into English ones, so those wait for the finished text.
        if has_devanagari(raw["name"] + raw["role_label"]):
            return
        description = " ".join(raw.get("description", "").split())
        draft = {
            "name": shown_name(raw["name"], shown_role(raw["role_label"])),
            "faceId": face_for(raw),
            "description": "" if has_devanagari(description) else description[:MAX_DESCRIPTION],
        }
        if draft != shown:
            shown.update(draft)
            on_draft(draft)

    payload = json.dumps({"conversation": _intake_payload(intake)}, ensure_ascii=False)
    if caller:
        parsed = await ask_json(settings.creation, write_instructions(), payload, caller=caller)
    else:
        parsed = await _write_answer(settings, payload, stream or stream_text, on_text)
    if parsed.get("about_someone") is False:
        return {"empty": True}

    async def roman(key: str) -> str:
        return " ".join((await ensure_roman(str(parsed.get(key) or ""), transliterate_fn)).split())

    description = (await roman("description"))[:MAX_DESCRIPTION]
    hidden = clean_hidden(parsed.get("hidden_sheet"))
    if not description or not all(hidden.get(k) for k in HIDDEN_TEXT_FIELDS):
        raise ValueError("the character came back incomplete")

    role = shown_role(await roman("role_label"))
    name = shown_name(await roman("name"), role)
    gender = str(parsed.get("gender") or "unclear").strip().lower()
    return {
        "empty": False,
        "character": {
            "id": f"custom_{ULID()}",
            "name": name,
            "roleLabel": role,
            "contactTitle": contact_title(name, role),
            "homeLine": fit_line(await roman("home_line"), MAX_HOME_LINE, "Someone you know"),
            "description": description,
            "faceId": face_for(parsed),
            "gender": gender if gender in ("woman", "man") else "unclear",
            "sealedSheet": seal_sheet(hidden),
            "intake": intake,
        },
    }


async def resynthesize_character(
    settings: Settings,
    body: Dict[str, Any],
    *,
    transliterate_fn: Optional[TransliterateFn] = None,
    caller: Optional[JsonCaller] = None,
) -> Optional[Dict[str, Any]]:
    """
    The player edited the text. Only the fields the edit affects are rewritten; Python copies the
    rest over, so it stays the same person. Returns None if it failed, and the old sheet still works.
    """
    old_text = str(body.get("oldDescription") or "").strip()[:MAX_DESCRIPTION]
    new_text = str(body.get("newDescription") or "").strip()[:MAX_DESCRIPTION]
    intake = [i for i in (body.get("intake") or []) if isinstance(i, dict)]
    sealed = body.get("sealedSheet")
    if not new_text:
        return None

    hidden = open_sheet(sealed)
    if hidden is not None and old_text == new_text:
        return {"homeLine": None, "sealedSheet": sealed}

    try:
        if hidden is None:
            # Sealed with a key we no longer have. Write a new one from the text alone.
            parsed = await ask_json(
                settings.creation,
                write_instructions(),
                json.dumps({"conversation": [{"who": "player", "text": new_text}]}, ensure_ascii=False),
                caller=caller,
                max_output_tokens=6000,
            )
            merged = clean_hidden(parsed.get("hidden_sheet"))
            if not all(merged.get(k) for k in HIDDEN_TEXT_FIELDS):
                return None
        else:
            parsed = await ask_json(
                settings.creation,
                update_instructions(),
                json.dumps(
                    {
                        "hidden_sheet": {k: hidden.get(k) for k in HIDDEN_FIELDS},
                        "home_line": body.get("homeLine"),
                        "old_text": old_text,
                        "new_text": new_text,
                        "conversation": _intake_payload(intake),
                    },
                    ensure_ascii=False,
                ),
                caller=caller,
                max_output_tokens=6000,
            )
            if not isinstance(parsed.get("changed"), dict):
                return None
            merged = {**hidden, **clean_hidden(parsed["changed"])}
    except Exception as exc:
        logger.warning("Could not update a character: %s", exc or type(exc).__name__)
        return None

    home_line = await ensure_roman(str(parsed.get("home_line") or ""), transliterate_fn)
    return {"homeLine": fit_line(home_line, MAX_HOME_LINE) or None, "sealedSheet": seal_sheet(merged)}


# Kept with the conversation, to look into a call later
ABOUT_CALL: Dict[str, Any] = {"livekit_session_id": "", "voice": "", "log": []}


def creation_record(
    session_id: str,
    intake: List[Dict[str, str]],
    used_face_ids: List[str],
    status: str,
    result: Optional[Dict[str, Any]] = None,
    about_call: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Saved before the LLM call, so nobody has to say it all twice if that fails."""
    return {
        "session_id": session_id,
        "public": {"mode": "create", "status": status, **(result or {})},
        "internal": {
            "saved_at": utc_now_iso(),
            "intake": intake,
            "used_face_ids": used_face_ids,
            **{key: (about_call or {}).get(key, empty) for key, empty in ABOUT_CALL.items()},
        },
    }


async def create_and_save(
    store: SessionStore,
    settings: Settings,
    session_id: str,
    intake: List[Dict[str, str]],
    used_face_ids: List[str],
    about_call: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    def save(status: str, result: Optional[Dict[str, Any]] = None) -> None:
        try:
            record = creation_record(session_id, intake, used_face_ids, status, result, about_call)
            store.write_record(session_id, record)
        except Exception as exc:
            logger.error("Could not save %s: %s", session_id, exc)

    save("creating")
    try:
        result = await synthesize_character(settings, intake, used_face_ids, **kwargs)
    except Exception as exc:
        logger.warning("Could not create the character: %s", exc or type(exc).__name__)
        result = {"failed": True}
    save("failed" if result.get("failed") else "empty" if result.get("empty") else "created", result)
    return result


async def retry_creation(
    store: SessionStore, settings: Settings, session_id: str, **kwargs: Any
) -> Optional[Dict[str, Any]]:
    """`Try again`: same conversation, new attempt. None if we have nothing saved for it."""
    record = store.read_record(session_id)
    internal = (record or {}).get("internal") or {}
    if (record or {}).get("public", {}).get("mode") != "create" or not isinstance(internal.get("intake"), list):
        return None
    done = record["public"]
    if done.get("status") == "created":
        return {"empty": False, "character": done.get("character")}
    return await create_and_save(
        store,
        settings,
        session_id,
        internal["intake"],
        internal.get("used_face_ids") or [],
        about_call={key: internal.get(key) or empty for key, empty in ABOUT_CALL.items()},
        **kwargs,
    )


# ---------------------------------------------------------------------------
# The voice call
# ---------------------------------------------------------------------------


def creator_instructions(player: PlayerProfile, max_questions: int) -> str:
    return prompt(
        "creator_friend",
        player=player.name or "the player",
        opening_line=fixed_line("creator_opening"),
        max_questions=max_questions,
    )


class CreatorVoiceAgent(Agent):
    def __init__(
        self,
        *,
        ctx: JobContext,
        settings: Settings,
        player: PlayerProfile,
        session_id: str,
        used_face_ids: List[str],
        voice: Voice,
        letters: Transliterator,
        store: SessionStore,
        tracer: DevTracer,
        livekit_session_id: str = "",
    ) -> None:
        super().__init__(instructions=creator_instructions(player, settings.creator.max_questions))
        self.ctx = ctx
        self.settings = settings
        self.session_id = session_id
        self.livekit_session_id = livekit_session_id
        self.used_face_ids = used_face_ids
        self.voice = voice
        self.letters = letters
        self.store = store
        self.tracer = tracer

        self.intake: List[Dict[str, str]] = []
        self.latest_partial = ""  # words said since their last finished turn
        self._finals: List[str] = []
        self.questions_asked = 0
        self.asked_anything_else = False
        self.wrapping = False
        self.finished = False
        self._finish_lock = asyncio.Lock()
        self._heard_player = False
        self._no_sound_sent = False
        self._quiet_steps = 0
        self._silence_task: Optional[asyncio.Task[None]] = None
        self._draft: Optional[Dict[str, str]] = None
        self._tasks: set[asyncio.Task[Any]] = set()

    def _spawn(self, coro: Any, name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # -- speaking ------------------------------------------------------------

    def llm_node(self, chat_ctx: Any, tools: list, model_settings: ModelSettings) -> AsyncIterable[Any]:
        return speakable_reply(Agent.default.llm_node(self, chat_ctx, tools, model_settings))

    async def tts_node(self, text: AsyncIterable[str], model_settings: ModelSettings) -> AsyncIterable[rtc.AudioFrame]:
        """Lines are short, so wait for the whole one: the screen must match the voice word for word."""
        line = " ".join("".join([chunk async for chunk in text if chunk]).split())
        if not line:
            return
        roman = await self.letters.to_roman(line)
        self.questions_asked += roman.count("?") > 0
        self.asked_anything_else |= bool(ANYTHING_ELSE_RE.search(roman))
        self.intake.append({"who": "app", "text": roman})
        self.tracer.creator_line("app", roman)
        self.voice.match_language(line)
        self._spawn(send_rpc(self.ctx.room, "creator_prompt", {"text": roman}), "creator-prompt")

        async def whole_line() -> AsyncIterable[str]:
            yield line

        async for frame in Agent.default.tts_node(self, whole_line(), model_settings):
            yield frame

    async def on_enter(self) -> None:
        if not await wait_for_player_audio(self.ctx.room):
            await self.finish("disconnected")
            return
        await self.session.say(fixed_line("creator_opening"), allow_interruptions=True)

    # -- listening -----------------------------------------------------------

    async def on_user_turn_completed(self, turn_ctx: Any, new_message: Any) -> None:
        if self.wrapping or self.finished:
            raise StopResponse()
        said = message_text(new_message)
        if not said:
            raise StopResponse()
        self.cancel_silence()
        self._clear_partial()
        self.intake.append({"who": "you", "text": said})
        self.tracer.creator_line("you", said)

        left = self.settings.creator.max_questions - self.questions_asked
        if left <= 0:
            self._spawn(self.wrap_up("max_questions"), "creator-wrap")
            raise StopResponse()
        if self.asked_anything_else:
            turn_ctx.add_message(role="system", content=prompt("creator_already_asked"))
        elif left == 1:
            turn_ctx.add_message(role="system", content=prompt("creator_last_question"))

    def on_partial(self, text: str, is_final: bool) -> None:
        """Keep half-finished sentences, in case the player ends the call in the middle of one."""
        if self.wrapping or self.finished:
            return
        text = text.strip()
        if not text:
            return
        if is_final:
            self._finals.append(text)
            self.latest_partial = " ".join(self._finals)
        else:
            self.latest_partial = " ".join([*self._finals, text])
        self.on_player_speaking()

    def _clear_partial(self) -> None:
        self.latest_partial = ""
        self._finals.clear()

    def on_player_speaking(self) -> None:
        self._heard_player = True
        self._quiet_steps = 0
        self.cancel_silence()
        if self._no_sound_sent:
            self._no_sound_sent = False
            self._spawn(send_rpc(self.ctx.room, "no_sound", {"active": False}), "creator-sound-ok")

    # -- silence -------------------------------------------------------------

    def cancel_silence(self) -> None:
        task, self._silence_task = self._silence_task, None
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()

    def on_listening(self) -> None:
        if self.wrapping or self.finished:
            return
        self.cancel_silence()
        self._silence_task = self._spawn(self._run_silence(), "creator-silence")

    async def _run_silence(self) -> None:
        cfg = self.settings.creator
        await asyncio.sleep(cfg.take_your_time if self._quiet_steps == 0 else cfg.auto_wrap)
        if self.wrapping or self.finished:
            return
        self._quiet_steps += 1
        if self._quiet_steps == 1:
            self.tracer.timer_event("take_your_time")
            if not self._heard_player:
                self._no_sound_sent = True
                await send_rpc(self.ctx.room, "no_sound", {"active": True})
            await self.session.say(fixed_line("creator_take_your_time"), allow_interruptions=True)
        else:
            self.tracer.timer_event("creator_auto_wrap")
            self._spawn(self.wrap_up("silence"), "creator-wrap")

    # -- finishing -----------------------------------------------------------

    @function_tool(name="complete_intake", description=prompt("creator_finish"))
    async def tool_complete_intake(self, context: RunContext) -> None:
        self._spawn(self.wrap_up("complete"), "creator-wrap")
        return None

    @function_tool(name="reject_subject", description=prompt("creator_reject"))
    async def tool_reject_subject(self, context: RunContext) -> str:
        self.intake.clear()
        self._clear_partial()
        return prompt("creator_after_reject")

    async def wrap_up(self, reason: str) -> None:
        if self.wrapping or self.finished:
            return
        self.wrapping = True
        self.cancel_silence()
        if not player_said_something(self._full_intake()):
            await self.finish(reason)
            return
        # Start writing while the friend says goodbye.
        writing = self._start_writing()
        try:
            current = self.session.current_speech
            if current is not None:
                await asyncio.wait_for(current.wait_for_playout(), timeout=10.0)
            goodbye = self.session.say(fixed_line("creator_closing"), allow_interruptions=False)
            await asyncio.wait_for(goodbye, timeout=20.0)
        except Exception as exc:
            logger.debug("Last line was cut short: %s", exc)
        await self.finish(reason, writing)

    def _full_intake(self) -> List[Dict[str, str]]:
        out = [dict(i) for i in self.intake]
        if self.latest_partial:
            out.append({"who": "you", "text": self.latest_partial})
        return out

    def _start_writing(self) -> asyncio.Task[Any]:
        return self._spawn(self._write(self._full_intake()), "creator-write")

    async def _write(self, intake: List[Dict[str, str]]) -> Dict[str, Any]:
        for item in intake:
            item["text"] = await self.letters.to_roman(item["text"])
        return await create_and_save(
            self.store,
            self.settings,
            self.session_id,
            intake,
            self.used_face_ids,
            about_call={
                "livekit_session_id": self.livekit_session_id,
                "voice": self.voice.speaker,
                "log": self.tracer.log,
            },
            transliterate_fn=self.letters.to_roman,
            on_draft=self._on_draft,
        )

    def _on_draft(self, draft: Dict[str, str]) -> None:
        if self._draft is None:
            self.tracer.timer_event("draft_started")
        self._draft = draft

    async def _open_screen(self, writing: asyncio.Task[Any]) -> None:
        """
        The text takes a few more seconds, so open the character's screen now, and fill it in as it is
        written. One message at a time, always with everything so far, so none can arrive out of order.
        """
        await send_rpc(self.ctx.room, "creator_ended", {})
        sent: Optional[Dict[str, str]] = None
        while not writing.done():
            if self._draft is not None and self._draft is not sent:
                sent = self._draft
                await send_rpc(self.ctx.room, "character_progress", sent)
            else:
                await asyncio.sleep(0.05)

    async def finish(self, reason: str, writing: Optional[asyncio.Task[Any]] = None) -> None:
        async with self._finish_lock:
            if self.finished:
                return
            self.finished = True
        self.cancel_silence()
        stop_listening(self.session)
        if reason in ("player_ended", "disconnected"):
            try:
                self.session.interrupt(force=True)
            except Exception:
                pass
        t0 = time.perf_counter()
        writing = writing or self._start_writing()
        self._spawn(self._open_screen(writing), "creator-screen")
        result = await writing
        self.tracer.creator_done(reason, result, int((time.perf_counter() - t0) * 1000))
        payload = result
        if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > MAX_RPC_BYTES:
            payload = {"fetch": True}  # too big for one message; the browser reads the saved copy
        await send_rpc(self.ctx.room, "character_created", payload)


async def run_creator_call(ctx: JobContext, settings: Settings, meta: Dict[str, Any]) -> None:
    player = PlayerProfile.from_raw(meta.get("player_name"), meta.get("player_gender"))
    used = [f for f in (meta.get("used_face_ids") or []) if f in FACE_IDS]
    store = SessionStore()
    voice = Voice(settings, settings.voices.creator)
    tracer = DevTracer(session_id=meta["session_id"], log_dir=store.log_dir)
    agent = CreatorVoiceAgent(
        ctx=ctx,
        settings=settings,
        player=player,
        session_id=meta["session_id"],
        used_face_ids=used,
        voice=voice,
        letters=Transliterator(),
        store=store,
        tracer=tracer,
        livekit_session_id=ctx.job.room.sid,
    )
    pause = settings.creator.pause_seconds
    session = AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=voice.tts,
        vad=None,
        user_away_timeout=None,
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"mode": "fixed", "min_delay": pause, "max_delay": max(3.5, pause)},
            "interruption": {"mode": "vad", "min_words": 2},
            "preemptive_generation": {"enabled": False},
        },
    )
    tracer.creator_start(voice.speaker, settings)
    log_mic(session, ctx.room, tracer)

    @ctx.room.local_participant.register_rpc_method("end_call")
    async def _on_end(_data: Any) -> str:
        if agent.wrapping:
            if not agent.finished:
                session.interrupt(force=True)  # they don't want to hear the goodbye
            return json.dumps({"ok": True})
        agent._spawn(agent.finish("player_ended"), "creator-end")
        return json.dumps({"ok": True})

    @session.on("user_input_transcribed")
    def _on_transcript(ev: Any) -> None:
        agent.on_partial(str(getattr(ev, "transcript", "") or ""), bool(getattr(ev, "is_final", False)))

    @session.on("agent_state_changed")
    def _on_agent_state(ev: Any) -> None:
        if str(getattr(ev, "new_state", "")) == "listening":
            agent.on_listening()

    grace: Dict[str, Optional[asyncio.Task[Any]]] = {"task": None}

    @ctx.room.on("participant_disconnected")
    def _on_left(_p: Any) -> None:
        async def _wait() -> None:
            await asyncio.sleep(settings.call.reconnect_seconds)
            await agent.finish("disconnected")

        agent.cancel_silence()
        grace["task"] = agent._spawn(_wait(), "creator-grace")

    @ctx.room.on("participant_connected")
    def _on_back(_p: Any) -> None:
        if grace["task"]:
            grace["task"].cancel()
            grace["task"] = None
            agent.on_listening()

    @session.on("close")
    def _on_close(_ev: Any) -> None:
        if not agent.finished:
            agent._spawn(agent.finish("disconnected"), "creator-close")

    await session.start(agent=agent, room=ctx.room)
