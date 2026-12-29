"""The one request after a call: the result, the moments, and what happens when it fails."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from openai import AsyncOpenAI

from agent.config import load_settings
from agent.debrief import build_debrief, build_result, read_call
from agent.guard import has_devanagari
from agent.llm_json import stream_text

from .helpers import exchange, make_call, writes

THOUGHTS = ["He laughed.", "So he isn't sure.", "I'll wait."]


@pytest.fixture
def settings():
    return load_settings()


def papa_call():
    """Lines 1, 3, 5 and 7 are the caller's."""
    call = make_call("papa")
    exchange(call, "Hello Papa", "Haan bolo")
    exchange(call, "Aapko meri chinta ho rahi hai na?", "Haan")
    exchange(call, "I have twelve months of savings", "Par agar nahi chala toh?", quiet=6.4)
    exchange(call, "आप नहीं समझोगे", "Theek hai")
    return call


def answer(**kw):
    base = {
        "outcome": "partial",
        "headline": "Papa will think about it.",
        "moments": [{"line": 3, "mark": "worked", "thoughts": THOUGHTS}],
        "next_time_trick": "label",
    }
    return {**base, **kw}


async def read(call, settings, stream):
    shown = []
    trace = {}
    got = await read_call(call, settings, on_result=lambda *r: shown.append(r), stream=stream, trace_out=trace)
    return shown, got, trace


# -- the request -------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_whole_call_goes_in_numbered(settings):
    seen = []
    await read(papa_call(), settings, writes(answer(), record=seen))
    assert len(seen) == 1
    instructions, payload = seen[0]
    assert "It can be less than the caller first asked for" in instructions
    data = json.loads(payload)
    assert [(x["line"], x["who"]) for x in data["transcript"]] == [
        (n, "caller" if n % 2 else "Papa") for n in range(1, 9)
    ]
    assert [x.get("quiet_seconds_before") for x in data["transcript"]] == [None] * 4 + [6] + [None] * 3
    assert all(data["other_person"].values())


@pytest.mark.asyncio
async def test_a_silence_they_broke_themselves_still_counts(settings):
    call, seen = papa_call(), []
    call.add_heard_reply("So when did this start?", silence_before_s=7.2)
    await read(call, settings, writes(answer(), record=seen))
    last = json.loads(seen[0][1])["transcript"][-1]
    assert (last["who"], last["quiet_seconds_before"]) == ("Papa", 7)


@pytest.mark.asyncio
async def test_the_result_is_shown_before_the_rest_is_written(settings):
    order = []

    async def stream(*_a):
        yield '{"outcome": "strong", "headline": "Papa will \\"visit\\" on Sun'
        order.append("half a headline")
        yield 'day.", "moments": ['
        order.append("still writing")
        yield json.dumps({"line": 3, "mark": "worked", "thoughts": THOUGHTS}) + '], "next_time_trick": "label"}'

    got = await read_call(papa_call(), settings, on_result=lambda *r: order.append(r), stream=stream)
    assert order == ["half a headline", ("strong", 'Papa will "visit" on Sunday.'), "still writing"]
    assert got["moments"][0]["line"] == 3


@pytest.mark.asyncio
async def test_real_library_streams_without_a_network(settings):
    asked = []

    def server(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content))
        text = json.dumps(answer())
        events = [
            {"type": "response.output_text.delta", "delta": text[i : i + 9], "item_id": "m", "output_index": 0,
             "content_index": 0, "sequence_number": i, "logprobs": []}
            for i in range(0, len(text), 9)
        ]
        body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body)

    def stream(model, instructions, user_input):
        http = httpx.AsyncClient(transport=httpx.MockTransport(server))
        return stream_text(model, instructions, user_input, client=AsyncOpenAI(api_key="test", http_client=http))

    shown, got, _ = await read(papa_call(), settings, stream)
    assert shown == [("partial", "Papa will think about it.")] and got == answer()
    assert (asked[0]["model"], asked[0]["reasoning"], asked[0]["stream"]) == ("gpt-6.3-astra", {"effort": "medium"}, True)


