from __future__ import annotations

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

from .config import Settings
from .session import CallSession

logger = logging.getLogger("callback.store")

SESSION_ID_RE = re.compile(r"^sess_[0-9A-Z]{26}$")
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
        public_slice: Dict[str, Any] = {
            "status": session.status,
            "scenario_id": session.scenario_id,
            "character": session.character,
            "duration_seconds": session.duration_seconds,
            "min_debrief_seconds": settings.call.min_debrief_seconds,
            "result": session.result_payload,
            "debrief": session.debrief,
        }
        internal_slice: Dict[str, Any] = {
            "distinct_id": session.distinct_id,
            "started_at": session.started_at,
            "ended_at": session.ended_at,
            "end_reason": session.end_reason,
            "debrief_fallback_used": session.debrief_fallback_used,
            "models": {
                "judge": settings.judge.model,
                "character": f"{settings.character.provider}/{settings.character.model}",
                "debrief": f"{settings.debrief.provider}/{settings.debrief.model}",
            },
            "final_state": {
                "trust": session.trust,
                "patience": session.patience,
                "secret_state": session.secret_state,
                "limit": session.limit,
                "agreed_deal": session.agreed_deal,
                "outcome": session.outcome,
            },
            "turns": [t.to_internal_dict() for t in session.turns],
        }
        return {
            "session_id": session.session_id,
            "public": public_slice,
            "internal": internal_slice,
        }

    def save(self, session: CallSession, settings: Settings) -> Path:
        """Atomically write `<session_id>.json` using temp file + os.replace()."""
        target = self._path_for(session.session_id)
        payload = self.build_record(session, settings)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(self.log_dir), prefix=f".{session.session_id}.", suffix=".tmp")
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

    def read_public(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Read ONLY `record['public']` for browser/Next.js debrief fallback."""
        if not is_valid_session_id(session_id):
            return None
        path = self.log_dir / f"{session_id}.json"
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            pub = raw.get("public")
            return pub if isinstance(pub, dict) else None
        except Exception as exc:
            logger.warning("Failed reading session %s: %s", session_id, exc)
            return None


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
    """Pure HTTP route handler for GET /health and GET /sessions/<session_id>."""
    path = (raw_path or "").split("?", 1)[0].rstrip("/")
    if path == "/health":
        return 200, {"ok": True}
    if path.startswith("/sessions/"):
        session_id = path[len("/sessions/") :]
        if not is_valid_session_id(session_id):
            return 400, {"error": "invalid_session_id"}
        pub = store.read_public(session_id)
        if pub is None:
            return 404, {"error": "not_found"}
        return 200, pub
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

    return PublicSessionHandler


def start_internal_server(
    port: Optional[int] = None,
    log_dir: Optional[Path] = None,
) -> ThreadingHTTPServer:
    """
    Start the private `:8082` debrief reader ONCE in the main supervisor process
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
