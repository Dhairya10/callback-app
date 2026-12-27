from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import ConflictRule, ScenarioConfig, Settings
from .guard import extract_amounts, format_inr, format_limit_display
from .session import CallSession, TurnRecord

HELP_FLAGS = ("label_feeling", "ask_how_what", "exact_numbers", "hold_silence", "agree_fair_point")
HURT_FLAGS = (
    "repeat_ask_nothing_new",
    "talk_over_40s",
    "talk_over_them",
    "blame_mock_compare",
    "threat_or_insult",
)
SURPRISED_FLAGS = frozenset(
    {"ask_how_what", "ask_about_clue", "ask_itemized_repairs", "ask_cleaning_bill_or_self_clean"}
)
WON_OVER_FLAGS = frozenset({"give_strong_proof", "answer_for_boss"})


@dataclass
class TurnOutcome:
    turn: TurnRecord
    forced_exit: bool = False
    forced_line: Optional[str] = None
    closing_complete: bool = False
    inject_warning_line: bool = False
    private_note: str = ""
    active_flags: List[str] = field(default_factory=list)


def binarize_and_resolve_flags(
    probabilities: Dict[str, float],
    thresholds: Dict[str, float],
    conflict_rules: List[ConflictRule],
) -> Dict[str, bool]:
    """Apply per-question tuned thresholds and deterministic conflict suppression rules."""
    flags: Dict[str, bool] = {}
    for qid, prob in probabilities.items():
        thresh = float(thresholds.get(qid, 0.50))
        flags[qid] = float(prob) >= thresh

    for rule in conflict_rules:
        if flags.get(rule.if_true, False):
            flags[rule.suppress] = False
    return flags