# -- when it goes wrong ------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [RuntimeError("down"), "sorry, I can't", {"outcome": "great", "headline": "x"}, answer(headline="")])
async def test_a_failure_before_the_headline_gets_a_second_model(settings, bad):
    shown, got, trace = await read(papa_call(), settings, writes(bad, answer()))
    assert shown == [("partial", "Papa will think about it.")] and got == answer() and trace["tries"] == 2
    seen = []
    shown, got, _ = await read(papa_call(), settings, writes(bad, record=seen))
    assert (shown, got, len(seen)) == ([], {}, 2)


def by_model(answers, record):
    """A different answer from each model. One that is cut off ends with an error."""

    async def stream(model, instructions, user_input):
        record.append((model.model, instructions, json.loads(user_input)))
        text = answers[model.model]
        yield text if isinstance(text, str) else json.dumps(text)
        if isinstance(text, str):
            raise RuntimeError("down")

    return stream


CUT_OFF = '{"outcome": "no_deal", "headline": "Papa said no.", "moments": ['
NEXT = "already_shown"


@pytest.mark.asyncio
@pytest.mark.parametrize("first", [CUT_OFF, answer(outcome="no_deal", headline="Papa said no.", moments=[])])
async def test_the_secondary_adds_only_the_moments_to_a_result_on_screen(settings, first):
    asked = []
    second = answer(outcome="strong", headline="Papa said yes!")  # it must never change what was shown
    shown, got, trace = await read(papa_call(), settings, by_model({"gpt-6.3-astra": first, "sarvam-105b": second}, asked))
    assert shown == [("no_deal", "Papa said no.")] and got["moments"]
    assert [m for m, _, _ in asked] == ["gpt-6.3-astra", "sarvam-105b"]
    assert NEXT not in asked[0][2] and "already seen" not in asked[0][1]
    assert asked[1][2][NEXT] == {"outcome": "no_deal", "headline": "Papa said no."} and "already seen" in asked[1][1]
    assert (trace["result_by"], trace["moments_by"]) == ("gpt-6.3-astra", "sarvam-105b")
    assert len(trace["problems"]) == 1 and trace["problems"][0].startswith("gpt-6.3-astra: ")


@pytest.mark.asyncio
async def test_the_secondary_reads_the_whole_call_when_there_is_no_result(settings):
    asked = []
    shown, got, trace = await read(papa_call(), settings, by_model({"gpt-6.3-astra": "Sorry", "sarvam-105b": answer()}, asked))
    assert shown == [("partial", "Papa will think about it.")] and got == answer() and NEXT not in asked[1][2]
    assert trace["result_by"] == trace["moments_by"] == "sarvam-105b"


@pytest.mark.asyncio
async def test_a_complete_answer_needs_no_second_model(settings):
    asked = []
    _, _, trace = await read(papa_call(), settings, by_model({"gpt-6.3-astra": answer()}, asked))
    assert len(asked) == 1 and trace["moments_by"] == "gpt-6.3-astra" and trace["problems"] == []


@pytest.mark.asyncio
async def test_sarvam_is_asked_through_the_real_library(settings, monkeypatch):
    asked = []

    def server(finish):
        def handle(request: httpx.Request) -> httpx.Response:
            asked.append((str(request.url), request.headers["authorization"], json.loads(request.content)))
            text = json.dumps(answer())
            deltas = [{"role": "assistant", "content": None, "reasoning_content": "Hmm"}]
            deltas += [{"content": text[i : i + 9]} for i in range(0, len(text), 9)]
            chunks = [{"index": 0, "delta": d, "finish_reason": None} for d in deltas]
            chunks.append({"index": 0, "delta": {}, "finish_reason": finish})
            events = [{"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "sarvam-105b", "choices": [c]} for c in chunks]
            events.append({**events[0], "choices": [], "usage": None})
            body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body)

        return httpx.MockTransport(handle)

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    real = AsyncOpenAI
    finish = ["stop"]
    monkeypatch.setattr(
        "openai.AsyncOpenAI", lambda **kw: real(**kw, http_client=httpx.AsyncClient(transport=server(finish[0])))
    )
    text = "".join([piece async for piece in stream_text(settings.debrief_secondary, "Read it", "The call")])
    assert json.loads(text) == answer()
    url, key, body = asked[0]
    assert url == "https://api.sarvam.ai/v2/chat/completions" and key == "Bearer test-key"
    assert (body["model"], body["reasoning_effort"], body["max_tokens"], body["stream"]) == ("sarvam-105b", "low", 4096, True)
    assert [m["content"] for m in body["messages"]] == ["Read it", "The call"]

    finish[0] = "length"
    with pytest.raises(RuntimeError, match="stopped early"):
        [piece async for piece in stream_text(settings.debrief_secondary, "Read it", "The call")]


@pytest.mark.asyncio
async def test_a_slow_answer_is_given_up_and_the_headline_buys_more_time(settings):
    settings.debrief.timeout_seconds = settings.debrief_secondary.timeout_seconds = 0.15

    async def stuck(*_a):
        await asyncio.sleep(5)
        yield ""

    shown, _, trace = await read(papa_call(), settings, stuck)
    assert shown == [] and trace["tries"] == 2

    async def steady(*_a):
        text = json.dumps(answer())
        cut = text.index('"moments"')
        await asyncio.sleep(0.1)
        yield text[:cut]
        await asyncio.sleep(0.1)
        yield text[cut:]

    shown, got, _ = await read(papa_call(), settings, steady)
    assert shown and got == answer()


# -- the result --------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome,color", [("strong", "green"), ("partial", "amber"), ("no_ask", "amber"), ("no_deal", "red")]
)
async def test_color_only_comes_from_the_outcome(outcome, color):
    result = await build_result(make_call(), outcome, "Meera said 15%.")
    assert result == {"outcome": outcome, "color": color, "headline": "Meera said 15%.", "debrief_eligible": True}


