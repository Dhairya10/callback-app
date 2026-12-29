"""Small helpers for the LLM calls that return JSON."""
from __future__ import annotations

import asyncio
import json
import os
import re
from contextlib import aclosing
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, Optional

from .config import ModelSettings

# (instructions, input) -> parsed JSON. Tests pass their own.
JsonCaller = Callable[[str, str], Awaitable[Dict[str, Any]]]
# (model, instructions, input) -> the answer, piece by piece. Tests pass their own.
TextStreamer = Callable[[ModelSettings, str, str], AsyncIterator[str]]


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


SARVAM_URL = "https://api.sarvam.ai/v2"  # works with OpenAI's library
SARVAM_MAX_TOKENS = 4096  # the most every Sarvam plan allows. The model's thinking counts towards it


async def _stream_sarvam(
    model: ModelSettings, instructions: str, user_input: str, client: Optional[Any]
) -> AsyncIterator[str]:
    from openai import AsyncOpenAI

    key = os.environ.get("SARVAM_API_KEY")
    async with client or AsyncOpenAI(api_key=key, base_url=SARVAM_URL, max_retries=0) as api:
        events = await api.chat.completions.create(
            model=model.model,
            messages=[{"role": "system", "content": instructions}, {"role": "user", "content": user_input}],
            reasoning_effort=model.effort,
            max_tokens=SARVAM_MAX_TOKENS,
            stream=True,
        )
        async for event in events:
            for choice in event.choices or []:
                if choice.delta and choice.delta.content:
                    yield choice.delta.content
                if choice.finish_reason not in (None, "stop"):
                    raise RuntimeError(f"the answer stopped early ({choice.finish_reason})")


async def stream_text(
    model: ModelSettings, instructions: str, user_input: str, *, client: Optional[Any] = None
) -> AsyncIterator[str]:
    """The answer as it is being written. The caller sets the time limit and decides about trying again."""
    if model.provider == "sarvam":
        async with aclosing(_stream_sarvam(model, instructions, user_input, client)) as pieces:
            async for piece in pieces:
                yield piece
        return

    from openai import AsyncOpenAI

    async with client or AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"), max_retries=0) as api:
        events = await api.responses.create(
            model=model.model,
            instructions=instructions,
            input=user_input,
            reasoning={"effort": model.effort},
            max_output_tokens=6000,
            store=False,
            stream=True,
        )
        async for event in events:
            if event.type == "response.output_text.delta":
                yield event.delta
            elif event.type in ("response.failed", "response.incomplete", "error"):
                raise RuntimeError(f"the answer stopped early ({event.type})")