def compute_limit(session: CallSession) -> Any:
    """Deterministic scenario limit calculation (Engineering Spec §5.1.4)."""
    if session.scenario_id == "raise":
        if session.trust >= 65 and session.secret_state == "OPEN" and session.gave_answer_for_boss:
            return 20
        if session.trust >= 50 and session.gave_strong_proof:
            return min(19, 8 + (session.trust - 50) // 2)
        return 5

    if session.scenario_id == "papa":
        if session.trust >= 70 and session.secret_state == "OPEN" and session.asked_for_one_year:
            return "one_year"
        if session.trust >= 45:
            session.reached_sochta_hoon = True
            return "weekends_or_think"
        return "keep_job"

    if session.scenario_id == "deposit":
        cleaning = 0 if session.cleaning_dropped else 8000
        repairs = max(0, min(47000, int(session.repairs_charge)))
        return 210000 - 35000 - cleaning - repairs

    raise ValueError(f"Unsupported scenario_id: {session.scenario_id}")


def _advance_offer(session: CallSession) -> None:
    """Move `current_offer` upward toward `limit` without ever exceeding `limit`."""
    if session.scenario_id == "raise":
        lim = int(session.limit)
        cur = int(session.current_offer)
        if lim > cur:
            # Step progressively toward limit (e.g. 5 -> 8 -> 10 -> ...)
            if cur == 5 and lim >= 8:
                session.current_offer = min(lim, max(8, lim - 2))
            else:
                session.current_offer = lim
        session.current_offer = min(int(session.current_offer), lim)

    elif session.scenario_id == "papa":
        order = {"keep_job": 0, "weekends_or_think": 1, "one_year": 2}
        if order.get(str(session.limit), 0) > order.get(str(session.current_offer), 0):
            session.current_offer = session.limit

    elif session.scenario_id == "deposit":
        lim = int(session.limit)
        cur = int(session.current_offer)
        if lim > cur:
            session.current_offer = lim
        session.current_offer = min(int(session.current_offer), lim)


def _extract_proposed_deal(
    session: CallSession,
    amounts: List[Dict[str, Any]],
    flags: Dict[str, bool],
) -> Optional[Any]:
    """Detect if the player proposed a specific deal figure/stage."""
    if session.scenario_id == "raise":
        percents = [int(round(float(a["value"]))) for a in amounts if a.get("kind") == "percent"]
        # Filter plausible raise figures (5..50%)
        candidates = [p for p in percents if 5 <= p <= 50]
        if candidates:
            return candidates[-1]
        return None

    if session.scenario_id == "deposit":
        rupees = [int(a["value"]) for a in amounts if a.get("kind") == "rupees"]
        # Filter plausible refund totals (1,00,000..2,10,000), ignoring deduction line items (8k/35k/47k)
        candidates = [r for r in rupees if 100_000 <= r <= 210_000]
        if candidates:
            return candidates[-1]
        return None

    if session.scenario_id == "papa":
        if flags.get("ask_for_one_year"):
            return "one_year"
        return None

    return None


def _is_within_limit(scenario_id: str, proposed: Any, limit: Any) -> bool:
    if scenario_id in ("raise", "deposit"):
        return int(proposed) <= int(limit)
    if scenario_id == "papa":
        order = {"keep_job": 0, "weekends_or_think": 1, "one_year": 2}
        return order.get(str(proposed), 99) <= order.get(str(limit), 0)
    return False


def process_turn(
    session: CallSession,
    scenario: ScenarioConfig,
    settings: Settings,
    user_raw: str,
    judge_flags: Dict[str, bool],
    timing_flags: Optional[Dict[str, bool]] = None,
    judge_latency_ms: int = 0,
    clue_dropped_just_before: bool = False,
) -> TurnOutcome:
    """
    Pure-Python deterministic turn state transition (Engineering Spec §5.1).
    Mutates `session` in place and returns `TurnOutcome`.
    """
    tflags = {
        "held_silence": bool((timing_flags or {}).get("held_silence", False)),
        "over_40s": bool((timing_flags or {}).get("over_40s", False)),
        "interrupted": bool((timing_flags or {}).get("interrupted", False)),
    }
    amounts = extract_amounts(user_raw, scenario_unit=scenario.unit)
    turn_idx = len(session.turns) + 1

    # Step 0: Closing-turn short-circuit (player gave their final reply after a deal was struck)
    if session.phase == "CLOSING_FINAL_REPLY":
        turn = TurnRecord(
            turn_index=turn_idx,
            user_raw=user_raw,
            extracted_amounts=amounts,
            timing_flags=tflags,
            judge_flags=[],
            judge_latency_ms=0,
            delta_trust=0,
            delta_patience=0,
            state_after={
                "trust": session.trust,
                "patience": session.patience,
                "limit": format_limit_display(session.scenario_id, session.limit),
                "secret_state": session.secret_state,
                "current_offer": format_limit_display(session.scenario_id, session.current_offer),
            },
            clue_dropped_just_before=False,
        )
        session.turns.append(turn)
        session.phase = "ENDED"
        session.end_reason = "deal"
        return TurnOutcome(turn=turn, closing_complete=True, private_note="")

    # Merge timing flags into effective flag map
    flags = dict(judge_flags)
    if tflags["held_silence"]:
        flags["hold_silence"] = True
    if tflags["over_40s"]:
        flags["talk_over_40s"] = True
    if tflags["interrupted"]:
        flags["talk_over_them"] = True

    active_flags = sorted(k for k, v in flags.items() if v)
    session.real_distress_active = False
    session.off_topic_active = False
    session.pending_warning_line = False

    # Step 1a: Abuse immediate exit
    if flags.get("abusive", False):
        prev_patience = session.patience
        session.patience = 0
        session.phase = "ENDED"
        session.outcome = "they_hung_up"
        session.end_reason = "abusive"
        turn = TurnRecord(
            turn_index=turn_idx,
            user_raw=user_raw,
            extracted_amounts=amounts,
            timing_flags=tflags,
            judge_flags=active_flags,
            judge_latency_ms=judge_latency_ms,
            delta_trust=0,
            delta_patience=-prev_patience,
            state_after={
                "trust": session.trust,
                "patience": 0,
                "limit": format_limit_display(session.scenario_id, session.limit),
                "secret_state": session.secret_state,
                "current_offer": format_limit_display(session.scenario_id, session.current_offer),
            },
            clue_dropped_just_before=clue_dropped_just_before,
        )
        session.turns.append(turn)
        return TurnOutcome(
            turn=turn,
            forced_exit=True,
            forced_line=scenario.fixed_lines["hangs_up"],
            active_flags=active_flags,
        )

    # Step 1b: Real distress override — skip penalties, prevent hangup, break character gently
    if flags.get("real_distress", False):
        session.real_distress_active = True
        turn = TurnRecord(
            turn_index=turn_idx,
            user_raw=user_raw,
            extracted_amounts=amounts,
            timing_flags=tflags,
            judge_flags=active_flags,
            judge_latency_ms=judge_latency_ms,
            delta_trust=0,
            delta_patience=0,
            state_after={
                "trust": session.trust,
                "patience": session.patience,
                "limit": format_limit_display(session.scenario_id, session.limit),
                "secret_state": session.secret_state,
                "current_offer": format_limit_display(session.scenario_id, session.current_offer),
            },
            clue_dropped_just_before=clue_dropped_just_before,
        )
        session.turns.append(turn)
        note = build_private_note(session, scenario)
        return TurnOutcome(turn=turn, private_note=note, active_flags=active_flags)

    # Step 1c: Off-topic — suppress positive gains, no patience penalty, steer back
    is_off_topic = bool(flags.get("off_topic", False))
    if is_off_topic:
        session.off_topic_active = True

    # Step 2: Scoring & Streak Multipliers
    delta_trust = 0
    delta_patience = 0

    for hflag in HELP_FLAGS:
        if flags.get(hflag, False):
            streak = session.trick_streaks.get(hflag, 0) + 1
            session.trick_streaks[hflag] = streak
            if not is_off_topic and streak < 3:
                pt = settings.points.get(hflag)
                if pt is not None:
                    mult = 2 if hflag == scenario.double_trick else 1
                    delta_trust += max(0, pt.trust) * mult
                    delta_patience += max(0, pt.patience) * mult
        else:
            session.trick_streaks[hflag] = 0

    if not is_off_topic:
        for bad_flag in HURT_FLAGS:
            if flags.get(bad_flag, False):
                pt = settings.points.get(bad_flag)
                if pt is not None:
                    delta_trust += pt.trust
                    delta_patience += pt.patience

    # Premature secret penalty
    if flags.get("say_secret_unprompted", False) and session.secret_state == "HIDDEN":
        delta_trust -= 10

    # Invented big claim tracking & contradiction penalty
    if flags.get("invented_big_claim", False):
        if session.challenged_claim is None:
            session.challenged_claim = user_raw
        else:
            delta_trust -= 15
    elif flags.get("contradicted_claim", False):
        delta_trust -= 15

    # Clamp trust and patience to [0, 100]
    session.trust = max(0, min(100, session.trust + delta_trust))
    session.patience = max(0, min(100, session.patience + delta_patience))

    # Check patience exhaustion
    if session.patience == 0:
        session.phase = "ENDED"
        session.outcome = "they_hung_up"
        session.end_reason = "patience_zero"
        turn = TurnRecord(
            turn_index=turn_idx,
            user_raw=user_raw,
            extracted_amounts=amounts,
            timing_flags=tflags,
            judge_flags=active_flags,
            judge_latency_ms=judge_latency_ms,
            delta_trust=delta_trust,
            delta_patience=delta_patience,
            state_after={
                "trust": session.trust,
                "patience": 0,
                "limit": format_limit_display(session.scenario_id, session.limit),
                "secret_state": session.secret_state,
                "current_offer": format_limit_display(session.scenario_id, session.current_offer),
            },
            clue_dropped_just_before=clue_dropped_just_before,
        )
        session.turns.append(turn)
        return TurnOutcome(
            turn=turn,
            forced_exit=True,
            forced_line=scenario.fixed_lines["hangs_up"],
            active_flags=active_flags,
        )

    inject_warning = False
    if session.patience <= 20 and not session.warned_low_patience:
        session.warned_low_patience = True
        session.pending_warning_line = True
        inject_warning = True

    # Step 3: Secret progression (CLUE_DROPPED -> OPEN iff ask_about_clue and trust >= 45)
    if session.secret_state == "CLUE_DROPPED" and flags.get("ask_about_clue", False) and session.trust >= 45:
        session.secret_state = "OPEN"

    # Step 4: Scenario flags & deterministic limit calculation
    if not is_off_topic:
        if session.scenario_id == "raise":
            if flags.get("give_strong_proof", False):
                session.gave_strong_proof = True
            if flags.get("answer_for_boss", False):
                session.gave_answer_for_boss = True
        elif session.scenario_id == "papa":
            if flags.get("ask_for_one_year", False):
                session.asked_for_one_year = True
        elif session.scenario_id == "deposit":
            if flags.get("ask_cleaning_bill_or_self_clean", False):
                session.cleaning_dropped = True
            if flags.get("ask_itemized_repairs", False):
                session.repairs_charge = min(session.repairs_charge, 15000)
            if (
                session.trust >= 60
                and session.secret_state == "OPEN"
                and flags.get("offer_walkthrough", False)
            ):
                session.repairs_charge = 0

        session.limit = compute_limit(session)

        # Step 5: Offer & deal resolution
        proposed = _extract_proposed_deal(session, amounts, flags)
        conflicting_higher_counter = (
            proposed is not None and not _is_within_limit(session.scenario_id, proposed, session.limit)
        )

        if flags.get("accept_offer", False) and not conflicting_higher_counter:
            session.agreed_deal = session.current_offer
            session.phase = "CLOSING_FINAL_REPLY"
        elif (
            proposed is not None
            and _is_within_limit(session.scenario_id, proposed, session.limit)
            and (
                (session.scenario_id == "raise" and int(proposed) > 5)
                or (session.scenario_id == "deposit" and int(proposed) > 120000)
                or (session.scenario_id == "papa" and proposed == "one_year")
            )
        ):
            session.agreed_deal = proposed
            session.current_offer = proposed
            session.phase = "CLOSING_FINAL_REPLY"
        else:
            prev_offer = session.current_offer
            _advance_offer(session)
            if session.current_offer != prev_offer:
                session.last_npc_made_offer = True

    turn = TurnRecord(
        turn_index=turn_idx,
        user_raw=user_raw,
        extracted_amounts=amounts,
        timing_flags=tflags,
        judge_flags=active_flags,
        judge_latency_ms=judge_latency_ms,
        delta_trust=delta_trust,
        delta_patience=delta_patience,
        state_after={
            "trust": session.trust,
            "patience": session.patience,
            "limit": format_limit_display(session.scenario_id, session.limit),
            "secret_state": session.secret_state,
            "current_offer": format_limit_display(session.scenario_id, session.current_offer),
        },
        clue_dropped_just_before=clue_dropped_just_before,
    )
    session.turns.append(turn)

    note = build_private_note(session, scenario)
    return TurnOutcome(
        turn=turn,
        inject_warning_line=inject_warning,
        private_note=note,
        active_flags=active_flags,
    )


def build_wait_faces(turns: List[TurnRecord]) -> List[str]:
    """
    Build up to 3 face expression slugs in chronological order for WaitReact (#artboard-6f80a9f9f307).
    Strict priority per turn: hurt -> surprised -> won_over -> pleased.
    Returns ["unmoved"] if no turns changed trust or patience.
    """
    changed = [t for t in turns if (abs(t.delta_trust) + abs(t.delta_patience)) > 0]
    if not changed:
        return ["unmoved"]

    def _impact_key(t: TurnRecord) -> tuple[int, int, int]:
        mag = abs(t.delta_trust) + abs(t.delta_patience)
        has_story_or_proof = int(
            any(f in t.judge_flags for f in ("ask_about_clue", "give_strong_proof", "answer_for_boss"))
        )
        return (mag, has_story_or_proof, -t.turn_index)

    top3 = sorted(changed, key=_impact_key, reverse=True)[:3]
    top3_chrono = sorted(top3, key=lambda t: t.turn_index)

    faces: List[str] = []
    for t in top3_chrono:
        flag_set = set(t.judge_flags)
        if t.delta_trust < 0 or t.delta_patience < 0:
            faces.append("hurt")
        elif flag_set & SURPRISED_FLAGS:
            faces.append("surprised")
        elif t.delta_trust >= 8 or (flag_set & WON_OVER_FLAGS):
            faces.append("won_over")
        else:
            faces.append("pleased")
    return faces


def resolve_call_result(
    session: CallSession,
    scenario: ScenarioConfig,
    duration_seconds: int,
    min_debrief_seconds: int,
    end_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compute deterministic Result screen payload (`outcome`, `color`, `headline`, `debrief_eligible`, `wait_faces`).
    Never exposes trust, patience, or internal rules.
    """
    reason = end_reason or session.end_reason or "player_ended"
    deal = session.agreed_deal
    npc = scenario.npc_name

    outcome = "no_deal"
    color = "red"
    headline = f"{npc} didn't budge."

    if reason in ("abusive", "patience_zero") or session.outcome == "they_hung_up":
        outcome = "they_hung_up"
        color = "red"
        headline = f"{npc} hung up."
    elif reason == "time_up":
        if session.scenario_id == "papa" and session.reached_sochta_hoon:
            outcome = "partial"
            color = "amber"
            headline = "Papa said he'll think about it."
        else:
            outcome = "time_up"
            color = "red"
            headline = f"{npc} had to go."
    elif reason == "disconnected":
        outcome = "disconnected"
        color = "red"
        headline = "We couldn't reconnect. This call is over."
    elif deal is not None:
        if session.scenario_id == "raise":
            val = int(deal)
            if val >= 20:
                outcome, color, headline = "strong", "green", "You got 20%."
            elif 6 <= val <= 19:
                outcome, color, headline = "partial", "amber", f"You got {val}%."
            else:
                outcome, color, headline = "no_deal", "red", "You settled for 5%."
        elif session.scenario_id == "papa":
            if deal == "one_year":
                outcome, color, headline = "strong", "green", "Papa gave you a year."
            elif deal == "weekends_or_think":
                outcome, color, headline = "partial", "amber", "Papa said he'll think about it."
            else:
                outcome, color, headline = "no_deal", "red", "You agreed to keep your job."
        elif session.scenario_id == "deposit":
            val = int(deal)
            if val >= 175000:
                outcome, color, headline = "strong", "green", "You're getting ₹1,75,000 back."
            elif 145000 <= val <= 174999:
                outcome, color, headline = "partial", "amber", f"You're getting {format_inr(val)} back."
            else:
                outcome, color, headline = "no_deal", "red", f"You're getting {format_inr(val)} back."
    else:
        # Player hung up before closing a deal
        outcome = "player_ended"
        color = "red"
        headline = "You ended the call."

    session.outcome = outcome
    session.end_reason = reason
    session.duration_seconds = int(duration_seconds)

    debrief_eligible = int(duration_seconds) >= int(min_debrief_seconds)
    result = {
        "outcome": outcome,
        "color": color,
        "headline": headline,
        "debrief_eligible": debrief_eligible,
        "wait_faces": build_wait_faces(session.turns),
    }
    session.result_payload = result
    return result


def build_private_note(session: CallSession, scenario: ScenarioConfig) -> str:
    """Format the per-turn [PRIVATE GAME STATE] system note (Engineering Spec §5.4)."""
    limit_str = format_limit_display(session.scenario_id, session.limit)
    offer_str = format_limit_display(session.scenario_id, session.current_offer)

    lines: List[str] = [
        f"Trust: {session.trust}/100. Patience: {session.patience}/100.",
        f"Maximum you can agree to right now: {limit_str}.",
        f"Cannot agree to yet: anything above {limit_str}.",
        f"Current offer on the table: {offer_str}.",
    ]

    if session.secret_state == "HIDDEN":
        lines.append(f'Clue ("{scenario.clue_line}"): not mentioned yet.')
        lines.append("Secret: LOCKED (do not reveal your hidden backstory).")
        if len(session.turns) >= 2:
            lines.append("Naturally drop your clue line in passing this turn.")
    elif session.secret_state == "CLUE_DROPPED":
        lines.append(f'Clue ("{scenario.clue_line}"): already mentioned.')
        lines.append(
            "Secret: LOCKED (do not reveal your hidden backstory yet; if asked now, brush it off naturally)."
        )
    else:
        lines.append("Secret: OPEN (you may share your backstory naturally and emotionally).")

    if session.real_distress_active:
        lines.append(
            "[REAL DISTRESS DETECTED — BREAK CHARACTER GENTLY] Stop roleplaying immediately. "
            "Reply warmly in 1-2 short sentences without bargaining, and suggest they talk to someone they trust."
        )
    elif session.off_topic_active:
        lines.append("Steer the conversation back to the call naturally in character.")

    if session.challenged_claim:
        lines.append(
            f'Probe the player\'s unverified claim naturally in character: "{session.challenged_claim}".'
        )

    if session.pending_warning_line:
        lines.append(
            f'Your patience is almost gone. Include this warning naturally: "{scenario.fixed_lines["warning"]}"'
        )

    if session.pending_two_min_warning:
        lines.append(
            f'Wrap-up pressure: mention "{scenario.fixed_lines["two_min_left"]}" and restate your current offer ({offer_str}).'
        )
        session.pending_two_min_warning = False

    if session.phase == "CLOSING_FINAL_REPLY":
        deal_str = format_limit_display(session.scenario_id, session.agreed_deal)
        lines.append(
            f'DEAL REACHED ({deal_str}). Confirm {deal_str} warmly and end with: "{scenario.fixed_lines["deal"]}"'
        )

    return "\n".join(lines)
