"""
Everything tweakable is in `config.yaml`: people, fixed lines, prompts and settings. This module
loads it, checks it, and fills in the words in {curly brackets}.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field, fields, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import yaml

from .speech import speakable

CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"

BUILT_IN_IDS = ("meera", "papa", "rajesh")
FACE_IDS = ("woman_young", "woman_middle", "woman_older", "man_young", "man_middle", "man_older")
TRICK_SLUGS = ("label", "ask_how_what", "exact_numbers", "hold_silence")
PLAYER_GENDERS = ("woman", "man", "none")
MAX_NAME_CHARS = 20

TRICK_DISPLAY_TO_SLUG: Dict[str, str] = {
    "label": "label",
    "label the feeling": "label",
    "label feeling": "label",
    "ask how or what": "ask_how_what",
    "ask how/what": "ask_how_what",
    "ask_how_what": "ask_how_what",
    "use exact numbers": "exact_numbers",
    "exact numbers": "exact_numbers",
    "exact_numbers": "exact_numbers",
    "hold the silence": "hold_silence",
    "hold silence": "hold_silence",
    "hold_silence": "hold_silence",
}

# The parts of a character that stay hidden from the player. For created characters these are
# exactly the keys inside `sealedSheet`.
HIDDEN_TEXT_FIELDS = (
    "how_they_talk",
    "when_brought_up",
    "when_pushed",
    "worry_underneath",
    "what_moves_them",
    "what_shuts_them_down",
    "polite_brush_off",
    "authority_ceiling",
)
HIDDEN_FIELDS = HIDDEN_TEXT_FIELDS + ("sample_lines", "life_facts")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


@dataclass
class ModelSettings:
    provider: str = "openai"
    model: str = "gpt-6.2-sol"
    effort: str = "low"
    timeout_seconds: float = 20.0


@dataclass
class TrickSettings:
    replay_delay_seconds: float = 2.0


@dataclass
class CallSettings:
    goodbye_pause_seconds: float = 1.5
    wrap_up_after_seconds: int = 1200
    reconnect_seconds: int = 20


@dataclass
class SilenceSettings:
    mic_check: float = 6.0
    check_in: float = 7.0
    second_check: float = 12.0
    goodbye: float = 13.0
    vad_min_silence_ms: int = 250


@dataclass
class TurnSettings:
    smart_end_of_turn: bool = True
    min_delay: float = 0.6
    max_delay: float = 2.0
    finished_score: float = 0.12


@dataclass
class CreatorSettings:
    pause_seconds: float = 2.0
    take_your_time: float = 8.0
    auto_wrap: float = 20.0
    max_questions: int = 6


@dataclass
class STTSettings:
    model: str = "saaras:v4"
    language: str = "hi-IN"
    mode: str = "codemix"
    stream_type: str = "fast"


@dataclass
class VoiceSettings:
    model: str
    creator: str
    built_in: Dict[str, str]
    avatars: Dict[str, str]

    def speaker_for(self, sheet: "CharacterSheet") -> str:
        """Built-in characters have their own voice. Created ones speak with their avatar's voice."""
        if sheet.id in self.built_in:
            return self.built_in[sheet.id]
        return self.avatars.get(sheet.face_id) or self.avatars["woman_middle"]


@dataclass
class Settings:
    voices: VoiceSettings
    tricks: TrickSettings = field(default_factory=TrickSettings)
    call: CallSettings = field(default_factory=CallSettings)
    turns: TurnSettings = field(default_factory=TurnSettings)
    silence: SilenceSettings = field(default_factory=SilenceSettings)
    creator: CreatorSettings = field(default_factory=CreatorSettings)
    stt: STTSettings = field(default_factory=STTSettings)
    character: ModelSettings = field(default_factory=ModelSettings)
    debrief: ModelSettings = field(default_factory=lambda: ModelSettings("openai", "gpt-6.3-astra", "medium", 12.0))
    debrief_secondary: ModelSettings = field(default_factory=lambda: ModelSettings("sarvam", "sarvam-105b", "low", 20.0))
    creation: ModelSettings = field(default_factory=lambda: ModelSettings("openai", "gpt-6.3-astra", "medium", 30.0))


