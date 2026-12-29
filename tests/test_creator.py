from __future__ import annotations

import json
import random

import pytest

from agent import creator
from agent.config import (
    FACE_IDS,
    HIDDEN_TEXT_FIELDS,
    PlayerProfile,
    build_character_system_prompt,
    custom_character_sheet,
    fixed_line,
    load_settings,
    prompt,
)
from agent.guard import has_devanagari
from agent.sealing import open_sheet, seal_sheet
from agent.store import SessionStore, route_public_get

from .helpers import SID, says, writes

HIDDEN = {k: f"value for {k}" for k in HIDDEN_TEXT_FIELDS} | {"sample_lines": ["Haan?", "Arre."], "life_facts": ["a", "b", "c"]}
INTAKE = [
    {"who": "app", "text": fixed_line("creator_opening")},
    {"who": "you", "text": "Neha, she's on my team. She laughs things off and says yaar a lot"},
]
GOOD = {
    "about_someone": True,
    "name": "Neha",
    "role_label": "teammate",
    "home_line": "Loves a joke, takes the credit",
    "description": "Neha is on your team. She laughs things off.",
    "gender": "woman",
    "age": "unclear",
    "hidden_sheet": HIDDEN,
}


ABOUT = {"livekit_session_id": "RM_abc", "voice": "simran", "log": [{"at": "now", "name": "speech_start"}]}


@pytest.fixture(autouse=True)
def secret(monkeypatch, tmp_path):
    monkeypatch.setenv("SHEET_SECRET", "test-secret")
    monkeypatch.setenv("SESSION_LOG_DIR", str(tmp_path))


@pytest.fixture
def settings():
    return load_settings()


# -- faces ------------------------------------------------------------------


@pytest.mark.parametrize("gender", ["woman", "man"])
@pytest.mark.parametrize("age,suffix", [("young", "young"), ("middle-aged", "middle"), ("older", "older")])
def test_clear_gender_and_age_pick_the_exact_face(gender, age, suffix):
    assert creator.pick_avatar_face(gender, age, list(FACE_IDS)) == f"{gender}_{suffix}"


def test_unclear_age_is_middle_aged_never_a_random_old_man():
    for seed in range(20):
        assert creator.pick_avatar_face("man", "unclear", ["man_middle"], random.Random(seed)) == "man_middle"


def test_unclear_gender_picks_either_and_skips_used_faces():
    seen = {creator.pick_avatar_face("unclear", "unclear", [], random.Random(s)) for s in range(50)}
    assert seen == {"woman_middle", "man_middle"}
    assert creator.pick_avatar_face("unclear", "older", ["man_older"]) == "woman_older"


# -- sealing ----------------------------------------------------------------


def test_sealed_sheet_roundtrip(monkeypatch):
    sealed = seal_sheet(HIDDEN)
    assert "worry" not in sealed and open_sheet(sealed) == HIDDEN
    assert open_sheet(sealed[:-4] + "AAAA") is None
    assert open_sheet(None) is None
    monkeypatch.setenv("SHEET_SECRET", "another")
    assert open_sheet(sealed) is None


def test_a_local_key_is_made_once(monkeypatch):
    monkeypatch.delenv("SHEET_SECRET")
    assert open_sheet(seal_sheet(HIDDEN)) == HIDDEN


# -- creating ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_character(settings):
    result = await creator.synthesize_character(settings, INTAKE, [], caller=says(GOOD))
    c = result["character"]
    assert c["contactTitle"] == "Neha (Teammate)" and len(c["homeLine"]) <= 32
    assert c["faceId"].startswith("woman_") and c["id"].startswith("custom_")
    assert open_sheet(c["sealedSheet"]) == HIDDEN
    assert "value for" not in json.dumps({**c, "sealedSheet": ""})


@pytest.mark.asyncio
async def test_no_name_uses_the_role_then_no_name_yet(settings):
    r = await creator.synthesize_character(settings, INTAKE, [], caller=says({**GOOD, "name": ""}))
    assert (r["character"]["name"], r["character"]["contactTitle"]) == ("Teammate", "Teammate")
    r = await creator.synthesize_character(settings, INTAKE, [], caller=says({**GOOD, "name": "", "role_label": ""}))
    assert r["character"]["name"] == "No name yet"


@pytest.mark.asyncio
async def test_long_and_hindi_text_is_cleaned(settings):
    r = await creator.synthesize_character(
        settings,
        INTAKE,
        [],
        caller=says({**GOOD, "home_line": "Always friendly and warm but somehow never there", "description": "वो हंसती है"}),
    )
    assert len(r["character"]["homeLine"]) <= 32 and not r["character"]["homeLine"].endswith(("but", "and"))
    assert not has_devanagari(r["character"]["description"])


