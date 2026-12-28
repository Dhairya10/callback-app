from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import CharacterSheet, PlayerProfile

MOODS = ("unmoved", "hurt", "surprised", "won_over", "pleased")
IMPACTS = ("worked", "missed", "hurt", "neutral")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass
class TurnEval:
    """What Layer 1 made of one exchange. The only source for faces, marks and the call state."""

    heard: str = ""
    means: str = ""
    decided: str = ""
    mood: str = "unmoved"
    impact: str = "neutral"
    pushed_back: bool = False
    brush_off: bool = False
    moved_by: Optional[str] = None
    hurt: bool = False
    repaired: bool = False
    main_ask: Optional[str] = None
    agreed: Optional[str] = None
    refused: Optional[str] = None

    @property
    def thoughts(self) -> Optional[List[str]]:
        vals = [self.heard, self.means, self.decided]
        return vals if all(vals) else None

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class ReplySegment:
    """One stretch of the character's speech: what was written, and what the player heard of it."""

    generated: str = ""
    heard: Optional[str] = None


@dataclass
class TurnRecord:
    """One thing the player said and the reply to it."""

    turn_index: int
    user_raw: str
    user_roman: str = ""
    segments: List[ReplySegment] = field(default_factory=list)
    npc_roman: str = ""
    eval: Optional[TurnEval] = None
    eval_status: str = "none"  # none | pending | done | failed
    eval_version: int = 0
    silence_before_s: float = 0.0
    held_silence: bool = False
    yes_allowed: bool = False
    turn_e2e_ms: Optional[int] = None
    first_sentence_ms: Optional[int] = None
    thought_ms: Optional[int] = None

    @property
    def npc_raw(self) -> str:
        """What the player heard. Text still being spoken counts until we know what was cut off."""
        parts = [s.generated if s.heard is None else s.heard for s in self.segments]
        return " ".join(p.strip() for p in parts if p and p.strip())

    @property
    def was_heard(self) -> bool:
        return any(s.heard for s in self.segments)

    def to_internal_dict(self) -> Dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "user_raw": self.user_raw,
            "user_roman": self.user_roman or self.user_raw,
            "npc_raw": self.npc_raw,
            "npc_roman": self.npc_roman,
            "eval": self.eval.to_dict() if self.eval else None,
            "eval_status": self.eval_status,
            "yes_allowed": self.yes_allowed,
            "silence_before_s": round(self.silence_before_s, 1),
            "held_silence": self.held_silence,
            "turn_e2e_ms": self.turn_e2e_ms,
            "first_sentence_ms": self.first_sentence_ms,
            "thought_ms": self.thought_ms,
        }


# ---------------------------------------------------------------------------
# Call state: may they say yes yet?
# ---------------------------------------------------------------------------


@dataclass
class CallState:
    pushed_back: bool = False
    brush_off_tried: bool = False
    moved_by: List[str] = field(default_factory=list)
    temperature: str = "warm"  # warm | cold
    hurt_count: int = 0
    main_ask: Optional[str] = None
    agreed: Optional[str] = None
    refused: Optional[str] = None

    def missing_for_yes(self) -> List[str]:
        missing: List[str] = []
        if self.hurt_count >= 2:
            missing.append("they have hurt you twice")
        elif self.temperature == "cold":
            missing.append("you are still hurt, and they haven't put it right")
        if not self.pushed_back:
            missing.append("you haven't pushed back yet")
        if not self.brush_off_tried:
            missing.append("you haven't tried your brush-off yet")
        if not self.moved_by:
            missing.append("nothing they said has really moved you yet")
        return missing

    @property
    def yes_allowed(self) -> bool:
        return not self.missing_for_yes()

    def to_dict(self) -> Dict[str, Any]:
        return {**self.__dict__, "moved_by": list(self.moved_by), "yes_allowed": self.yes_allowed}


def compute_call_state(turns: List[TurnRecord]) -> CallState:
    """
    Work the state out from every finished evaluation, in the order things were said. Evaluations can
    finish out of order, so nothing is ever added to a running total.
    """
    st = CallState()
    for t in turns:
        ev = t.eval
        if ev is None or t.eval_status != "done":
            continue
        st.pushed_back = st.pushed_back or ev.pushed_back
        st.brush_off_tried = st.brush_off_tried or ev.brush_off
        if ev.main_ask:
            st.main_ask = ev.main_ask
        if ev.hurt:
            st.hurt_count += 1
            st.temperature = "cold"
        else:
            if ev.moved_by:
                st.moved_by.append(ev.moved_by)
            if ev.moved_by or ev.repaired:
                st.temperature = "warm"
        if ev.agreed:
            st.agreed, st.refused = ev.agreed, None
        elif ev.refused:
            st.refused, st.agreed = ev.refused, None
    return st