# ---------------------------------------------------------------------------
# Reading and checking config.yaml
# ---------------------------------------------------------------------------


class ConfigError(SystemExit):
    """Something in config.yaml needs fixing. Stops the agent with the message, not a stack trace."""


# The words each prompt may use in {curly brackets}. A "*" means the prompt makes no sense without it.
_SHEET_WORDS = (
    "name relation personality when_brought_up when_pushed worry_underneath what_moves_them what_does_not_move_them "
    "what_shuts_them_down polite_brush_off authority_ceiling life_facts how_they_talk sample_lines"
)
_PROMPT_WORDS: Dict[str, str] = {
    "character": f"{_SHEET_WORDS} caller created_note caller_hindi own_hindi",
    "created_note": "",
    "caller_hindi.woman": "",
    "caller_hindi.man": "",
    "caller_hindi.none": "",
    "own_hindi.woman": "",
    "own_hindi.man": "",
    "greeting": "caller",
    "check_in_first": "",
    "check_in_second": "",
    "wrap_up_nudge": "",
    "hang_up": "",
    "say_goodbye": "",
    "after_goodbye": "",
    "creator_friend": "player opening_line max_questions",
    "creator_last_question": "",
    "creator_already_asked": "",
    "creator_finish": "",
    "creator_reject": "",
    "creator_after_reject": "",
    "write_character": "answer_format* hidden_sheet_guide* max_home_line",
    "update_character": "answer_format* hidden_sheet_guide* max_home_line",
    "hidden_sheet_guide": "",
    "debrief": "answer_format*",
    "debrief_finish": "",
}
_CALL_LINES = ("no_sound", "check_in", "second_check", "goodbye")
_LINE_WORDS: Dict[str, str] = {
    "creator_opening": "",
    "creator_take_your_time": "",
    "creator_closing": "",
    "greeting_backup": "",
    **{f"created_characters.{k}": "" for k in _CALL_LINES},
    "headlines.too_short": "name",
    "headlines.too_short_long_name": "",
}
_WORD_RE = re.compile(r"\{([a-z_]+)\}")


def _flat(raw: Any, prefix: str = "") -> Dict[str, Any]:
    """{"a": {"b": 1}} -> {"a.b": 1}"""
    out: Dict[str, Any] = {}
    for key, value in (raw if isinstance(raw, dict) else {}).items():
        path = f"{prefix}{key}"
        out.update(_flat(value, f"{path}.") if isinstance(value, dict) else {path: value})
    return out


def _check_texts(part: str, raw: Any, allowed: Mapping[str, str], problems: List[str]) -> None:
    texts = _flat(raw)
    problems += [f"{part}.{key} isn't something the app uses. Check the spelling." for key in texts if key not in allowed]
    for key, words in allowed.items():
        text = texts.get(key)
        if not isinstance(text, str) or not text.strip():
            problems.append(f"{part}.{key} is missing or empty.")
            continue
        known = {w.rstrip("*") for w in words.split()}
        used = set(_WORD_RE.findall(text))
        hint = f" It can use: {', '.join(sorted(known))}." if known else " This one has no words to fill in."
        problems += [f"{part}.{key} has {{{w}}}, which the app doesn't know.{hint}" for w in sorted(used - known)]
        needed = {w.rstrip("*") for w in words.split() if w.endswith("*")}
        problems += [f"{part}.{key} needs {{{w}}} in it." for w in sorted(needed - used)]
        if re.search(r"[{}]", _WORD_RE.sub("", text)):
            problems.append(f"{part}.{key} has a stray curly bracket.{hint}")


