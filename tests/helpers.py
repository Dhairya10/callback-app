from __future__ import annotations

from typing import Any, Dict, Optional

from agent.config import PlayerProfile, load_character
from agent.session import CallSession, ReplySegment, TurnEval

SID = "sess_01ARZ3NDEKTSV4RRFFQ69G5FAV"


def make_call(character: str = "meera", gender: str = "woman") -> CallSession:
    return CallSession(session_id=SID, sheet=load_character(character), player=PlayerProfile("Priya", gender))


def exchange(call: CallSession, said: str, reply: str, status: str = "done", **ev: Any):
    """One finished turn: the player spoke, heard a reply, and Layer 1 came back."""
    turn = call.add_player_text(said)
    turn.segments.append(ReplySegment(generated=reply))
    call.add_heard_reply(reply)
    turn.user_roman = said
    turn.eval_status = status
    if status == "done":
        base: Dict[str, Any] = {"heard": f"Heard {turn.turn_index}.", "means": "It means this.", "decided": "I decide this."}
        turn.eval = TurnEval(**{**base, **ev})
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
