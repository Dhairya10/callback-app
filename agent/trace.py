from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from .config import ScenarioConfig, Settings
from .guard import format_limit_display
from .session import CallSession


def is_dev_trace_enabled() -> bool:
    return os.environ.get("DEV_TRACE", "").strip().lower() in ("1", "true", "yes", "on")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class DevTracer:
    """
    Developer-only observability tracer gated by `DEV_TRACE=1` (off in production).
      1. Prints compact, color-coded step-by-step blocks to the terminal via `rich`.
      2. Appends full per-step I/O payloads to `<SESSION_LOG_DIR>/<session_id>.events.jsonl`
         for the local-only sidecar inspector (`tools/inspector.py`, never exposed to users).
    """

    def __init__(
        self,
        session_id: str,
        log_dir: Optional[Path] = None,
        enabled: Optional[bool] = None,
        console: Optional[Console] = None,
    ) -> None:
        self.session_id = session_id
        self.enabled = is_dev_trace_enabled() if enabled is None else bool(enabled)
        self.log_dir = Path(log_dir or os.environ.get("SESSION_LOG_DIR", "./agent/logs/sessions"))
        self._events_path = self.log_dir / f"{session_id}.events.jsonl"
        self._console = console or Console(highlight=False, soft_wrap=True)
        self._t0 = time.monotonic()

        if self.enabled:
            try:
                self.log_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass

    def _emit(self, event_type: str, data: Dict[str, Any], turn_index: Optional[int] = None) -> None:
        if not self.enabled:
            return
        record = {
            "ts": _utc_now(),
            "elapsed_s": round(time.monotonic() - self._t0, 3),
            "session_id": self.session_id,
            "turn_index": turn_index,
            "type": event_type,
            "data": data,
        }
        try:
            with self._events_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _print(self, *args: Any, **kwargs: Any) -> None:
        if not self.enabled:
            return
        try:
            self._console.print(*args, **kwargs)
        except Exception:
            pass

    def call_start(
        self,
        session: CallSession,
        scenario: ScenarioConfig,
        settings: Settings,
        connect_wait_ms: int,
    ) -> None:
        if not self.enabled:
            return
        payload = {
            "scenario_id": scenario.id,
            "scenario_name": scenario.internal_name,
            "npc_name": scenario.npc_name,
            "character": session.character,
            "engine_mode": session.engine_mode,
            "connect_wait_ms": connect_wait_ms,
            "models": {
                "engine": session.engine_mode,
                "stt": f"{settings.stt.model} ({settings.stt.mode}, VAD {settings.silence.vad_min_silence_ms}ms)",
                "tts": f"{settings.voices.model} ({settings.voices.speaker_for(scenario.id)}, default=en-IN)",
                "judge": (
                    f"{settings.judge.model} ({settings.judge.apply_mode}, {settings.judge.timeout_seconds}s)"
                    if session.engine_mode == "rules_judge"
                    else "disabled (llm_tools)"
                ),
                "character": f"{settings.character.provider}:{settings.character.model} ({settings.character.effort})",
                "thought": f"{settings.thought.provider}:{settings.thought.model} ({settings.thought.effort})",
                "debrief": f"{settings.debrief.provider}:{settings.debrief.model} ({settings.debrief.effort})",
            },
            "initial_state": {
                "trust": session.trust,
                "patience": session.patience,
                "limit": format_limit_display(session.scenario_id, session.limit),
                "current_offer": format_limit_display(session.scenario_id, session.current_offer),
                "secret_state": session.secret_state,
            },
        }
        self._emit("call_start", payload)

        header = (
            f"[bold cyan]CALL STARTED[/bold cyan]  [bold]{scenario.display_name}[/bold] vs "
            f"[bold]{session.character.title()}[/bold]  [dim]({self.session_id})[/dim]\n"
            f"[dim]STT[/dim] {payload['models']['stt']}  ·  [dim]TTS[/dim] {payload['models']['tts']}\n"
            f"[dim]Judge[/dim] {payload['models']['judge']}  ·  [dim]LLM[/dim] {payload['models']['character']}\n"
            f"[dim]Start[/dim] trust={session.trust} patience={session.patience} "
            f"limit={payload['initial_state']['limit']} connect={connect_wait_ms}ms"
        )
        self._print(Panel(header, border_style="cyan", expand=False))

    def stt(
        self,
        turn_index: int,
        user_raw: str,
        timing_flags: Dict[str, bool],
        extracted_amounts: List[Dict[str, Any]],
        speech_dur_s: float = 0.0,
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "stt",
            {
                "user_raw": user_raw,
                "word_count": len(user_raw.split()),
                "speech_dur_s": round(speech_dur_s, 2),
                "timing_flags": dict(timing_flags),
                "extracted_amounts": list(extracted_amounts),
            },
            turn_index=turn_index,
        )
        active_tflags = [k for k, v in timing_flags.items() if v]
        amt_str = ", ".join(f"{a['raw']}→{a['value']}" for a in extracted_amounts) if extracted_amounts else "none"
        tf_str = f"  [yellow]timing={active_tflags}[/yellow]" if active_tflags else ""
        self._print(
            f"\n[bold white]━━ TURN {turn_index} ━━[/bold white]\n"
            f"  [bold blue][STT][/bold blue]    \"{user_raw}\"\n"
            f"           [dim]words={len(user_raw.split())} amounts={amt_str}[/dim]{tf_str}"
        )

    def judge(
        self,
        turn_index: int,
        latency_ms: int,
        input_text: str,
        probabilities: Dict[str, float],
        thresholds: Dict[str, float],
        flags: Dict[str, bool],
        suppressed: List[Dict[str, str]],
        timed_out: bool = False,
        error: Optional[str] = None,
    ) -> None:
        if not self.enabled:
            return
        fired = sorted(k for k, v in flags.items() if v)
        near_misses: Dict[str, float] = {}
        for qid, prob in probabilities.items():
            th = float(thresholds.get(qid, 0.5))
            if not flags.get(qid, False) and prob >= max(0.25, th - 0.18):
                near_misses[qid] = round(prob, 3)

        self._emit(
            "judge",
            {
                "latency_ms": latency_ms,
                "timed_out": timed_out,
                "error": error,
                "input_text": input_text,
                "probabilities": {k: round(float(v), 4) for k, v in probabilities.items()},
                "thresholds": {k: float(thresholds.get(k, 0.5)) for k in probabilities},
                "fired_flags": fired,
                "suppressed_conflicts": suppressed,
                "near_misses": near_misses,
            },
            turn_index=turn_index,
        )

        if timed_out or error:
            self._print(
                f"  [bold red][JUDGE][/bold red]  {latency_ms}ms  [red]FALLBACK ({error or 'timeout'})[/red]"
            )
            return

        fired_txt = ", ".join(f"{f}({probabilities.get(f, 0):.2f})" for f in fired) or "none"
        supp_txt = (
            "  [magenta]suppressed=" + ", ".join(f"{s['suppress']}←{s['if_true']}" for s in suppressed) + "[/magenta]"
            if suppressed
            else ""
        )
        nm_txt = (
            "  [dim]near=" + ", ".join(f"{k}:{v:.2f}" for k, v in near_misses.items()) + "[/dim]"
            if near_misses
            else ""
        )
        self._print(
            f"  [bold magenta][JUDGE][/bold magenta]  {latency_ms}ms  fired=[bold]{fired_txt}[/bold]{supp_txt}{nm_txt}"
        )

    def rules(
        self,
        turn_index: int,
        before: Dict[str, Any],
        after: Dict[str, Any],
        delta_trust: int,
        delta_patience: int,
        private_note: str,
        forced_exit: bool = False,
        forced_line: Optional[str] = None,
        closing_complete: bool = False,
        streaks: Optional[Dict[str, int]] = None,
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "rules",
            {
                "before": before,
                "after": after,
                "delta_trust": delta_trust,
                "delta_patience": delta_patience,
                "private_note": private_note,
                "forced_exit": forced_exit,
                "forced_line": forced_line,
                "closing_complete": closing_complete,
                "streaks": dict(streaks or {}),
            },
            turn_index=turn_index,
        )
        dt_color = "green" if delta_trust > 0 else ("red" if delta_trust < 0 else "dim")
        dp_color = "green" if delta_patience > 0 else ("red" if delta_patience < 0 else "dim")
        extra = ""
        if forced_exit:
            extra = "  [bold red]FORCED EXIT[/bold red]"
        elif closing_complete:
            extra = "  [bold green]DEAL CLOSING COMPLETE[/bold green]"
        elif after.get("phase") == "CLOSING_FINAL_REPLY":
            extra = f"  [bold green]DEAL STRUCK: {after.get('agreed_deal')}[/bold green]"

        self._print(
            f"  [bold yellow][RULES][/bold yellow]  "
            f"trust {before['trust']}→{after['trust']} ([{dt_color}]{delta_trust:+d}[/{dt_color}])  "
            f"patience {before['patience']}→{after['patience']} ([{dp_color}]{delta_patience:+d}[/{dp_color}])  "
            f"limit={after['limit']}  offer={after['current_offer']}  secret={after['secret_state']}{extra}"
        )

    def guard_rewrite(
        self,
        turn_index: int,
        original: str,
        rewritten: str,
        reason: str,
        bad_value: Optional[str] = None,
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "guard",
            {
                "original": original,
                "rewritten": rewritten,
                "reason": reason,
                "bad_value": bad_value,
            },
            turn_index=turn_index,
        )
        self._print(
            f"  [bold red][GUARD][/bold red]  BLOCKED ({reason}: {bad_value})\n"
            f"           [dim]orig:[/dim] {original}\n"
            f"           [dim]safe:[/dim] {rewritten}"
        )

    def llm_reply(
        self,
        turn_index: int,
        npc_raw: str,
        first_sentence_ms: Optional[int],
        clue_dropped: bool,
        rewrites: int = 0,
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "llm_reply",
            {
                "npc_raw": npc_raw,
                "first_sentence_ms": first_sentence_ms,
                "clue_dropped": clue_dropped,
                "guard_rewrites": rewrites,
            },
            turn_index=turn_index,
        )
        fs_txt = f"{first_sentence_ms}ms" if first_sentence_ms is not None else "-"
        clue_txt = "  [bold cyan]CLUE DROPPED[/bold cyan]" if clue_dropped else ""
        rw_txt = f"  [red]rewrites={rewrites}[/red]" if rewrites else ""
        self._print(
            f"  [bold green][LLM][/bold green]    first_sent={fs_txt}{clue_txt}{rw_txt}\n"
            f"           \"{npc_raw}\""
        )

    def tool_call(
        self,
        turn_index: Optional[int],
        name: str,
        args: Dict[str, Any],
        accepted: bool,
        message: str,
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "guard" if not accepted else "timer",
            {
                "name": f"tool:{name}",
                "detail": f"accepted={accepted} args={args} msg={message}",
                "original": f"{name}({args})",
                "rewritten": message,
                "reason": f"tool_{name}_blocked",
                "bad_value": str(args),
            },
            turn_index=turn_index,
        )
        color = "green" if accepted else "red"
        self._print(
            f"  [bold {color}][TOOL][/bold {color}]   {name}({args}) → [{color}]{'OK' if accepted else 'BLOCKED'}[/{color}] {message}"
        )

    def tts_speak(self, turn_index: int, speaker: str, turn_e2e_ms: int, lang: str = "en-IN") -> None:
        if not self.enabled:
            return
        self._emit(
            "tts_speak",
            {"speaker": speaker, "lang": lang, "turn_e2e_ms": turn_e2e_ms},
            turn_index=turn_index,
        )
        e2e_color = "green" if turn_e2e_ms <= 2000 else ("yellow" if turn_e2e_ms <= 2500 else "red")
        self._print(
            f"  [bold cyan][TTS][/bold cyan]    speaker={speaker}  lang={lang}  "
            f"user_end→speak=[bold {e2e_color}]{turn_e2e_ms}ms[/bold {e2e_color}]"
        )

    def thought(
        self,
        turn_index: int,
        thought_raw: Optional[Dict[str, str]],
        user_roman: str,
        npc_roman: str,
        latency_ms: int,
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "thought",
            {
                "latency_ms": latency_ms,
                "thought_raw": thought_raw,
                "user_roman": user_roman,
                "npc_roman": npc_roman,
            },
            turn_index=turn_index,
        )
        if thought_raw:
            chain = f"{thought_raw.get('heard', '')} → {thought_raw.get('means', '')} → {thought_raw.get('decided', '')}"
        else:
            chain = "(none)"
        self._print(
            f"  [dim][BG T{turn_index}][/dim]  thought({latency_ms}ms): [italic]{chain}[/italic]"
        )

    def timer_event(self, name: str, detail: str = "") -> None:
        if not self.enabled:
            return
        self._emit("timer", {"name": name, "detail": detail})
        self._print(f"  [dim][TIMER]  {name}{' · ' + detail if detail else ''}[/dim]")

    def call_end(self, session: CallSession, result: Dict[str, Any], reason: str) -> None:
        if not self.enabled:
            return
        payload = {
            "reason": reason,
            "result": result,
            "duration_seconds": session.duration_seconds,
            "final_state": {
                "trust": session.trust,
                "patience": session.patience,
                "limit": format_limit_display(session.scenario_id, session.limit),
                "current_offer": format_limit_display(session.scenario_id, session.current_offer),
                "secret_state": session.secret_state,
                "agreed_deal": session.agreed_deal,
            },
        }
        self._emit("call_end", payload)
        color = result.get("color", "red")
        style = "green" if color == "green" else ("yellow" if color == "amber" else "red")
        self._print(
            Panel(
                f"[bold {style}]{result.get('headline')}[/bold {style}]  "
                f"({result.get('outcome')}, {session.duration_seconds}s, reason={reason})\n"
                f"final trust={session.trust} patience={session.patience} "
                f"secret={session.secret_state} wait_faces={result.get('wait_faces')}",
                title="CALL ENDED",
                border_style=style,
                expand=False,
            )
        )

    def debrief(
        self,
        latency_ms: int,
        status: str,
        fallback_used: bool,
        prompt_input: str,
        raw_output: Dict[str, Any],
        validated_output: Optional[Dict[str, Any]],
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "debrief",
            {
                "latency_ms": latency_ms,
                "status": status,
                "fallback_used": fallback_used,
                "prompt_input": prompt_input,
                "raw_output": raw_output,
                "validated_output": validated_output,
            },
        )
        moments = (validated_output or {}).get("moments") or []
        trick = (validated_output or {}).get("next_time_trick")
        lines = [
            f"[bold magenta]DEBRIEF[/bold magenta] ({status}, {latency_ms}ms, fallback={fallback_used}, trick={trick})"
        ]
        for m in moments:
            lines.append(
                f"  · T{m['turn_index']} [{m['mark'].upper()}] \"{m['player_quote']}\" → {' / '.join(m['thoughts'])}"
            )
        if not moments:
            lines.append("  · (no moments)")
        self._print(Text.from_markup("\n".join(lines)))