@pytest.mark.asyncio
async def test_the_headline_is_shown_as_written_in_english_letters():
    long = "Meera will ask her boss about the desk by the window on Monday morning"
    assert (await build_result(make_call(), "strong", long))["headline"] == long + "."
    result = await build_result(make_call(), "strong", " \"पापा won't come\" ")
    assert result["headline"].endswith("won’t come.") and not has_devanagari(result["headline"])


@pytest.mark.asyncio
async def test_too_little_said(settings):
    call = make_call()
    shown, got, _ = await read(call, settings, writes(AssertionError("no request when nobody spoke")))
    assert (shown, got) == ([("too_little", "")], {})
    result = await build_result(call, *shown[0])
    assert result["headline"] == "Meera was just getting started." and result["debrief_eligible"] is False
    exchange(call, "Hi", "Hello!")
    shown, got, _ = await read(call, settings, writes(answer(outcome="too_little", headline="", moments=[])))
    assert (shown, got) == ([("too_little", "")], {})
    call.sheet.name = "W" * 20
    assert (await build_result(call, "too_little", ""))["headline"] == "They were just getting started."


# -- the moments -------------------------------------------------------------


@pytest.mark.asyncio
async def test_real_quotes_and_nothing_made_up():
    moments = [
        {"line": 7, "mark": "hurt", "thoughts": ["सुनो", "He laughed.", "Done."], "quote": "made up"},
        {"line": 3, "mark": "worked", "thoughts": THOUGHTS},
        {"line": 3, "mark": "hurt", "thoughts": THOUGHTS},  # the same line again
        {"line": 4, "mark": "worked", "thoughts": THOUGHTS},  # Papa's line
        {"line": 99, "mark": "worked", "thoughts": THOUGHTS},
        {"line": True, "mark": "worked", "thoughts": THOUGHTS},
        {"line": 1, "mark": "great", "thoughts": THOUGHTS},
        {"line": 1, "mark": "missed", "thoughts": ["only one"]},
        "nonsense",
    ]
    out = await build_debrief(papa_call(), answer(moments=moments, next_time_trick="Label the feeling"), "no_deal")
    assert [(m["turn_index"], m["mark"]) for m in out["moments"]] == [(2, "green"), (4, "red")]
    assert out["moments"][0]["player_quote"] == "Aapko meri chinta ho rahi hai na?"
    assert out["next_time_trick"] == "label"
    assert "made up" not in str(out) and not has_devanagari(str(out))


@pytest.mark.asyncio
async def test_no_trick_on_green_or_when_it_is_unknown():
    assert (await build_debrief(papa_call(), answer(), "strong"))["next_time_trick"] is None
    assert (await build_debrief(papa_call(), answer(next_time_trick="shout"), "partial"))["next_time_trick"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("moments", [[], None, "x", [{"line": 2, "mark": "worked", "thoughts": THOUGHTS}]])
async def test_without_a_usable_moment_there_is_no_debrief(moments):
    assert await build_debrief(papa_call(), answer(moments=moments), "partial") is None
