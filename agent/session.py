from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import ScenarioConfig


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass
class TurnRecord:
    turn_index: int
    user_raw: str
    user_roman: str = ""
    extracted_amounts: List[Dict[str, Any]] = field(default_factory=list)
    timing_flags: Dict[str, bool] = field(
        default_factory=lambda: {"held_silence": False, "over_40s": False, "interrupted": False}
    )
    judge_flags: List[str] = field(default_factory=list)
    judge_latency_ms: int = 0
    delta_trust: int = 0
    delta_patience: int = 0
    state_after: Dict[str, Any] = field(default_factory=dict)
    clue_dropped_just_before: bool = False
    npc_raw: str = ""
    npc_roman: str = ""
    thought_raw: Optional[Dict[str, str]] = None
    turn_e2e_ms: Optional[int] = None
    first_sentence_ms: Optional[int] = None

    @property
    def net_delta(self) -> int:
        return self.delta_trust + self.delta_patience

    def to_internal_dict(self) -> Dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "user_raw": self.user_raw,
            "user_roman": self.user_roman or self.user_raw,
            "extracted_amounts": self.extracted_amounts,
            "timing_flags": dict(self.timing_flags),
            "judge_flags": list(self.judge_flags),
            "judge_latency_ms": self.judge_latency_ms,
            "delta": {"trust": self.delta_trust, "patience": self.delta_patience},
            "state_after": dict(self.state_after),
            "clue_dropped_just_before": self.clue_dropped_just_before,
            "npc_raw": self.npc_raw,
            "thought_raw": dict(self.thought_raw) if self.thought_raw else None,
            "turn_e2e_ms": self.turn_e2e_ms,
            "first_sentence_ms": self.first_sentence_ms,
        }


@dataclass
class CallSession:
    session_id: str
    scenario_id: str
    character: str
    distinct_id: str = ""
    engine_mode: str = "llm_tools"
    substantive_turns: int = 0
    user_initiated_hindi: bool = False
    started_at: str = field(default_factory=utc_now_iso)
    ended_at: Optional[str] = None
    started_monotonic: Optional[float] = None
    paused_duration_s: float = 0.0

    # Core deterministic negotiation state
    trust: int = 40
    patience: int = 80
    secret_state: str = "HIDDEN"  # HIDDEN | CLUE_DROPPED | OPEN
    clue_dropped_on_turn: Optional[int] = None
    phase: str = "ACTIVE"  # ACTIVE | CLOSING_FINAL_REPLY | ENDED
    current_offer: Any = None
    limit: Any = None
    agreed_deal: Any = None
    outcome: Optional[str] = None
    end_reason: Optional[str] = None
    result_payload: Optional[Dict[str, Any]] = None

    # Scenario-specific progression flags
    gave_strong_proof: bool = False
    gave_answer_for_boss: bool = False
    asked_for_one_year: bool = False
    reached_sochta_hoon: bool = False
    cleaning_dropped: bool = False
    repairs_charge: int = 47000

    # Streaks, claims & safety flags
    trick_streaks: Dict[str, int] = field(default_factory=dict)
    challenged_claim: Optional[str] = None
    warned_low_patience: bool = False
    pending_warning_line: bool = False
    pending_two_min_warning: bool = False
    real_distress_active: bool = False
    off_topic_active: bool = False
    pending_silence_bonus: bool = False
    last_npc_made_offer: bool = False
    last_offer_gap_filled_key: Optional[str] = None

    # Turn history & debrief
    turns: List[TurnRecord] = field(default_factory=list)
    debrief: Optional[Dict[str, Any]] = None
    debrief_fallback_used: bool = False
    status: str = "in_progress"  # in_progress | ended | debrief_ready | debrief_failed
    duration_seconds: int = 0

    @classmethod
    def create(
        cls,
        session_id: str,
        scenario: ScenarioConfig,
        character: str,
        distinct_id: str = "",
        engine_mode: str = "llm_tools",
    ) -> "CallSession":
        return cls(
            session_id=session_id,
            scenario_id=scenario.id,
            character=character,
            distinct_id=distinct_id or session_id,
            engine_mode=engine_mode,
            trust=scenario.start_trust,
            patience=scenario.start_patience,
            current_offer=scenario.opening_offer_value,
            limit=scenario.opening_offer_value,
        )

    def mark_clue_dropped(self) -> bool:
        """Transition HIDDEN -> CLUE_DROPPED once when NPC mentions the clue."""
        if self.secret_state == "HIDDEN":
            self.secret_state = "CLUE_DROPPED"
            self.clue_dropped_on_turn = len(self.turns)
            return True
        return False