@pytest.mark.asyncio
async def test_nothing_said_is_empty_without_an_llm_call(settings):
    boom = says(AssertionError("no LLM call"))
    assert await creator.synthesize_character(settings, INTAKE[:1], [], caller=boom) == {"empty": True}
    assert await creator.synthesize_character(settings, INTAKE, [], caller=says({"about_someone": False})) == {"empty": True}


@pytest.mark.asyncio
async def test_failed_creation_keeps_the_conversation_for_try_again(settings, tmp_path):
    store = SessionStore(tmp_path)
    down = says(RuntimeError("down"))
    assert await creator.create_and_save(store, settings, SID, INTAKE, [], ABOUT, caller=down) == {"failed": True}
    status, public = route_public_get(store, f"/sessions/{SID}")
    assert status == 200 and public["status"] == "failed" and "intake" not in public

    again = await creator.retry_creation(store, settings, SID, caller=says(GOOD))
    assert again["character"]["name"] == "Neha"
    assert ABOUT.items() <= store.read_record(SID)["internal"].items()
    assert "simran" not in json.dumps(store.read_public(SID))
    # A second tap must not make a second Neha.
    same = await creator.retry_creation(store, settings, SID, caller=says(AssertionError("no LLM call")))
    assert same["character"]["id"] == again["character"]["id"]
    assert await creator.retry_creation(store, settings, "sess_01ARZ3NDEKTSV4RRFFQ69G5FAA") is None


# -- shown while it is being written ----------------------------------------

IN_ORDER = {k: GOOD[k] for k in ("about_someone", "name", "role_label", "gender", "age", "home_line", "description", "hidden_sheet")}


@pytest.mark.asyncio
async def test_the_name_and_face_come_first_then_one_sentence_at_a_time(settings):
    drafts = []
    answer = {**IN_ORDER, "description": 'Neha is on your team. She says "yaar" a lot! She laughs'}
    r = await creator.synthesize_character(settings, INTAKE, [], stream=writes(answer), on_draft=drafts.append)
    assert [d["description"] for d in drafts] == [
        "",
        "Neha is on your team.",
        'Neha is on your team. She says "yaar" a lot!',
        answer["description"],
    ]
    assert {(d["name"], d["faceId"]) for d in drafts} == {("Neha", r["character"]["faceId"])}
    assert "value for" not in json.dumps(drafts)


@pytest.mark.asyncio
async def test_the_face_they_saw_first_is_the_one_that_is_kept(settings):
    for _ in range(10):
        drafts = []
        r = await creator.synthesize_character(
            settings, INTAKE, [], stream=writes({**IN_ORDER, "name": "", "gender": "unclear"}), on_draft=drafts.append
        )
        assert {d["faceId"] for d in drafts} == {r["character"]["faceId"]}
        assert {d["name"] for d in drafts} == {"Teammate"}


@pytest.mark.asyncio
async def test_no_draft_for_nobody_or_for_hindi_letters(settings):
    drafts = []
    nobody = {"about_someone": False, "name": "", "role_label": "", "gender": "unclear", "age": "unclear"}
    assert await creator.synthesize_character(settings, INTAKE, [], stream=writes(nobody), on_draft=drafts.append) == {"empty": True}
    await creator.synthesize_character(settings, INTAKE, [], stream=writes({**IN_ORDER, "name": "नेहा"}), on_draft=drafts.append)
    assert drafts == []


@pytest.mark.asyncio
async def test_writing_is_tried_again_only_if_nothing_was_written(settings):
    r = await creator.synthesize_character(settings, INTAKE, [], stream=writes(RuntimeError("down"), IN_ORDER))
    assert r["character"]["name"] == "Neha"
    calls = []

    async def breaks_off(_model, instructions, payload):
        calls.append(payload)
        yield '{"about_someone": true'
        raise RuntimeError("cut off")

    with pytest.raises(RuntimeError):
        await creator.synthesize_character(settings, INTAKE, [], stream=breaks_off)
    assert len(calls) == 1


def make_agent(settings, tmp_path):
    from types import SimpleNamespace

    from agent.trace import DevTracer

    return creator.CreatorVoiceAgent(
        ctx=SimpleNamespace(room=SimpleNamespace(remote_participants={})),
        settings=settings,
        player=PlayerProfile("Priya", "woman"),
        session_id=SID,
        used_face_ids=[],
        voice=None,
        letters=None,
        store=SessionStore(tmp_path),
        tracer=DevTracer(SID, tmp_path, enabled=False),
    )


