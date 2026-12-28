"""One small helper for every background LLM call that returns JSON."""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Awaitable, Callable, Dict, Optional

from .config import ModelSettings

# (instructions, input) -> parsed JSON. Tests pass their own.
JsonCaller = Callable[[str, str], Awaitable[Dict[str, Any]]]


def safe_parse_json(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    for candidate in (raw, (re.search(r"\{.*\}", raw, re.DOTALL) or [""])[0]):
        try:
            obj = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict):
            return obj
    return {}


async def ask_json(
    model: ModelSettings,
    instructions: str,
    user_input: str,
    *,
    client: Optional[Any] = None,
    caller: Optional[JsonCaller] = None,
    max_output_tokens: int = 4096,
) -> Dict[str, Any]:
    """Ask for JSON within the model's time limit. Raises on timeout or API errors."""
    if caller is not None:
        return await asyncio.wait_for(caller(instructions, user_input), timeout=model.timeout_seconds)

    own_client = client is None
    if own_client:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"), max_retries=1)
    try:
        resp = await asyncio.wait_for(
            client.responses.create(
                model=model.model,
                instructions=instructions,
                input=user_input,
                reasoning={"effort": model.effort},
                max_output_tokens=max_output_tokens,
                store=False,
            ),
            timeout=model.timeout_seconds,
        )
        return safe_parse_json(getattr(resp, "output_text", None) or "")
    finally:
        if own_client:
            await client.close()
