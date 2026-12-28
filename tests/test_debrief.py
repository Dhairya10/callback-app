from __future__ import annotations

import pytest

from agent.config import load_settings
from agent.debrief import filter_candidate_turns, finalize_debrief, select_moments
from agent.guard import has_devanagari

from .helpers import exchange, make_call, says


@pytest.fixture
def settings():
    return load_settings()


def papa_call():
    call = make_call("papa")
    exchange(call, "Hello Papa", "Haan bolo", impact="neutral")
    exchange(call, "Aapko meri chinta ho rahi hai na?", "Haan", impact="worked")
    exchange(call, "I have twelve months of savings", "Par agar nahi chala toh?", impact="missed")
    exchange(call, "Aap nahi samjhoge", "Theek hai", impact="hurt")
    return call


def test_neutral_turns_are_left_out():
    assert [t.turn_index for t in filter_candidate_turns(papa_call())] == [2, 3, 4]


@pytest.mark.asyncio
async def test_real_quotes_marks_and_one_good_moment(settings):
    call = papa_call()
    call.turns[3].user_roman = ""
    call.turns[3].user_raw = "आप नहीं समझोगे"
    llm = says({"moments": [{"turn_index": 4, "thoughts": ["सुनो", "He laughed.", "Done."], "quote": "made up"},
                            {"turn_index": 99, "thoughts": ["a", "b", "c"]}],
                "next_time_trick": "Label the feeling"})
    draft, fallback = await select_moments(call, settings, caller=llm)
    out = await finalize_debrief(call, draft, "no_deal")
    assert not fallback
    assert [(m["turn_index"], m["mark"]) for m in out["moments"]] == [(2, "green"), (4, "red")]
    assert out["next_time_trick"] == "label"
    assert "made up" not in str(out) and not has_devanagari(str(out))


@pytest.mark.asyncio
async def test_no_trick_on_green(settings):
    draft, _ = await select_moments(papa_call(), settings, caller=says({"next_time_trick": "label"}))
    assert (await finalize_debrief(papa_call(), draft, "strong"))["next_time_trick"] is None


@pytest.mark.asyncio
async def test_falls_back_to_saved_thoughts(settings):
    call = papa_call()
    draft, fallback = await select_moments(call, settings, caller=says(RuntimeError("down")))
    out = await finalize_debrief(call, draft, "partial")
    assert fallback and [m["mark"] for m in out["moments"]] == ["green", "amber", "red"]
    assert out["next_time_trick"] in ("label", "ask_how_what", "exact_numbers", "hold_silence")


@pytest.mark.asyncio
async def test_all_neutral_still_shows_something_and_no_thoughts_fails(settings):
    call = make_call()
    exchange(call, "I just wanted to say hello", "Hi!", impact="neutral")
    draft, _ = await select_moments(call, settings, caller=says({}))
    assert list(draft["selected"]) == [1]
    call = make_call()
    exchange(call, "I want a raise please", "Hmm", status="failed")
    assert await select_moments(call, settings, caller=says({})) == (None, True)
