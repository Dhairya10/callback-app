from __future__ import annotations

import json
from typing import Any, Dict, Optional

from agent.config import PlayerProfile, load_character
from agent.session import CallSession, ReplySegment

SID = "sess_01ARZ3NDEKTSV4RRFFQ69G5FAV"


def make_call(character: str = "meera", gender: str = "woman") -> CallSession:
    return CallSession(session_id=SID, sheet=load_character(character), player=PlayerProfile("Priya", gender))


def exchange(call: CallSession, said: str, reply: str, quiet: float = 0.0):
    """One finished turn: the player spoke and heard a reply."""
    turn = call.add_player_text(said, silence_before_s=quiet)
    turn.segments.append(ReplySegment(generated=reply))
    call.add_heard_reply(reply)
    return turn


def says(result: Any, record: Optional[list] = None):
    """A fake LLM that always answers with `result`."""

    async def caller(instructions: str, user_input: str) -> Dict[str, Any]:
        if record is not None:
            record.append((instructions, user_input))
        if isinstance(result, Exception):
            raise result
        return result

    return caller


def writes(*answers: Any, record: Optional[list] = None, piece: int = 7):
    """A fake LLM that writes its answer a few letters at a time. One answer per try; the last one repeats."""
    left = list(answers)

    async def stream(_model: Any, instructions: str, user_input: str):
        if record is not None:
            record.append((instructions, user_input))
        answer = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        for i in range(0, len(text), piece):
            yield text[i : i + piece]

    return stream
