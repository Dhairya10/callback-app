"""config.yaml: what's in it reaches the characters, and mistakes are caught before a call."""
from __future__ import annotations

import re

import pytest
import yaml

from agent import config, creator, debrief, evaluation, thought
from agent.config import CONFIG_PATH, ConfigError, PlayerProfile, build_character_system_prompt, load_character, read_config
from agent.store import SessionStore, route_public_get

from .helpers import make_call


@pytest.fixture
def broken(tmp_path):
    """Change the real file, and return what the agent says about it."""

    def check(old: str, new: str) -> str:
        text = CONFIG_PATH.read_text(encoding="utf-8")
        assert old in text, old
        path = tmp_path / "config.yaml"
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        with pytest.raises(ConfigError) as err:
            read_config(path)
        return str(err.value)

    return check


def test_the_file_is_fine():
    read_config()


def test_life_facts_and_voices_reach_the_call():
    raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    for cid, person in raw["characters"].items():
        sheet = load_character(cid)
        assert sheet.life_facts == person["life_facts"]
        assert config.load_settings().voices.speaker_for(sheet) == person["voice"]
        assert person["life_facts"][0] in build_character_system_prompt(sheet, PlayerProfile("Priya", "woman"))


@pytest.mark.parametrize(
    "old,new,says",
    [
        ("WHO YOU ARE\n    {personality}", "WHO YOU ARE\n    {personalty}", "prompts.character has {personalty}"),
        ("{caller} is calling you", "{caller is calling you", "stray curly bracket"),
        ("Return STRICT JSON: {answer_format}", "Return STRICT JSON:", "prompts.result needs {answer_format}"),
        ("voice: ratan_hi_customer_expressive", "voice: ratan_hi_custmer", "Sarvam has no voice called"),
        ("    woman_older: shalini_enhi_companion\n", "", "voices.avatars.woman_older is missing"),
        ("max_questions: 6", "max_questions: six", "should be a number, 0 or more, not 'six'"),
        ("max_questions: 6", "max_question: 6", "settings.creator.max_question isn't a setting"),
        ("  creator_closing:", "  creator_closng:", "lines.creator_closing is missing"),
        ("    what_moves_them: >-", "    what_move_them: >-", "characters.meera.what_moves_them is missing"),
        ("    name: Meera", "   name: Meera", "isn't valid YAML near line"),
    ],
)
def test_a_mistake_is_explained(broken, old, new, says):
    assert says in broken(old, new)


def test_every_word_in_a_prompt_is_filled_in():
    custom = config.custom_character_sheet({"name": "Neha", "faceId": "woman_young", "description": "Loud."}, None)
    texts = [
        thought.instructions(),
        evaluation.instructions(),
        debrief.instructions(),
        creator.write_instructions(),
        creator.update_instructions(),
        creator.creator_instructions(PlayerProfile("", "none"), 6),
        config.greeting_instructions(PlayerProfile("", "none")),
        build_character_system_prompt(custom, PlayerProfile("", "none")),
        build_character_system_prompt(load_character("papa"), PlayerProfile("Priya", "man")),
    ]
    for text in texts:
        assert not re.search(r"\{[a-z_]+\}", text), text[:80]
    # Lines about something this person doesn't have are left out.
    assert "Small facts about your life" not in texts[-2] and "Small facts about your life" in texts[-1]
    assert "how the caller describes you" in texts[-2] and "how the caller describes you" not in texts[-1]


def test_what_a_player_wrote_is_never_treated_as_a_word_to_fill_in():
    custom = {"name": "Neha", "faceId": "woman_young", "description": "Says {worry_underneath} a lot."}
    text = build_character_system_prompt(config.custom_character_sheet(custom, None), PlayerProfile("Priya", "none"))
    assert "Says {worry_underneath} a lot." in text


def test_backup_headlines_fit_the_screen():
    call = make_call()
    call.sheet.name = "W" * config.MAX_NAME_CHARS
    for outcome in evaluation.COLOR_FOR_OUTCOME:
        assert len(evaluation.default_headline(outcome, call)) <= evaluation.MAX_HEADLINE_CHARS


def test_the_browser_gets_one_setting_and_nothing_else(tmp_path):
    status, body = route_public_get(SessionStore(tmp_path), "/app-settings")
    assert status == 200 and body == {"trickReplayDelaySeconds": 2.0}
