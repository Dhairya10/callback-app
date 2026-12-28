from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.text import Text

from .config import Settings
from .session import CallSession, CallState, TurnRecord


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

    def call_start(self, session: CallSession, settings: Settings, speaker: str, connect_wait_ms: int) -> None:
        if not self.enabled:
            return
        sheet = session.sheet
        models = {
            "stt": f"{settings.stt.model} ({settings.stt.mode}, VAD {settings.silence.vad_min_silence_ms}ms)",
            "tts": f"{settings.voices.model} ({speaker})",
            "character": f"{settings.character.model} ({settings.character.effort})",
            "thought": f"{settings.thought.model} ({settings.thought.effort})",
            "outcome": f"{settings.outcome.model} ({settings.outcome.effort})",
            "debrief": f"{settings.debrief.model} ({settings.debrief.effort})",
        }
        self._emit(
            "call_start",
            {
                "character_id": sheet.id,
                "npc_name": sheet.name,
                "player": session.player.name,
                "player_gender": session.player.gender,
                "connect_wait_ms": connect_wait_ms,
                "models": models,
                "initial_state": session.state.to_dict(),
            },
        )
        self._print(
            Panel(
                f"[bold cyan]CALL STARTED[/bold cyan]  [bold]{escape(sheet.contact_title)}[/bold]  "
                f"[dim]({self.session_id})[/dim]\n"
                f"[dim]STT[/dim] {models['stt']}  ·  [dim]TTS[/dim] {models['tts']}\n"
                f"[dim]LLM[/dim] {models['character']}  ·  connect={connect_wait_ms}ms",
                border_style="cyan",
                expand=False,
            )
        )

    def creator_start(self, speaker: str, settings: Settings) -> None:
        if not self.enabled:
            return
        models = {
            "tts": f"{settings.voices.model} ({speaker})",
            "character": settings.character.model,
            "creation": f"{settings.creation.model} ({settings.creation.effort})",
        }
        self._emit("creator_start", {"models": models})
        self._print(Panel(f"[bold cyan]CREATE A CHARACTER[/bold cyan]  [dim]({self.session_id})[/dim]", expand=False))

    def creator_line(self, who: str, text: str) -> None:
        if not self.enabled:
            return
        self._emit("creator_line", {"who": who, "text": text})
        self._print(f"  [bold {'green' if who == 'app' else 'blue'}][{who.upper()}][/]  {escape(text)}")

    def creator_done(self, reason: str, result: Dict[str, Any], latency_ms: int) -> None:
        if not self.enabled:
            return
        character = {k: v for k, v in (result.get("character") or {}).items() if k not in ("sealedSheet", "intake")}
        status = "failed" if result.get("failed") else "empty" if result.get("empty") else "created"
        self._emit(
            "creator_done", {"reason": reason, "status": status, "latency_ms": latency_ms, "character": character}
        )
        self._print(f"  [bold magenta][CREATED][/]  {status} ({latency_ms}ms, {reason}) {escape(str(character))}")

    def stt(self, turn_index: int, user_raw: str, silence_before_s: float = 0.0) -> None:
        if not self.enabled:
            return
        words = len(user_raw.split())
        self._emit(
            "stt",
            {"user_raw": user_raw, "word_count": words, "silence_before_s": round(silence_before_s, 1)},
            turn_index=turn_index,
        )
        self._print(
            f"\n[bold white]━━ TURN {turn_index} ━━[/bold white]\n"
            f"  [bold blue][STT][/bold blue]    \"{escape(user_raw)}\"\n"
            f"           [dim]words={words} quiet before={silence_before_s:.1f}s[/dim]"
        )

    def state(self, turn_index: int, state: CallState, yes_allowed: bool, private_note: str) -> None:
        """What was decided before they spoke."""
        if not self.enabled:
            return
        self._emit(
            "state",
            {"state": state.to_dict(), "yes_allowed": yes_allowed, "private_note": private_note},
            turn_index=turn_index,
        )
        verdict = "[green]may say yes[/green]" if yes_allowed else "[yellow]not yet[/yellow]"
        self._print(
            f"  [bold yellow][STATE][/bold yellow]  {verdict}  pushed={state.pushed_back} "
            f"brush-off={state.brush_off_tried} moved={len(state.moved_by)} {state.temperature} hurt={state.hurt_count}"
        )

    def llm_reply(
        self, turn_index: int, npc_raw: str, first_sentence_ms: Optional[int], interrupted: bool = False
    ) -> None:
        if not self.enabled:
            return
        self._emit(
            "llm_reply",
            {"npc_raw": npc_raw, "first_sentence_ms": first_sentence_ms, "interrupted": interrupted},
            turn_index=turn_index,
        )
        cut = "  [red](cut off, this is what was heard)[/red]" if interrupted else ""
        self._print(
            f"  [bold green][LLM][/bold green]    first_sent={first_sentence_ms}ms{cut}\n"
            f"           \"{escape(npc_raw)}\""
        )

    def tool_call(self, turn_index: Optional[int], name: str, accepted: bool = True) -> None:
        detail = "" if accepted else "ignored, the player talked over it"
        self.timer_event(f"tool:{name}", f"turn {turn_index} {detail}".strip())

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

    def thought(self, turn: TurnRecord, state: CallState) -> None:
        if not self.enabled:
            return
        ev = turn.eval
        self._emit(
            "thought",
            {
                "latency_ms": turn.thought_ms,
                "status": turn.eval_status,
                "eval": ev.to_dict() if ev else None,
                "held_silence": turn.held_silence,
                "user_roman": turn.user_roman,
                "npc_roman": turn.npc_roman,
                "state_after": state.to_dict(),
            },
            turn_index=turn.turn_index,
        )
        chain = f"{ev.heard} → {ev.means} → {ev.decided}  ({ev.mood}, {ev.impact})" if ev else "(none)"
        self._print(f"  [dim][BG T{turn.turn_index}][/dim]  thought({turn.thought_ms}ms): [italic]{escape(chain)}[/italic]")

    def timer_event(self, name: str, detail: str = "") -> None:
        if not self.enabled:
            return
        self._emit("timer", {"name": name, "detail": detail})
        self._print(f"  [dim][TIMER]  {name}{' · ' + detail if detail else ''}[/dim]")

    def call_end(self, session: CallSession, reason: str, outcome_ms: int) -> None:
        if not self.enabled:
            return
        result = session.result_payload or {}
        state = session.state
        self._emit(
            "call_end",
            {
                "reason": reason,
                "result": result,
                "outcome_ms": outcome_ms,
                "outcome_fallback_used": session.outcome_fallback_used,
                "duration_seconds": session.duration_seconds,
                "final_state": state.to_dict(),
            },
        )
        style = {"green": "green", "amber": "yellow"}.get(str(result.get("color")), "red")
        self._print(
            Panel(
                f"[bold {style}]{escape(str(result.get('headline')))}[/bold {style}]  "
                f"({result.get('outcome')}, {session.duration_seconds}s, {reason}, {outcome_ms}ms)\n"
                f"agreed={escape(str(state.agreed))} refused={escape(str(state.refused))} "
                f"wait_faces={result.get('wait_faces')}",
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
                f"  · T{m['turn_index']} {m['mark'].upper()} \"{escape(m['player_quote'])}\" → {escape(' / '.join(m['thoughts']))}"
            )
        if not moments:
            lines.append("  · (no moments)")
        self._print(Text.from_markup("\n".join(lines)))