@pytest.mark.asyncio
async def test_ending_mid_sentence_keeps_the_half_sentence(settings, tmp_path):
    agent = make_agent(settings, tmp_path)
    agent.on_partial("She's my landlord", is_final=True)
    agent.on_partial("and she never", is_final=False)
    assert agent._full_intake() == [{"who": "you", "text": "She's my landlord and she never"}]
    agent._clear_partial()
    assert agent._full_intake() == []


@pytest.mark.asyncio
async def test_anything_else_is_never_asked_twice(settings, tmp_path):
    from types import SimpleNamespace

    from livekit.agents.llm import ChatContext

    agent = make_agent(settings, tmp_path)

    async def note_after(app_line, said):
        agent.intake.append({"who": "app", "text": app_line})
        agent.questions_asked += "?" in app_line
        agent.asked_anything_else |= bool(creator.ANYTHING_ELSE_RE.search(app_line))
        ctx = ChatContext.empty()
        await agent.on_user_turn_completed(ctx, SimpleNamespace(text_content=said))
        return [i.text_content for i in ctx.items]

    assert await note_after("So, who is it?", "Abhishek") == []
    assert await note_after("Who's he to you?", "My flatmate") == []
    agent.questions_asked = 4
    assert "last question" in (await note_after("Dramatic how?", "He shouts"))[0]
    agent.questions_asked = 3
    for line in ("Anything else about Abhishek?", "Ha, okay."):
        assert await note_after(line, "No, that's it.") == [prompt("creator_already_asked")]


def on_a_call(agent, monkeypatch, sent):
    """Speaks into `sent` instead of a room."""
    from types import SimpleNamespace

    async def rpc(_room, method, payload):
        sent.append(method)
        return True

    async def say(line, allow_interruptions=True):
        sent.append(line)

    session = SimpleNamespace(
        say=say,
        current_speech=None,
        interrupt=lambda force=False: None,
        input=SimpleNamespace(set_audio_enabled=lambda _on: None),
    )
    monkeypatch.setattr(creator, "send_rpc", rpc)
    monkeypatch.setattr(creator.CreatorVoiceAgent, "session", property(lambda _self: session))

    async def write(_intake):
        import asyncio

        await asyncio.sleep(0.02)
        sent.append("written")
        return {"empty": False, "character": {"name": "Neha"}}

    agent._write = write


@pytest.mark.asyncio
async def test_the_friend_says_goodbye_and_the_screen_moves_on_before_the_text_is_ready(settings, tmp_path, monkeypatch):
    agent, sent = make_agent(settings, tmp_path), []
    on_a_call(agent, monkeypatch, sent)
    agent.intake.append({"who": "you", "text": "Neha, she's loud"})
    await agent.wrap_up("complete")
    assert sent == [fixed_line("creator_closing"), "creator_ended", "written", "character_created"]


@pytest.mark.asyncio
async def test_the_screen_fills_in_only_after_the_goodbye(settings, tmp_path, monkeypatch):
    import asyncio

    agent, sent = make_agent(settings, tmp_path), []
    on_a_call(agent, monkeypatch, sent)

    async def write(_intake):
        agent._on_draft({"name": "Neha", "faceId": "woman_middle", "description": ""})
        await asyncio.sleep(0.08)
        agent._on_draft({"name": "Neha", "faceId": "woman_middle", "description": "She jokes."})
        await asyncio.sleep(0.12)
        return {"empty": False, "character": {"name": "Neha"}}

    agent._write = write
    agent.intake.append({"who": "you", "text": "Neha, she's loud"})
    await agent.wrap_up("complete")
    assert sent == [
        fixed_line("creator_closing"), "creator_ended", "character_progress", "character_progress", "character_created",
    ]


@pytest.mark.asyncio
async def test_tapping_end_skips_the_goodbye(settings, tmp_path, monkeypatch):
    agent, sent = make_agent(settings, tmp_path), []
    on_a_call(agent, monkeypatch, sent)
    agent.intake.append({"who": "you", "text": "Neha, she's loud"})
    await agent.finish("player_ended")
    assert sent == ["creator_ended", "written", "character_created"]


# -- editing ----------------------------------------------------------------


def edit(**over):
    return {
        "faceId": "woman_young",
        "oldDescription": "She jokes. She is always late.",
        "newDescription": "She jokes. She shouts when pushed.",
        "homeLine": "Loves a joke",
        "intake": INTAKE,
        "sealedSheet": seal_sheet(HIDDEN),
        **over,
    }


