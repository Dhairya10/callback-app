from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import CharacterSheet, PlayerProfile

def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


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
    segments: List[ReplySegment] = field(default_factory=list)
    silence_before_s: float = 0.0
    turn_e2e_ms: Optional[int] = None
    first_sentence_ms: Optional[int] = None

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
            "npc_raw": self.npc_raw,
            "silence_before_s": round(self.silence_before_s, 1),
            "turn_e2e_ms": self.turn_e2e_ms,
            "first_sentence_ms": self.first_sentence_ms,
        }


# ---------------------------------------------------------------------------
# The whole call
# ---------------------------------------------------------------------------


@dataclass
class CallSession:
    session_id: str
    sheet: CharacterSheet
    player: PlayerProfile
    distinct_id: str = ""
    livekit_session_id: str = ""  # RM_..., to find the call in LiveKit's dashboard
    voice: str = ""
    log: List[Dict[str, Any]] = field(default_factory=list)  # what the mic, phone and timers did (DevTracer.log)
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
    debrief: Optional[Dict[str, Any]] = None
    debrief_tries: int = 0
    result_by: Optional[str] = None  # the model that wrote the outcome and headline
    moments_by: Optional[str] = None  # the model that wrote the moments
    debrief_problems: List[str] = field(default_factory=list)  # why a model's answer couldn't be used
    status: str = "in_progress"  # in_progress | ended | debrief_ready | debrief_failed

    @property
    def character_id(self) -> str:
        return self.sheet.id

    # -- what the player says ------------------------------------------------

    def add_player_text(self, text: str, silence_before_s: float = 0.0) -> TurnRecord:
        """
        Speech recognition sometimes splits one sentence in two. If the player heard no reply since
        their last words, this is the same turn, not a new one.
        """
        prev = self.turns[-1] if self.turns else None
        if prev is not None and not prev.was_heard:
            prev.user_raw = f"{prev.user_raw} {text}".strip()
            prev.segments = []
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

    def add_heard_reply(self, text: str, silence_before_s: float = 0.0) -> Optional[TurnRecord]:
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
        line: Dict[str, Any] = {"who": "character", "text": heard, "turn": None}
        if self.turns and silence_before_s:
            line["silence_before_s"] = round(silence_before_s, 1)
        self.transcript.append(line)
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


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", (text or "").lower(), flags=re.UNICODE)


def _is_part_of(heard: str, generated: str) -> bool:
    h, g = _norm(heard), _norm(generated)
    if not h or not g:
        return False
    return h in g or g in h or (len(h) > 12 and h[: max(12, len(h) - 6)] in g)
