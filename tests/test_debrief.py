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
async def test_a_failure_before_the_headline_is_tried_once_more(settings, bad):
    shown, got, trace = await read(papa_call(), settings, writes(bad, answer()))
    assert shown == [("partial", "Papa will think about it.")] and got == answer() and trace["tries"] == 2
    seen = []
    shown, got, _ = await read(papa_call(), settings, writes(bad, record=seen))
    assert (shown, got, len(seen)) == ([], {}, 2)


@pytest.mark.asyncio
async def test_a_failure_after_the_headline_is_not_tried_again(settings):
    tries = []

    async def stream(*_a):
        tries.append(1)
        yield '{"outcome": "no_deal", "headline": "Papa said no.", "moments": ['
        raise RuntimeError("down")

    shown, got, _ = await read(papa_call(), settings, stream)
    assert (shown, got, len(tries)) == ([("no_deal", "Papa said no.")], {}, 1)


@pytest.mark.asyncio
async def test_a_slow_answer_is_given_up_and_the_headline_buys_more_time(settings):
    settings.debrief.timeout_seconds = 0.15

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