def _check_people(raw: Mapping[str, Any], problems: List[str]) -> None:
    people = raw.get("characters") or {}
    problems += [f"characters.{k}: only {', '.join(BUILT_IN_IDS)} can be here." for k in people if k not in BUILT_IN_IDS]
    known = {f.name for f in fields(CharacterSheet)} - {"id", "face_id", "is_custom"} | {"voice"}
    may_be_empty = {"what_does_not_move_them", "sample_lines", "life_facts"}
    for cid in BUILT_IN_IDS:
        person = people.get(cid)
        if not isinstance(person, dict):
            problems.append(f"characters.{cid} is missing.")
            continue
        problems += [f"characters.{cid}.{k} isn't something the app uses. Check the spelling." for k in person if k not in known]
        for key in sorted(known - may_be_empty):
            if not person.get(key):
                problems.append(f"characters.{cid}.{key} is missing or empty.")
        for key, value in person.items():
            wanted = list if key in ("sample_lines", "life_facts") else dict if key == "lines" else str
            if key in known and value is not None and not isinstance(value, wanted):
                kind = {list: 'a list, one per line, starting with "- "', dict: "a group of lines", str: "text"}[wanted]
                problems.append(f"characters.{cid}.{key} should be {kind}.")
        if person.get("gender") not in ("woman", "man"):
            problems.append(f"characters.{cid}.gender should be woman or man.")
        lines = person.get("lines") if isinstance(person.get("lines"), dict) else {}
        problems += [f"characters.{cid}.lines.{k} isn't something the app uses." for k in lines if k not in _CALL_LINES]


def _check_voices(raw: Mapping[str, Any], problems: List[str]) -> None:
    voices = raw.get("voices") or {}
    avatars = voices.get("avatars") or {}
    problems += [f"voices.{k} is missing." for k in ("model", "creator") if not voices.get(k)]
    problems += [f"voices.avatars.{k} is missing." for k in FACE_IDS if not avatars.get(k)]
    named = {"voices.creator": voices.get("creator"), **{f"voices.avatars.{k}": v for k, v in avatars.items()}}
    people = raw.get("characters") or {}
    named.update({f"characters.{k}.voice": (people.get(k) or {}).get("voice") for k in BUILT_IN_IDS})
    try:
        from livekit.plugins.sarvam.tts import MODEL_SPEAKER_COMPATIBILITY

        exist = MODEL_SPEAKER_COMPATIBILITY[str(voices.get("model"))]["all"]
    except (ImportError, KeyError):
        return  # a model we have no list for: Sarvam will tell
    problems += [
        f"{where}: Sarvam has no voice called {voice!r} for {voices['model']}."
        for where, voice in named.items()
        if voice and voice not in exist
    ]


def _section(default: Any, raw: Any, path: str, problems: List[str]) -> Any:
    """One group of settings. What's missing keeps its default, and a typo is reported."""
    if raw is None:
        return default
    if not isinstance(raw, dict):
        problems.append(f"{path} should be a group of settings.")
        return default
    values: Dict[str, Any] = {}
    for key, value in raw.items():
        if not hasattr(default, str(key)):
            problems.append(f"{path}.{key} isn't a setting. Check the spelling.")
            continue
        kind = type(getattr(default, key))
        number = kind in (int, float) and isinstance(value, (int, float)) and not isinstance(value, bool)
        if number and value >= 0:
            values[key] = kind(value)
        elif kind in (str, bool) and isinstance(value, kind):
            values[key] = value
        else:
            wanted = {int: "a number, 0 or more", float: "a number, 0 or more", bool: "true or false", str: "text"}[kind]
            problems.append(f"{path}.{key} should be {wanted}, not {value!r}.")
    return replace(default, **values)


def _build_settings(raw: Mapping[str, Any], problems: List[str]) -> Settings:
    voices = raw.get("voices") or {}
    people = raw.get("characters") or {}
    settings = Settings(
        voices=VoiceSettings(
            model=str(voices.get("model")),
            creator=str(voices.get("creator")),
            built_in={k: str((people.get(k) or {}).get("voice")) for k in BUILT_IN_IDS},
            avatars={k: str((voices.get("avatars") or {}).get(k)) for k in FACE_IDS},
        )
    )
    groups = {f.name for f in fields(Settings)} - {"voices"}
    for name, group in (raw.get("settings") or {}).items():
        if name not in groups:
            problems.append(f"settings.{name} isn't a group of settings. Check the spelling.")
            continue
        setattr(settings, name, _section(getattr(settings, name), group, f"settings.{name}", problems))
    for name in groups:
        model = getattr(settings, name)
        # Only the debrief knows how to ask Sarvam.
        allowed = ("openai", "sarvam") if name.startswith("debrief") else ("openai",)
        if isinstance(model, ModelSettings) and model.provider not in allowed:
            problems.append(f"settings.{name}.provider should be {' or '.join(allowed)}, not {model.provider!r}.")
    return settings


