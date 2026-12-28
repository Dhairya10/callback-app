"""Seals a created character's hidden sheet, so the browser can store it but never read it."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("callback.sealing")

_PREFIX = "v1."
_KEY_FILE = ".sheet_secret"


def _log_dir() -> Path:
    return Path(os.environ.get("SESSION_LOG_DIR", "./agent/logs/sessions"))


def _secret() -> str:
    """
    `SHEET_SECRET` if it is set. Otherwise a random one, made once and kept next to the session logs,
    so local runs work without any setup.
    """
    env = os.environ.get("SHEET_SECRET", "").strip()
    if env:
        return env
    path = _log_dir() / _KEY_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(secrets.token_urlsafe(32))
        logger.info("SHEET_SECRET is not set. Made one at %s", path)
    except FileExistsError:
        pass
    return path.read_text(encoding="utf-8").strip()


def _cipher() -> Any:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(hashlib.sha256(_secret().encode("utf-8")).digest())


def seal_sheet(hidden: Dict[str, Any]) -> str:
    nonce = os.urandom(12)
    data = json.dumps(hidden, ensure_ascii=False).encode("utf-8")
    return _PREFIX + base64.urlsafe_b64encode(nonce + _cipher().encrypt(nonce, data, None)).decode("ascii")


def open_sheet(sealed: Any) -> Optional[Dict[str, Any]]:
    """None if it is missing, damaged, or sealed with another key."""
    if not isinstance(sealed, str) or not sealed.startswith(_PREFIX):
        return None
    try:
        raw = base64.urlsafe_b64decode(sealed[len(_PREFIX) :].encode("ascii"))
        obj = json.loads(_cipher().decrypt(raw[:12], raw[12:], None).decode("utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception as exc:
        logger.warning("Could not open a sealed sheet: %s", type(exc).__name__)
        return None
