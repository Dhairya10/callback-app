"""What was said and heard, and what the characters are told."""
from __future__ import annotations

import pytest

from agent.config import (
    BUILT_IN_IDS,
    build_character_system_prompt,
    greeting_instructions,
    load_character,
    pick_greeting,
)
from agent.session import ReplySegment

from .helpers import exchange, make_call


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


# -- the prompt -------------------------------------------------------------


def test_no_character_assumes_a_topic():
    """People can call about anything, so nobody has a ready-made result."""
    for who in BUILT_IN_IDS:
        text = build_character_system_prompt(load_character(who), make_call().player).lower()
        assert not [w for w in ("salary", "raise,", "a raise", "5%", "nobody changes your mind") if w in text]


@pytest.mark.parametrize("who", BUILT_IN_IDS)
def test_prompt_has_no_script(who):
    call = make_call(who)
    text = build_character_system_prompt(call.sheet, call.player)
    assert "There is no order to follow" in text and "is your call" in text
    assert "word for word" in text and len(call.sheet.sample_lines) >= 4
    assert "YOUR HALF OF THE CALL" in text and "Never write a row of dots" in text
    for gone in ("usually the whole reply", "They don't ask things", "private note", "HOW THE CALL GOES", "Push back in", "three times", "One to three", "They might call about"):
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
