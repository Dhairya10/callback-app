from __future__ import annotations

import asyncio
import json

import pytest

from agent.config import (
    BUILT_IN_IDS,
    build_character_system_prompt,
    greeting_instructions,
    load_character,
    load_settings,
    pick_greeting,
)
from agent.evaluation import build_wait_faces, judge_outcome
from agent.session import ReplySegment, compute_call_state, is_bare_apology
from agent.thought import ThoughtAndTranslitService, parse_turn_eval

from .helpers import exchange, make_call, says


@pytest.fixture
def settings():
    return load_settings()


# -- turns -------------------------------------------------------------------


def test_split_sentence_is_one_turn():
    call = make_call()
    first = call.add_player_text("I want to talk")
    second = call.add_player_text("about my raise")
    assert first is second and len(call.turns) == 1
    assert first.user_raw == "I want to talk about my raise"
    assert [i["text"] for i in call.transcript] == ["I want to talk about my raise"]


def test_reply_nobody_heard_does_not_split_a_turn():
    call = make_call()
    turn = call.add_player_text("I want")
    turn.segments.append(ReplySegment(generated="Sure, tell me more."))
    assert call.add_player_text("a raise") is turn
    assert turn.npc_raw == ""


# -- going cold, and the way back -------------------------------------------


def test_cold_then_repaired_then_cold_again():
    call = make_call()
    exchange(call, "But others here earn more", "Okay. No exceptions.", hurt=True)
    assert call.state.temperature == "cold"
    exchange(call, "What would your boss need to hear?", "Numbers.", moved_by="asked what my boss needs")
    assert call.state.temperature == "warm"
    exchange(call, "Fine, I will quit", "No.", hurt=True)
    assert (call.state.temperature, call.state.hurt_count) == ("cold", 2)


def test_sorry_repairs_but_never_moves():
    for text in ("Sorry, I didn't mean that.", "I'm so sorry Papa", "माफ़ करना, मेरी गलती थी", "maaf karo yaar"):
        assert is_bare_apology(text), text
    assert not is_bare_apology("Sorry, I should have asked what your boss needs to see")
    ev = parse_turn_eval(
        {"heard": "a", "means": "b", "decided": "c", "moved_by": "they said sorry", "impact": "worked"}, "I'm so sorry"
    )
    assert ev.moved_by is None and ev.repaired


def test_state_does_not_depend_on_which_check_finishes_first():
    call = make_call()
    a = exchange(call, "one two", "r1", hurt=True)
    exchange(call, "three four", "r2", repaired=True)
    late, a.eval_status = a.eval, "pending"
    assert call.state.hurt_count == 0
    a.eval, a.eval_status = late, "done"
    assert call.state.hurt_count == 1 and call.state.temperature == "warm"


def test_face_mark_and_state_agree():
    ev = parse_turn_eval(
        {"heard": "a", "means": "b", "decided": "c", "mood": "pleased", "impact": "worked", "hurt": True,
         "moved_by": "x"}, "You people are useless"
    )
    assert (ev.mood, ev.impact, ev.moved_by) == ("hurt", "hurt", None)
    ev = parse_turn_eval({"heard": "a", "means": "b", "decided": "c", "mood": "won_over"}, "please")
    assert ev.mood == "pleased"
    assert parse_turn_eval({"heard": "a"}, "x") is None


# -- what was heard ---------------------------------------------------------


def test_interrupted_reply_is_saved_as_heard():
    call = make_call()
    turn = call.add_player_text("Will you do it?")
    turn.segments.append(ReplySegment(generated="Yes, I will pitch 20% on Monday. But first I need the numbers."))
    assert call.add_heard_reply("Yes, I will pitch 20% on") is turn
    assert turn.npc_raw == "Yes, I will pitch 20% on"
    assert call.transcript[-1]["text"] == "Yes, I will pitch 20% on"