@pytest.mark.asyncio
async def test_same_text_makes_no_llm_call(settings):
    body = edit(newDescription="She jokes. She is always late.")
    out = await creator.resynthesize_character(settings, body, caller=says(AssertionError("no LLM call")))
    assert out == {"homeLine": None, "sealedSheet": body["sealedSheet"]}


@pytest.mark.asyncio
async def test_edit_changes_only_what_it_affects(settings):
    seen = []
    llm = says({"changed": {"when_pushed": "You shout.", "made_up": "x", "worry_underneath": ""}, "home_line": None}, seen)
    out = await creator.resynthesize_character(settings, edit(), caller=llm)
    new = open_sheet(out["sealedSheet"])
    assert new["when_pushed"] == "You shout."
    assert {k: v for k, v in new.items() if k != "when_pushed"} == {k: v for k, v in HIDDEN.items() if k != "when_pushed"}
    assert out["homeLine"] is None
    prompt, payload = seen[0]
    assert "never bring it back from the conversation" in prompt
    assert {"old_text", "new_text", "conversation", "hidden_sheet"} <= set(json.loads(payload))


@pytest.mark.asyncio
async def test_failed_edit_returns_nothing(settings):
    assert await creator.resynthesize_character(settings, edit(), caller=says(RuntimeError("down"))) is None


@pytest.mark.asyncio
async def test_sheet_sealed_with_an_old_key_is_written_again(settings):
    out = await creator.resynthesize_character(settings, edit(sealedSheet="v1.broken"), caller=says(GOOD))
    assert open_sheet(out["sealedSheet"]) == HIDDEN


@pytest.mark.asyncio
async def test_a_sheet_from_before_talking_styles_still_works(settings):
    old = {k: v for k, v in HIDDEN.items() if k not in ("how_they_talk", "sample_lines")} | {"opening_line": "Hey?"}
    custom = {"id": "custom_1", "name": "Abhishek", "faceId": "man_young", "description": "Dramatic."}
    text = build_character_system_prompt(custom_character_sheet(custom, old), PlayerProfile("Priya", "none"))
    assert "Dramatic." in text and "Hey?" not in text and "for style only" not in text
    llm = says({"changed": {"how_they_talk": "Loud.", "sample_lines": ["Bro!"]}, "home_line": None})
    out = await creator.resynthesize_character(settings, edit(sealedSheet=seal_sheet(old)), caller=llm)
    new = custom_character_sheet(custom, open_sheet(out["sealedSheet"]))
    assert (new.how_they_talk, new.sample_lines) == ("Loud.", ["Bro!"])


# -- on the call ------------------------------------------------------------


def test_name_and_gender_come_from_what_was_saved(settings):
    custom = {"id": "custom_1", "name": "Neha", "roleLabel": "Teammate", "faceId": "woman_young", "description": "Jokes."}
    she = custom_character_sheet(custom, HIDDEN)
    he = custom_character_sheet({**custom, "name": "Nikhil", "faceId": "man_older"}, HIDDEN)
    assert "You are a woman" in build_character_system_prompt(she, PlayerProfile("Priya", "none"))
    assert "You are a man" in build_character_system_prompt(he, PlayerProfile("Priya", "none"))
    assert she.worry_underneath == he.worry_underneath
    assert settings.voices.speaker_for(she) != settings.voices.speaker_for(he)
    assert custom_character_sheet(custom, None).what_moves_them  # still playable without the hidden part


def test_every_voice_works_and_fits_the_avatar(settings):
    from livekit.plugins.sarvam.tts import MODEL_SPEAKER_COMPATIBILITY

    v = settings.voices
    everyone = [*v.built_in.values(), *v.avatars.values()]
    known = MODEL_SPEAKER_COMPATIBILITY[v.model]["all"]
    assert all(s in known for s in [v.creator, *everyone])
    # A voice may be shared, but never between a woman and a man.
    women = {v.built_in["meera"], *(s for f, s in v.avatars.items() if f.startswith("woman_"))}
    men = {v.built_in["papa"], v.built_in["rajesh"], *(s for f, s in v.avatars.items() if f.startswith("man_"))}
    assert not women & men


def test_interview_rules_are_in_the_prompt(settings):
    text = creator.creator_instructions(PlayerProfile("Priya", "woman"), settings.creator.max_questions)
    assert "Got it. Anything" not in text and "in this order" not in text
    for must in (fixed_line("creator_opening"), "Save that for the call with", "at most 6 questions", "Whether it is a man or a woman"):
        assert must in text
