from __future__ import annotations

import asyncio
import json

import pytest

from agent.config import build_character_system_prompt, load_settings
from agent.evaluation import build_wait_faces, clean_headline, judge_outcome
from agent.main import private_note
from agent.session import ReplySegment, compute_call_state, is_bare_apology
from agent.thought import ThoughtAndTranslitService, parse_turn_eval

from .helpers import exchange, make_call, says


@pytest.fixture
def settings():
    return load_settings()


def next_reply_allows_yes(call, said="Can you take 20% to your boss on Monday?") -> bool:
    turn = call.add_player_text(said)
    private_note(call, turn)
    return turn.yes_allowed


# -- a yes has to be earned -------------------------------------------------

EARNED = dict(pushed_back=True, brush_off=True, moved_by="three launches with numbers")


def test_yes_allowed_when_everything_is_there():
    call = make_call()
    exchange(call, "I led three launches", "Budget is tight. Maybe next quarter.", **EARNED)
    assert next_reply_allows_yes(call)


@pytest.mark.parametrize("missing", ["pushed_back", "brush_off", "moved_by"])
def test_each_missing_part_blocks_a_yes(missing):
    call = make_call()
    ev = {k: v for k, v in EARNED.items() if k != missing}
    exchange(call, "I led three launches", "Hmm.", **ev)
    assert not next_reply_allows_yes(call)


def test_first_reply_and_late_or_failed_check_mean_not_yet():
    call = make_call()
    assert not next_reply_allows_yes(call)
    for status in ("pending", "failed"):
        call = make_call()
        exchange(call, "I led three launches", "Maybe next quarter.", **EARNED)
        exchange(call, "So can you?", "Let me see.", status=status)
        assert not next_reply_allows_yes(call)


def test_please_never_wins():
    call = make_call()
    for _ in range(6):
        exchange(call, "Please, please give me the raise", "Maybe next quarter.", pushed_back=True, brush_off=True)
    assert not next_reply_allows_yes(call)
    assert "nothing they said has really moved you" in private_note(call, call.turns[-1])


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


def test_cold_then_repaired_then_cold_again_is_a_no():
    call = make_call()
    exchange(call, "I led three launches", "Maybe next quarter.", **EARNED)
    exchange(call, "But others here earn more", "Okay. No exceptions.", hurt=True)
    assert call.state.temperature == "cold"
    assert not next_reply_allows_yes(call, "What would your boss need to hear?")

    turn = call.turns[-1]
    turn.segments.append(ReplySegment(generated="Good question. Numbers."))
    call.add_heard_reply("Good question. Numbers.")
    turn.eval = parse_turn_eval(
        {"heard": "a", "means": "b", "decided": "c", "moved_by": "asked what my boss needs"}, turn.user_raw
    )
    turn.eval_status = "done"
    assert call.state.temperature == "warm"
    assert next_reply_allows_yes(call, "Then take 20% to her on Monday")

    call.turns[-1].segments.append(ReplySegment(generated="Hmm."))
    call.add_heard_reply("Hmm.")
    call.turns[-1].eval_status = "done"
    exchange(call, "Fine, I will quit", "No.", hurt=True)
    exchange(call, "Sorry, I do have numbers", "No.", repaired=True, moved_by="numbers")
    assert not next_reply_allows_yes(call)
    assert "end_call" in private_note(call, call.turns[-1])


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
async def test_a_yes_that_was_not_earned_still_stands(settings):
    call = make_call()
    exchange(call, "Give me 20%", "Okay, I'll pitch 20% on Monday.", agreed="pitch 20% on Monday")
    assert not call.state.yes_allowed
    result, _ = await judge_outcome(
        call, settings, caller=says({"outcome": "strong", "headline": "Meera will pitch 20% on Monday."})
    )
    assert result == {"outcome": "strong", "color": "green", "headline": "Meera will pitch 20% on Monday."}


@pytest.mark.asyncio
async def test_too_little_needs_no_clear_answer(settings):
    call = make_call()
    result, _ = await judge_outcome(call, settings, caller=says(AssertionError("no LLM call when nobody spoke")))
    assert result["outcome"] == "too_little" and result["headline"] == "Nothing settled yet."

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


def test_headlines_are_fixed_without_changing_the_result():
    call = make_call()
    assert clean_headline("Meera hung up on you.", "no_deal", call) == "Meera said no."
    assert clean_headline("Meera ended the call.", "no_deal", call) == "Meera said no."
    assert clean_headline("मीरा मान गई", "strong", call) == "Meera will take it to her boss."
    assert clean_headline("x" * 60, "partial", call) == "Meera didn’t say yes."
    assert clean_headline("You got 20%.", "strong", call) == "Meera will take it to her boss."
    assert clean_headline("You got Friday off.", "strong", call) == "You got Friday off."
    assert clean_headline("Meera was friendly.", "no_ask", call) == "You never asked for anything."
    assert clean_headline("Meera will pitch 20% on Monday", "strong", call) == "Meera will pitch 20% on Monday."
    for outcome in ("strong", "partial", "no_ask", "no_deal", "too_little"):
        assert 1 <= len(clean_headline("", outcome, call)) <= 40


@pytest.mark.asyncio
async def test_outcome_prompt_has_what_the_rules_need(settings):
    call = make_call()
    exchange(call, "I want 20%", "Everyone gets 5%.")
    seen = []
    await judge_outcome(call, settings, caller=says({"outcome": "no_deal", "headline": ""}, seen))
    prompt, payload = seen[0]
    assert "asking for 20% and settling on 15% is strong" in prompt
    assert "main thing is still open" in prompt
    data = json.loads(payload)
    assert "5%" in data["other_person"]["if_nothing_changes"]
    assert [t["who"] for t in data["transcript"]] == ["caller", "Meera"]


def test_wait_faces():
    call = make_call()
    assert build_wait_faces(call) == ["unmoved"]
    for mood in ("pleased", "hurt", "surprised", "won_over"):
        exchange(call, "some words", f"reply {mood}", mood=mood)
    assert build_wait_faces(call) == ["hurt", "surprised", "won_over"]


# -- the prompt -------------------------------------------------------------


def test_prompt_never_guesses_a_skipped_gender():
    none = build_character_system_prompt(make_call("papa", "none").sheet, make_call("papa", "none").player)
    assert "Never guess it" in none and "The caller is a woman" not in none
    woman = build_character_system_prompt(make_call("papa").sheet, make_call("papa").player)
    assert "The caller is a woman" in woman and "You are a man" in woman


def test_state_ignores_unfinished_turns():
    call = make_call()
    exchange(call, "hello there", "hi", status="failed")
    assert compute_call_state(call.turns).pushed_back is False
