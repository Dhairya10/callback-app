"""Only words reach the voice, however the AI's text is split up."""
from __future__ import annotations

import pytest
from livekit.agents import Agent, AgentSession, llm
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

from agent.config import custom_character_sheet, pick_greeting
from agent.main import CallbackVoiceAgent
from agent.speech import SpeechCleaner, speakable

LINES = [
    # what characters really wrote on 29 Dec
    ("हूँ... बोलो बेटा।", "हूँ, बोलो बेटा।"),
    ("अच्छा, brand side... अब समझी।", "अच्छा, brand side, अब समझी।"),
    ("शादी… अच्छा। ज़रा सोचने दो, बेटा।", "शादी, अच्छा। ज़रा सोचने दो, बेटा।"),
    ("मन वहीं अटका है, बेटा—अगर वक्त लगा तो?", "मन वहीं अटका है, बेटा, अगर वक्त लगा तो?"),
    ("अच्छा, ‘कभी-कभी’ बोलकर भी", "अच्छा, कभी-कभी बोलकर भी"),
    # the rest
    ("I don't know...", "I don't know."),
    ("अच्छा...", "अच्छा।"),
    ("Wait... What?", "Wait. What?"),
    ("Really...?", "Really?"),
    ("... So?", "So?"),
    ("ठीक है . . . चलो", "ठीक है, चलो"),
    ("But—", "But."),
    ("No - not that.", "No, not that."),
    ("(sighs) Okay.", "Okay."),
    ("*sighs* Okay [laughs] fine.", "Okay fine."),
    ("I *really* said “no”.", "I really said no."),
    # nothing to change
    ("₹47,000 is 3.5% more. I don’t mind the चिक-चिक!", "₹47,000 is 3.5% more. I don’t mind the चिक-चिक!"),
]


@pytest.mark.parametrize("written,spoken", LINES)
def test_only_words_are_spoken(written, spoken):
    assert speakable(written) == spoken
    for size in range(1, 9):
        cleaner = SpeechCleaner()
        pieces = [cleaner.add(written[i : i + size]) for i in range(0, len(written), size)]
        assert "".join([*pieces, cleaner.finish()]).strip() == spoken, size


def test_greetings_and_sample_lines_are_cleaned():
    assert pick_greeting('"Hello...?"') == "Hello?"
    assert pick_greeting("...") == "Hello?"
    sheet = custom_character_sheet({"faceId": "woman_older"}, {"sample_lines": ["हूँ... बोलो", "…"]})
    assert sheet.sample_lines == ["हूँ, बोलो"]


class FakeStream(llm.LLMStream):
    async def _run(self):
        for piece in ("हूँ", "..", ". बोलो", " (sighs", ") बेटा—", "अब", "?"):
            self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content=piece)))


class FakeLLM(llm.LLM):
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **_kw):
        return FakeStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


@pytest.mark.asyncio
async def test_the_character_remembers_the_clean_line():
    """Through LiveKit's own pipeline, so its memory can't teach it to write dots again."""

    class Someone(Agent):
        llm_node = CallbackVoiceAgent.llm_node

    async with AgentSession(llm=FakeLLM()) as session:
        await session.start(Someone(instructions="x"))
        await session.run(user_input="Hi")
        said = [i.text_content for i in session.history.items if getattr(i, "role", "") == "assistant"]
    assert said == ["हूँ, बोलो बेटा, अब?"]