def test_check_ins_never_overwrite_a_reply():
    call = make_call()
    turn = exchange(call, "Hello there", "Tell me more.")
    assert call.add_heard_reply("Are you still there?") is None
    assert turn.npc_raw == "Tell me more."


@pytest.mark.asyncio
async def test_newer_check_wins(settings):
    call = make_call()
    turn = call.add_player_text("hello you")
    turn.segments.append(ReplySegment(generated="long reply"))
    gate = asyncio.Event()
    answers = iter(["old", "new"])

    async def caller(_i, _u):
        name = next(answers)
        if name == "old":
            await gate.wait()
        return {"heard": name, "means": "m", "decided": "d"}

    svc = ThoughtAndTranslitService(settings, caller=caller)
    first = asyncio.create_task(svc.evaluate_turn(call, turn))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert await svc.evaluate_turn(call, turn) is True
    gate.set()
    assert await first is False
    assert turn.eval.heard == "new" and turn.eval_status == "done"


# -- the result -------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome,color",
    [("strong", "green"), ("partial", "amber"), ("no_ask", "amber"), ("no_deal", "red"), ("too_little", "amber")],
)
async def test_color_only_comes_from_the_outcome(settings, outcome, color):
    call = make_call()
    exchange(call, "I want 20%", "We can do 15%.")
    result, fallback = await judge_outcome(call, settings, caller=says({"outcome": outcome, "headline": "Meera said 15%."}))
    assert (result["outcome"], result["color"], fallback) == (outcome, color, False)


@pytest.mark.asyncio
async def test_a_quick_yes_still_stands(settings):
    call = make_call()
    exchange(call, "Give me 20%", "Okay, I'll pitch 20% on Monday.", agreed="pitch 20% on Monday")
    result, _ = await judge_outcome(
        call, settings, caller=says({"outcome": "strong", "headline": "Meera will pitch 20% on Monday."})
    )
    assert result == {"outcome": "strong", "color": "green", "headline": "Meera will pitch 20% on Monday."}


@pytest.mark.asyncio
async def test_too_little_needs_no_clear_answer(settings):
    call = make_call()
    result, _ = await judge_outcome(call, settings, caller=says(AssertionError("no LLM call when nobody spoke")))
    assert result["outcome"] == "too_little" and result["headline"] == "Meera was just getting started."

    exchange(call, "Can I get Friday off?", "Yes, Friday is fine.", agreed="Friday off")
    result, fallback = await judge_outcome(call, settings, caller=says({"outcome": "too_little"}))
    assert result["outcome"] == "strong" and fallback


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ev,expected",
    [
        ({"agreed": "a year"}, ("strong", "Papa said yes.")),
        ({"refused": "no"}, ("no_deal", "Papa said no.")),
        ({}, ("partial", "Papa didn’t say yes.")),
    ],
)
async def test_timeout_uses_the_call_state(settings, ev, expected):
    settings.outcome.timeout_seconds = 0.01
    call = make_call("papa")
    exchange(call, "Give me a year", "Hmm.", **ev)

    async def slow(_i, _u):
        await asyncio.sleep(5)

    result, fallback = await judge_outcome(call, settings, caller=slow)
    assert fallback and (result["outcome"], result["headline"]) == expected
    assert settings.outcome.timeout_seconds != 6 and load_settings().outcome.timeout_seconds == 6


@pytest.mark.parametrize(
    "bad",
    ["Meera hung up on you.", "Meera ended the call.", "x" * 60, ""],
)
@pytest.mark.asyncio
async def test_a_headline_that_cannot_be_shown_is_written_again(settings, bad):
    call = make_call()
    exchange(call, "Can you move my desk?", "Yes, by Friday.")
    seen = []

    async def model(instructions, payload):
        seen.append((instructions, json.loads(payload)))
        return {"outcome": "strong", "headline": bad} if len(seen) == 1 else {"headline": "Your desk moves by Friday"}

    result, fallback = await judge_outcome(call, settings, caller=model)
    assert result == {"outcome": "strong", "color": "green", "headline": "Your desk moves by Friday."} and not fallback
    assert len(seen) == 2 and seen[1][1]["problem"] and seen[1][1]["how_it_ended"] == "strong"