def read_config(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    """The checked contents of the file. Raises ConfigError with everything there is to fix."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Can't read {path}: {exc.strerror}") from None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" near line {mark.line + 1}" if mark else ""
        raise ConfigError(
            f"\n{path} isn't valid YAML{where}: {getattr(exc, 'problem', None) or exc}\n"
            "Usually it's the indentation, or a line with a colon or quote in it that needs \"quotes\" around it.\n"
        ) from None
    parts = ("characters", "voices", "lines", "prompts", "settings")
    raw = raw if isinstance(raw, dict) else {}
    problems = [f"{k} isn't a part of this file. Check the spelling." for k in raw if k not in parts]
    problems += [f"The part called {k} is missing." for k in parts if not isinstance(raw.get(k), dict)]
    if not problems:
        _check_people(raw, problems)
        _check_texts("lines", raw["lines"], _LINE_WORDS, problems)
        _check_texts("prompts", raw["prompts"], _PROMPT_WORDS, problems)
        _build_settings(raw, problems)
        _check_voices(raw, problems)
    if problems:
        raise ConfigError(f"\nPlease fix {path}:\n" + "\n".join(f"  - {p}" for p in problems) + "\n")
    return raw


@lru_cache(maxsize=1)
def _config() -> Dict[str, Any]:
    raw = read_config()
    return {**raw, "lines": _flat(raw["lines"]), "prompts": _flat(raw["prompts"])}


def load_settings() -> Settings:
    return _build_settings(_config(), [])


def _fill(text: str, words: Mapping[str, Any]) -> str:
    """Put the words in. A line whose words are all empty is left out."""
    out: List[str] = []
    for line in text.rstrip().split("\n"):
        used = _WORD_RE.findall(line)
        if used and not any(str(words.get(w, "")) for w in used):
            continue
        out.append(_WORD_RE.sub(lambda m: str(words.get(m.group(1), "")), line))
    return "\n".join(out)


def prompt(name: str, /, **words: Any) -> str:
    return _fill(_config()["prompts"][name], words)


def fixed_line(name: str, /, **words: Any) -> str:
    return _fill(_config()["lines"][name], words)


# ---------------------------------------------------------------------------
# The two people on the call
# ---------------------------------------------------------------------------


@dataclass
class PlayerProfile:
    name: str = "there"
    gender: str = "none"  # woman | man | none (picked "Skip")

    @classmethod
    def from_raw(cls, name: Any, gender: Any) -> "PlayerProfile":
        clean = re.sub(r"\s+", " ", str(name or "")).strip()[:MAX_NAME_CHARS]
        g = str(gender or "none").strip().lower()
        return cls(name=clean, gender=g if g in PLAYER_GENDERS else "none")


@dataclass
class CharacterSheet:
    """One person you can call. Built-in ones come from config.yaml, created ones from `sealedSheet`."""

    id: str
    name: str
    contact_title: str
    gender: str  # woman | man
    relation: str
    when_brought_up: str
    when_pushed: str
    worry_underneath: str
    what_moves_them: str
    what_shuts_them_down: str
    polite_brush_off: str
    authority_ceiling: str
    how_they_talk: str = ""
    sample_lines: List[str] = field(default_factory=list)
    life_facts: List[str] = field(default_factory=list)
    face_id: str = ""
    personality: str = ""
    what_does_not_move_them: str = ""
    lines: Dict[str, str] = field(default_factory=dict)
    is_custom: bool = False

    @property
    def pronoun(self) -> str:
        return "she" if self.gender == "woman" else "he"


def _created_lines() -> Dict[str, str]:
    return {key: fixed_line(f"created_characters.{key}") for key in _CALL_LINES}


def load_character(character_id: str) -> CharacterSheet:
    if character_id not in BUILT_IN_IDS:
        raise ValueError(f"Unknown character: {character_id}")
    raw = {k: v for k, v in _config()["characters"][character_id].items() if k != "voice" and v is not None}
    raw = {k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
    for key in ("sample_lines", "life_facts"):
        raw[key] = [str(x).strip() for x in raw.get(key) or [] if str(x).strip()]
    raw["lines"] = {**_created_lines(), **{str(k): str(v) for k, v in raw["lines"].items()}}
    return CharacterSheet(id=character_id, **raw)


def gender_from_face(face_id: str) -> str:
    return "man" if str(face_id).startswith("man_") else "woman"


def custom_character_sheet(custom: Mapping[str, Any], hidden: Optional[Mapping[str, Any]]) -> CharacterSheet:
    """
    Build the sheet for a created character. The name and gender come from what the player saved,
    never from the hidden part, so renaming them or changing the avatar needs no rewrite.
    If the hidden part can't be opened, the description alone still gives a usable person.
    """
    h = dict(hidden or {})

    def text(key: str, default: str) -> str:
        val = h.get(key)
        return val.strip() if isinstance(val, str) and val.strip() else default

    face_id = str(custom.get("faceId") or "")
    if face_id not in FACE_IDS:
        face_id = "woman_middle"
    role = str(custom.get("roleLabel") or "").strip()[:40]
    name = str(custom.get("name") or "").strip()[:MAX_NAME_CHARS] or role or "them"

    def items(key: str, limit: int) -> List[str]:
        val = h.get(key)
        return [str(x).strip() for x in val if str(x).strip()][:limit] if isinstance(val, list) else []

    return CharacterSheet(
        id=str(custom.get("id") or "custom"),
        name=name,
        contact_title=f"{name} ({role})" if role and role != name else name,
        gender=gender_from_face(face_id),
        face_id=face_id,
        relation=f"the caller's {role.lower()}" if role else "someone the caller knows well",
        personality=str(custom.get("description") or "").strip()[:1000],
        how_they_talk=text("how_they_talk", ""),  # sheets saved before this field existed don't have it
        sample_lines=[line for line in map(speakable, items("sample_lines", 5)) if line],  # they copy how these look
        when_brought_up=text("when_brought_up", "You make light of it at first."),
        when_pushed=text("when_pushed", "You give reasons why it isn't that simple."),
        worry_underneath=text("worry_underneath", "Being blamed, or losing something you care about."),
        what_moves_them=text(
            "what_moves_them", "Being shown exactly what happened and what would fix it, without being attacked."
        ),
        what_shuts_them_down=text("what_shuts_them_down", "Being blamed, insulted or threatened."),
        polite_brush_off=text("polite_brush_off", "Okay, let me think about it."),
        authority_ceiling=text("authority_ceiling", "One specific thing you can do yourself, with a day for it."),
        life_facts=items("life_facts", 3),
        lines=_created_lines(),
        is_custom=True,
    )


# ---------------------------------------------------------------------------
# The prompt for the person on the call
# ---------------------------------------------------------------------------


def greeting_instructions(player: PlayerProfile) -> str:
    return prompt("greeting", caller=player.name or "the caller, someone you know")


def pick_greeting(text: str, rng: Optional[random.Random] = None) -> str:
    """One of the hellos they wrote. Asking for several is what makes them differ from call to call."""
    lines = [re.sub(r"^\s*(?:\d+[.)]|[-•*])\s*", "", line) for line in (text or "").splitlines()]
    return (rng or random).choice([line for line in map(speakable, lines) if line] or [fixed_line("greeting_backup")])


def build_character_system_prompt(sheet: CharacterSheet, player: PlayerProfile) -> str:
    """Who they are and how people talk on the phone. No steps, stages or counts: they run the call."""
    return prompt(
        "character",
        **{word: getattr(sheet, word) for word in _SHEET_WORDS.split() if word not in ("life_facts", "sample_lines")},
        life_facts=" ".join(sheet.life_facts),
        sample_lines=" ".join(f'"{line}"' for line in sheet.sample_lines),
        caller=player.name or "The caller",
        created_note=prompt("created_note") if sheet.is_custom else "",
        caller_hindi=prompt(f"caller_hindi.{player.gender}"),
        own_hindi=prompt(f"own_hindi.{sheet.gender}"),
    )
