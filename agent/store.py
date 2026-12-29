from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import socket
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from .config import Settings, load_settings
from .session import CallSession

logger = logging.getLogger("callback.store")

SESSION_ID_RE = re.compile(r"^sess_[0-9A-Z]{26}$")
MAX_POST_BYTES = 128 * 1024
DEFAULT_LOG_DIR = Path(os.environ.get("SESSION_LOG_DIR", "./agent/logs/sessions"))


def is_valid_session_id(session_id: str) -> bool:
    return bool(SESSION_ID_RE.match(session_id or ""))


class SessionStore:
    """Plain atomic JSON session persistence on Fly Volume or local disk (Spec §3.2)."""

    def __init__(self, log_dir: Optional[Path] = None) -> None:
        self.log_dir = Path(log_dir or os.environ.get("SESSION_LOG_DIR", str(DEFAULT_LOG_DIR)))
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, session_id: str) -> Path:
        if not is_valid_session_id(session_id):
            raise ValueError(f"Invalid session_id format: {session_id!r}")
        return self.log_dir / f"{session_id}.json"

    def build_record(self, session: CallSession, settings: Settings) -> Dict[str, Any]:
        return {
            "session_id": session.session_id,
            "public": {
                "mode": "call",
                "status": session.status,
                "character_id": session.character_id,
                "duration_seconds": session.duration_seconds,
                "result": session.result_payload,
                "debrief": session.debrief,
            },
            "internal": {
                "distinct_id": session.distinct_id,
                "livekit_session_id": session.livekit_session_id,
                "character_name": session.sheet.name,
                "voice": session.voice,
                "face_id": session.sheet.face_id or session.sheet.id,
                "player": {"name": session.player.name, "gender": session.player.gender},
                "started_at": session.started_at,
                "ended_at": session.ended_at,
                "end_reason": session.end_reason,
                "debrief_tries": session.debrief_tries,
                "models": {
                    "character": settings.character.model,
                    "debrief": settings.debrief.model,
                    "debrief_secondary": settings.debrief_secondary.model,
                },
                "debrief_written_by": {"result": session.result_by, "moments": session.moments_by},
                "debrief_problems": session.debrief_problems,
                "transcript": session.transcript,
                "turns": [t.to_internal_dict() for t in session.turns],
                "log": session.log,
            },
        }

    def save(self, session: CallSession, settings: Settings) -> Path:
        return self.write_record(session.session_id, self.build_record(session, settings))

    def write_record(self, session_id: str, payload: Dict[str, Any]) -> Path:
        """Write `<session_id>.json` in one step, so a reader never sees half a file."""
        target = self._path_for(session_id)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(self.log_dir), prefix=f".{session_id}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, target)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return target

    def read_record(self, session_id: str) -> Optional[Dict[str, Any]]:
        if not is_valid_session_id(session_id):
            return None
        path = self.log_dir / f"{session_id}.json"
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else None
        except Exception as exc:
            logger.warning("Failed reading session %s: %s", session_id, exc)
            return None

    def read_public(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Only `record["public"]` ever reaches the browser."""
        pub = (self.read_record(session_id) or {}).get("public")
        return pub if isinstance(pub, dict) else None


class _DualStackHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6
    allow_reuse_address = True

    def server_bind(self) -> None:
        # Allow both IPv6 (Fly .internal) and IPv4 (127.0.0.1 local dev) on one socket
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except OSError:
            pass
        super().server_bind()


class _IPv4HTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def route_public_get(store: SessionStore, raw_path: str) -> tuple[int, Dict[str, Any]]:
    """Pure HTTP route handler for GET /health, /app-settings and /sessions/<session_id>."""
    path = (raw_path or "").split("?", 1)[0].rstrip("/")
    if path == "/health":
        return 200, {"ok": True}
    if path == "/app-settings":
        # The only settings the browser needs. Prompts and hidden sheets must never be served.
        return 200, {"trickReplayDelaySeconds": load_settings().tricks.replay_delay_seconds}
    if path.startswith("/sessions/"):
        session_id = path[len("/sessions/") :]
        if not is_valid_session_id(session_id):
            return 400, {"error": "invalid_session_id"}
        pub = store.read_public(session_id)
        if pub is None:
            return 404, {"error": "not_found"}
        return 200, pub
    return 404, {"error": "not_found"}


def route_private_post(store: SessionStore, raw_path: str, body: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
    """
    POST /characters/resynthesize and POST /characters/retry. Only `web` can reach these, over the
    private network. Each request runs on its own thread, so it has its own event loop.
    """
    from . import creator  # here, because creator imports this module

    path = (raw_path or "").split("?", 1)[0].rstrip("/")
    settings = load_settings()
    if path == "/characters/resynthesize":
        updated = asyncio.run(creator.resynthesize_character(settings, body))
        return (200, updated) if updated else (502, {"error": "update_failed"})
    if path == "/characters/retry":
        session_id = str(body.get("sessionId") or "")
        if not is_valid_session_id(session_id):
            return 400, {"error": "invalid_session_id"}
        result = asyncio.run(creator.retry_creation(store, settings, session_id))
        if result is None:
            return 404, {"error": "not_found"}
        return (502, {"error": "creation_failed"}) if result.get("failed") else (200, result)
    return 404, {"error": "not_found"}


def _make_handler(store: SessionStore):
    class PublicSessionHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            logger.debug("debrief-http: " + format, *args)

        def _send_json(self, status: int, body: Dict[str, Any]) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            status, body = route_public_get(store, self.path)
            self._send_json(status, body)

        def do_POST(self) -> None:  # noqa: N802
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= MAX_POST_BYTES:
                    self._send_json(413 if length else 400, {"error": "bad_body"})
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("body is not an object")
            except (ValueError, UnicodeDecodeError):
                self._send_json(400, {"error": "bad_body"})
                return
            try:
                status, out = route_private_post(store, self.path, body)
            except Exception:
                logger.exception("POST %s failed", self.path)
                status, out = 500, {"error": "internal"}
            self._send_json(status, out)

    return PublicSessionHandler


def start_internal_server(
    port: Optional[int] = None,
    log_dir: Optional[Path] = None,
) -> ThreadingHTTPServer:
    """
    Start the private `:8082` server (saved results, character edits) ONCE in the main supervisor process
    (before `cli.run_app(...)`, never inside `entrypoint()`), leaving `:8081` free
    for LiveKit's built-in production health server.
    """
    bind_port = int(port if port is not None else os.environ.get("DEBRIEF_HTTP_PORT", "8082"))
    store = SessionStore(log_dir=log_dir)
    handler = _make_handler(store)

    server: ThreadingHTTPServer
    try:
        server = _DualStackHTTPServer(("::", bind_port), handler)
        bind_desc = f"[::]:{bind_port}"
    except OSError:
        server = _IPv4HTTPServer(("0.0.0.0", bind_port), handler)
        bind_desc = f"0.0.0.0:{bind_port}"

    thread = threading.Thread(target=server.serve_forever, name="debrief-http-reader", daemon=True)
    thread.start()
    logger.info("Private debrief reader listening on %s (dir=%s)", bind_desc, store.log_dir)
    return server
