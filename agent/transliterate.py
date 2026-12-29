"""Hindi script to English letters, for everything the player reads."""
from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any, Dict, Optional

import httpx

from .guard import clean_roman_text, fallback_romanize, has_devanagari

logger = logging.getLogger("callback.transliterate")


class Transliterator:
    def __init__(self, name_fixes: Optional[Dict[str, str]] = None) -> None:
        self.sarvam_api_key = os.environ.get("SARVAM_API_KEY", "")
        self.name_fixes = name_fixes or {}
        self._sarvam_client: Any = None
        if self.sarvam_api_key:
            try:
                from sarvamai import SarvamAI

                self._sarvam_client = SarvamAI(api_subscription_key=self.sarvam_api_key)
            except ImportError:
                pass

    def _sarvam_translit_sync(self, text: str) -> str:
        if self._sarvam_client is not None:
            try:
                resp = self._sarvam_client.text.transliterate(
                    input=text,
                    source_language_code="hi-IN",
                    target_language_code="en-IN",
                    spoken_form=False,
                )
                out = getattr(resp, "transliterated_text", None) or getattr(resp, "target_text", None)
                if isinstance(out, str) and out.strip():
                    return out
            except Exception as exc:
                logger.debug("Sarvam SDK transliterate failed, falling back to REST: %s", exc)

        r = httpx.post(
            "https://api.sarvam.ai/transliterate",
            headers={"api-subscription-key": self.sarvam_api_key, "Content-Type": "application/json"},
            json={
                "input": text,
                "source_language_code": "hi-IN",
                "target_language_code": "en-IN",
                "spoken_form": False,
            },
            timeout=6.0,
        )
        r.raise_for_status()
        body = r.json()
        return str(body.get("transliterated_text") or body.get("target_text") or "")

    def _fix_names(self, text: str) -> str:
        for wrong, right in self.name_fixes.items():
            text = re.sub(rf"\b{re.escape(wrong)}\b", right, text)
        return text

    async def to_roman(self, text: str) -> str:
        """Hindi script to English letters: Sarvam first, then our own table if that fails."""
        if not text:
            return ""
        if not has_devanagari(text):
            return clean_roman_text(text)
        if self.sarvam_api_key:
            try:
                out = await asyncio.wait_for(asyncio.to_thread(self._sarvam_translit_sync, text), timeout=5.0)
                if out:
                    text = out
            except Exception as exc:
                logger.warning("Sarvam transliterate failed (%s); using our own table", exc)
        return self._fix_names(fallback_romanize(text))