_SORRY_RE = re.compile(
    r"\b(sorry|apologi[sz]e|apologies|my bad|maaf|maafi)\b|माफ़|माफ|सॉरी|मेरी गलती", re.IGNORECASE
)
_SORRY_FILLER = {
    "i", "i'm", "im", "am", "so", "very", "really", "sorry", "okay", "ok", "oh", "no", "please", "my", "bad", "about",
    "that", "it", "for", "was", "is", "didn't", "did", "not", "mean", "to", "say", "hurt", "you", "apologise",
    "apologize", "apologies", "yaar", "maaf", "maafi", "karo", "kar", "do", "wrong", "me", "forgive", "the", "a", "and",
    "wait", "truly", "said", "what", "maam", "ma'am", "sir", "papa", "meera", "rajesh", "beta", "just", "extremely",
    "माफ़", "माफ", "सॉरी", "करना", "करो", "कर", "दो", "मेरी", "गलती", "थी", "है", "मुझे", "दीजिए", "यार", "पापा",
}


def is_bare_apology(text: str) -> bool:
    """A "sorry" with nothing else in it can repair things, but is never what wins someone over."""
    if not _SORRY_RE.search(text or ""):
        return False
    words = [w for w in re.split(r"[^\w'\u0900-\u097F]+", (text or "").lower().replace("’", "'")) if w]
    return all(w in _SORRY_FILLER for w in words)


# ---------------------------------------------------------------------------
# The whole call
# ---------------------------------------------------------------------------


@dataclass
class CallSession:
    session_id: str
    sheet: CharacterSheet
    player: PlayerProfile
    distinct_id: str = ""
    started_at: str = field(default_factory=utc_now_iso)
    ended_at: Optional[str] = None

    turns: List[TurnRecord] = field(default_factory=list)
    transcript: List[Dict[str, Any]] = field(default_factory=list)
    ended: bool = False
    wrap_up_due: bool = False
    end_reason: Optional[str] = None
    duration_seconds: int = 0

    outcome: Optional[str] = None
    result_payload: Optional[Dict[str, Any]] = None
    outcome_fallback_used: bool = False
    debrief: Optional[Dict[str, Any]] = None
    debrief_fallback_used: bool = False
    status: str = "in_progress"  # in_progress | ended | debrief_ready | debrief_failed

    @property
    def character_id(self) -> str:
        return self.sheet.id

    @property
    def state(self) -> CallState:
        return compute_call_state(self.turns)

    # -- what the player says ------------------------------------------------

    def add_player_text(self, text: str, silence_before_s: float = 0.0) -> TurnRecord:
        """
        Speech recognition sometimes splits one sentence in two. If the player heard no reply since
        their last words, this is the same turn, not a new one.
        """
        prev = self.turns[-1] if self.turns else None
        if prev is not None and not prev.was_heard:
            prev.user_raw = f"{prev.user_raw} {text}".strip()
            prev.user_roman = ""
            prev.segments = []
            prev.npc_roman = ""
            prev.eval = None
            prev.eval_status = "none"
            prev.eval_version += 1
            self._drop_unheard(prev)
            for item in reversed(self.transcript):
                if item.get("turn") == prev.turn_index and item["who"] == "player":
                    item["text"] = prev.user_raw
                    break
            return prev
        turn = TurnRecord(turn_index=len(self.turns) + 1, user_raw=text, silence_before_s=silence_before_s)
        self.turns.append(turn)
        self.transcript.append({"who": "player", "text": text, "turn": turn.turn_index})
        return turn

    def _drop_unheard(self, turn: TurnRecord) -> None:
        self.transcript = [
            i for i in self.transcript if not (i["who"] == "character" and i.get("turn") == turn.turn_index)
        ]

    # -- what they reply -----------------------------------------------------

    def add_heard_reply(self, text: str) -> Optional[TurnRecord]:
        """
        Save what the player actually heard. Returns the turn it belongs to, or None for lines that
        aren't replies (the opening, silence check-ins).
        """
        heard = " ".join((text or "").split())
        if not heard:
            return None
        for turn in reversed(self.turns[-2:]):
            for seg in turn.segments:
                if seg.heard is None and _is_part_of(heard, seg.generated):
                    seg.heard = heard
                    self.transcript.append({"who": "character", "text": heard, "turn": turn.turn_index})
                    return turn
        self.transcript.append({"who": "character", "text": heard, "turn": None})
        return None

    def settle_last_reply(self) -> None:
        """They hung up themselves, so everything they said was played. Make sure it is on record."""
        for turn in self.turns[-1:]:
            for seg in turn.segments:
                if seg.heard is None and seg.generated.strip():
                    seg.heard = " ".join(seg.generated.split())
                    self.transcript.append({"who": "character", "text": seg.heard, "turn": turn.turn_index})

    @property
    def player_spoke(self) -> bool:
        return any(t.user_raw.strip() for t in self.turns)

    def eval_ready_for_next_reply(self, current: TurnRecord) -> bool:
        """A late or failed check on the last reply means "not yet"."""
        earlier = [t for t in self.turns if t.turn_index < current.turn_index]
        return bool(earlier) and earlier[-1].eval_status == "done"


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", (text or "").lower(), flags=re.UNICODE)


def _is_part_of(heard: str, generated: str) -> bool:
    h, g = _norm(heard), _norm(generated)
    if not h or not g:
        return False
    return h in g or g in h or (len(h) > 12 and h[: max(12, len(h) - 6)] in g)