@pytest.mark.asyncio
async def test_the_backup_headline_is_only_for_two_failures(settings):
    call = make_call()
    exchange(call, "Can you move my desk?", "Yes, by Friday.")
    result, _ = await judge_outcome(call, settings, caller=says({"outcome": "strong", "headline": "x" * 60}))
    assert result == {"outcome": "strong", "color": "green", "headline": "Meera said yes."}


@pytest.mark.parametrize("text", ["You got Friday off.", "Meera was friendly.", "Your desk moves by Friday."])
@pytest.mark.asyncio
async def test_a_good_headline_is_never_touched(settings, text):
    for outcome in ("strong", "partial", "no_ask", "no_deal"):
        call = make_call()
        exchange(call, "Hi, how are you?", "Good, you?")
        seen = []
        result, _ = await judge_outcome(call, settings, caller=says({"outcome": outcome, "headline": text}, seen))
        assert result["headline"] == text and len(seen) == 1


def test_no_character_assumes_a_topic():
    """People can call about anything, so nobody has a ready-made result."""
    for who in BUILT_IN_IDS:
        text = build_character_system_prompt(load_character(who), make_call().player).lower()
        assert not [w for w in ("salary", "raise,", "a raise", "5%", "nobody changes your mind") if w in text]


@pytest.mark.asyncio
async def test_outcome_prompt_has_what_the_rules_need(settings):
    call = make_call()
    exchange(call, "I want 20%", "Everyone gets 5%.")
    seen = []
    await judge_outcome(call, settings, caller=says({"outcome": "no_deal", "headline": ""}, seen))
    prompt, payload = seen[0]
    assert "It can be less than the caller first asked for" in prompt
    assert "main thing is still open" in prompt
    data = json.loads(payload)
    assert set(data["other_person"]) == {"name", "who", "most_they_can_agree_to", "usual_brush_off"}
    assert [t["who"] for t in data["transcript"]] == ["caller", "Meera"]


def test_wait_faces():
    call = make_call()
    assert build_wait_faces(call) == ["unmoved"]
    for mood in ("pleased", "hurt", "surprised", "won_over"):
        exchange(call, "some words", f"reply {mood}", mood=mood)
    assert build_wait_faces(call) == ["hurt", "surprised", "won_over"]


# -- the prompt -------------------------------------------------------------


@pytest.mark.parametrize("who", BUILT_IN_IDS)
def test_prompt_has_no_script(who):
    call = make_call(who)
    text = build_character_system_prompt(call.sheet, call.player)
    assert "There is no order to follow" in text and "is your call" in text
    assert "word for word" in text and len(call.sheet.sample_lines) >= 4
    for gone in ("private note", "HOW THE CALL GOES", "Push back in", "three times", "One to three", "They might call about"):
        assert gone not in text, gone


def test_greeting_leaves_the_topic_to_the_caller():
    named = greeting_instructions(make_call().player)
    assert "Priya" in named and "in English" in named and "Don't guess why they called" in named
    assert {pick_greeting("Hi Priya!\n\n2) Hey.\n- \"Hello?\"") for _ in range(60)} == {"Hi Priya!", "Hey.", "Hello?"}


def test_prompt_never_guesses_a_skipped_gender():
    none = build_character_system_prompt(make_call("papa", "none").sheet, make_call("papa", "none").player)
    assert "Never guess it" in none and "The caller is a woman" not in none
    woman = build_character_system_prompt(make_call("papa").sheet, make_call("papa").player)
    assert "The caller is a woman" in woman and "You are a man" in woman


def test_state_ignores_unfinished_turns():
    call = make_call()
    exchange(call, "hello there", "hi", status="failed")
    assert compute_call_state(call.turns).pushed_back is False
