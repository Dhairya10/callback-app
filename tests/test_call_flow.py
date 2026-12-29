"""The voice agent around the LLM: goodbyes, results, timers, saved files."""
from __future__ import annotations

import asyncio
import json
import time
from io import StringIO
from types import SimpleNamespace

import pytest
from livekit.agents.llm import ChatContext
from rich.console import Console

from agent import main as agent_main
from agent.config import PlayerProfile, build_character_system_prompt, load_settings, prompt
from agent.guard import clean_roman_text, fallback_romanize, has_devanagari
from agent.rtc_utils import build_turn_taking, hold_first_sentence, log_mic, mostly_hindi
from agent.session import ReplySegment
from agent.store import SessionStore, route_public_get
from agent.telemetry import TelemetryClient
from agent.timers import CallTimers
from agent.trace import DevTracer
from tools.inspector import list_sessions, route_inspector_api

from .helpers import SID, exchange, make_call


@pytest.fixture
def settings():
    return load_settings()


class FakeLetters:
    async def to_roman(self, text):
        return fallback_romanize(text)


@pytest.fixture
def rig(monkeypatch, tmp_path, settings):
    sent = []

    async def fake_rpc(_room, method, payload):
        sent.append((method, payload))
        return True

    async def read_call(call, _settings, *, on_result, trace_out):
        trace_out.update(tries=1, result_by="big", moments_by="small", problems=["big: no moments"])
        if call.test_outcome:
            on_result(call.test_outcome, "Meera will pitch 20%.")
        return call.test_answer

    monkeypatch.setattr(agent_main, "send_rpc", fake_rpc)
    monkeypatch.setattr(agent_main, "read_call", read_call)
    call = make_call()
    call.test_outcome = "strong"
    call.test_answer = {"moments": [{"line": 1, "mark": "worked", "thoughts": ["a", "b", "c"]}], "next_time_trick": "label"}
    agent = agent_main.CallbackVoiceAgent(
        ctx=SimpleNamespace(room=None),
        call=call,
        settings=settings,
        voice=SimpleNamespace(speaker="x", lang="en-IN"),
        letters=FakeLetters(),
        store=SessionStore(tmp_path),
        telemetry=TelemetryClient(api_key=None),
        tracer=DevTracer(SID, tmp_path, enabled=False),
    )

    async def done():
        return None

    settings.call.goodbye_pause_seconds = 0.1
    fake_session = SimpleNamespace(
        user_state="listening",
        interrupt=lambda force=False: asyncio.ensure_future(done()),
        input=SimpleNamespace(set_audio_enabled=lambda _e: None),
    )
    monkeypatch.setattr(agent_main.CallbackVoiceAgent, "session", property(lambda _self: fake_session))
    return SimpleNamespace(agent=agent, call=call, sent=sent, store=agent.store)


async def drain(agent):
    while agent._tasks:
        await asyncio.gather(*list(agent._tasks), return_exceptions=True)


def context(interrupted=False):
    def disallow():
        if interrupted:
            raise RuntimeError

    async def playout():
        return None

    return SimpleNamespace(disallow_interruptions=disallow, wait_for_playout=playout)


@pytest.mark.asyncio
async def test_result_then_debrief_and_only_public_data_is_served(rig):
    exchange(rig.call, "I want 20%", "Okay, Monday.")
    await rig.agent.finish_call("player_ended")
    await rig.agent.finish_call("disconnected")  # a second end changes nothing
    assert [m for m, _ in rig.sent] == ["call_ending", "call_ended", "debrief_ready"]
    ended = rig.sent[1][1]
    assert set(ended) == {"outcome", "color", "headline", "durationSec", "debriefEligible"}
    assert rig.sent[2][1]["nextTimeTrick"] is None
    status, public = route_public_get(rig.store, f"/sessions/{SID}")
    assert status == 200 and public["status"] == "debrief_ready"
    assert public["debrief"]["moments"][0]["player_quote"] == "I want 20%"
    assert "worry" not in json.dumps(public) and "turns" not in public
    inside = rig.store.read_record(SID)["internal"]
    assert inside["debrief_written_by"] == {"result": "big", "moments": "small"}
    assert inside["debrief_problems"] == ["big: no moments"]


def test_a_silence_they_break_is_kept_and_then_starts_again(rig):
    agent, call = rig.agent, rig.call
    agent._quiet_since = time.monotonic() - 5
    agent.on_speaking_first()  # the hello: nobody was being quiet yet
    agent.on_reply_heard("Hello?", False)
    assert "silence_before_s" not in call.transcript[-1]
    exchange(call, "I want to resign", "Hmm.")
    agent._quiet_since = time.monotonic() - 7
    agent.on_speaking_first()
    agent.on_reply_heard("When did you decide this?", False)
    assert call.transcript[-1]["silence_before_s"] == 7.0
    agent.on_player_started_speaking()
    assert agent._silence_before == 0.0


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome,sent", [("strong", ["call_ended", "debrief_failed"]), (None, ["debrief_failed"])])
async def test_a_failed_read_says_so_and_never_guesses(rig, outcome, sent):
    exchange(rig.call, "I want 20%", "Okay, Monday.")
    rig.call.test_outcome, rig.call.test_answer = outcome, {}
    await rig.agent.finish_call("player_ended")
    await drain(rig.agent)
    assert [m for m, _ in rig.sent] == ["call_ending", *sent]
    _, public = route_public_get(rig.store, f"/sessions/{SID}")
    assert public["status"] == "debrief_failed" and bool(public["result"]) is bool(outcome)


@pytest.mark.asyncio
async def test_too_little_has_no_debrief(rig):
    rig.call.test_outcome = "too_little"
    await rig.agent.finish_call("player_ended")
    await drain(rig.agent)
    assert [m for m, _ in rig.sent] == ["call_ending", "call_ended"] and rig.sent[1][1]["debriefEligible"] is False


@pytest.mark.asyncio
async def test_end_call_after_a_spoken_goodbye(rig):
    turn = rig.call.add_player_text("Bye Meera")
    turn.segments.append(ReplySegment(generated="Bye, take care."))
    rig.agent.replying_to = turn
    assert await rig.agent.tool_end_call(context()) is None
    await drain(rig.agent)
    assert rig.call.end_reason == "character_ended"
    assert rig.call.transcript[-1]["text"] == "Bye, take care."


@pytest.mark.asyncio
async def test_end_call_without_a_goodbye_asks_for_one(rig):
    rig.agent.replying_to = rig.call.add_player_text("Bye Meera")
    assert "goodbye" in await rig.agent.tool_end_call(context())
    assert not rig.agent._ended
    rig.agent.on_reply_heard("Bye!", interrupted=False)
    await drain(rig.agent)
    assert rig.agent._ended


@pytest.mark.asyncio
async def test_talking_over_the_goodbye_keeps_the_call_going(rig):
    rig.agent.replying_to = rig.call.add_player_text("Okay")
    assert await rig.agent.tool_end_call(context(interrupted=True)) is None
    await drain(rig.agent)
    assert not rig.agent._ending and not rig.agent._ended


async def says_goodbye(agent, call, said="Okay bye", reply="Bye, take care."):
    turn = call.add_player_text(said)
    turn.segments.append(ReplySegment(generated=reply))
    agent.replying_to = turn
    await agent.tool_end_call(context())
    call.add_heard_reply(reply)
    await asyncio.sleep(0.02)  # the line is open now


async def player_says(agent, text):
    ctx = ChatContext.empty()
    await agent.on_user_turn_completed(ctx, SimpleNamespace(text_content=text))
    return [i.text_content for i in ctx.items]


@pytest.mark.asyncio
async def test_the_line_stays_open_for_a_moment_after_the_goodbye(rig):
    await says_goodbye(rig.agent, rig.call)
    assert not rig.agent._ended
    await drain(rig.agent)
    assert rig.agent._ended and rig.sent[0][0] == "call_ending"


@pytest.mark.asyncio
async def test_something_more_to_say_keeps_the_call_going(rig):
    await says_goodbye(rig.agent, rig.call)
    assert await player_says(rig.agent, "Wait, one more thing") == [prompt("after_goodbye")]
    await drain(rig.agent)
    assert not rig.agent._ending and not rig.agent._ended and rig.sent == []
    rig.call.turns[-1].segments.append(ReplySegment(generated="Tell me."))
    rig.call.add_heard_reply("Tell me.")
    assert await player_says(rig.agent, "Can I take Friday off?") == []  # an ordinary call again


@pytest.mark.asyncio
async def test_a_bye_back_hangs_up_without_another_goodbye(rig):
    await says_goodbye(rig.agent, rig.call)
    await player_says(rig.agent, "Bye")
    assert await rig.agent.tool_end_call(context()) is None
    await drain(rig.agent)
    assert rig.call.end_reason == "character_ended"
    assert rig.call.transcript[-1] == {"who": "player", "text": "Bye", "turn": 2}


@pytest.mark.asyncio
async def test_it_waits_while_the_player_is_still_talking(rig, monkeypatch):
    monkeypatch.setattr(agent_main, "NO_WORDS_AFTER_S", 0.1)
    rig.agent.session.user_state = "speaking"
    await says_goodbye(rig.agent, rig.call)
    await asyncio.sleep(0.3)
    assert not rig.agent._ended
    rig.agent.session.user_state = "listening"  # it was only a cough
    await drain(rig.agent)
    assert rig.agent._ended


@pytest.mark.asyncio
async def test_words_said_over_the_goodbye_get_an_answer(rig):
    asked = []
    rig.agent.session.generate_reply = lambda instructions: asked.append(instructions)
    rig.agent.on_words_over_goodbye("Hello")  # nobody is saying goodbye yet
    rig.agent.begin_goodbye()
    rig.agent.on_words_over_goodbye("Wait, I'm here")
    await rig.agent.hang_up("no_response")
    assert asked == [prompt("after_goodbye")] and not rig.agent._ending and not rig.agent._ended
    assert rig.call.transcript[-1]["text"] == "Wait, I'm here"


@pytest.mark.asyncio
async def test_language_is_known_before_the_voice_starts():
    async def chunks():
        for c in ("ठीक ", "है। ", "Let me ", "see."):
            yield c

    first, rest = await hold_first_sentence(chunks())
    assert has_devanagari(first)
    assert "".join([c async for c in rest]) == "ठीक है। Let me see."


# -- timers -----------------------------------------------------------------


def make_timers(call, settings, events):
    def note(name):
        async def fn(*args):
            events.append((name, *args))

        return fn

    return CallTimers(
        call,
        settings,
        send_no_sound_fn=note("no_sound"),
        on_mic_check=note("mic_check"),
        on_silence_step=note("step"),
        on_silence_goodbye=note("goodbye"),
        on_disconnect_timeout=note("lost"),
    )


@pytest.mark.asyncio
async def test_silence_steps_end_in_one_goodbye(settings):
    for k in ("mic_check", "check_in", "second_check", "goodbye"):
        setattr(settings.silence, k, 0.0)
    events = []
    timers = make_timers(make_call(), settings, events)
    timers._heard_player = True
    for _ in range(5):
        timers.on_agent_listening()
        await asyncio.sleep(0.01)
    assert events == [("step", 1), ("step", 2), ("goodbye",)]
    await timers.on_user_started_speaking()  # they came back just in time
    timers.on_agent_listening()
    await asyncio.sleep(0.01)
    assert events[-1] == ("step", 1)


@pytest.mark.asyncio
async def test_mic_check_and_speaking_starts_over(settings):
    settings.silence.mic_check = 0.0
    events = []
    timers = make_timers(make_call(), settings, events)
    timers.on_agent_listening()
    await asyncio.sleep(0.01)
    assert events == [("no_sound", True), ("mic_check",)]
    await timers.on_user_started_speaking()
    assert events[-1] == ("no_sound", False) and timers._quiet_steps == 0


@pytest.mark.asyncio
async def test_twenty_minutes_is_a_nudge_not_a_cut_off(settings):
    settings.call.wrap_up_after_seconds = 0
    call, events = make_call(), []
    timers = make_timers(call, settings, events)
    timers.start_call_clock()
    await asyncio.sleep(1.1)
    assert call.wrap_up_due and events == [] and not call.ended
    timers.cancel_all()


@pytest.mark.asyncio
async def test_nothing_is_whispered_to_them_except_one_nudge(rig):
    memory = []

    async def remember(ctx):
        memory.append([i.text_content for i in ctx.items if i.role == "system"])

    rig.agent.update_chat_ctx = remember

    async def player_says(text):
        ctx = ChatContext.empty()
        await rig.agent.on_user_turn_completed(ctx, SimpleNamespace(text_content=text))
        rig.call.turns[-1].segments.append(ReplySegment(generated="Hmm."))
        rig.call.add_heard_reply("Hmm.")
        return [i.text_content for i in ctx.items]

    assert await player_says("Hi, how are you?") == []
    assert await player_says("I want 20%") == []
    rig.call.wrap_up_due = True
    assert await player_says("One more thing") == [prompt("wrap_up_nudge")]
    assert await player_says("And another") == []
    assert memory == [[prompt("wrap_up_nudge")]]
    await drain(rig.agent)


# -- the greeting -----------------------------------------------------------


def fake_llm(answer, seen=None):
    async def collect():
        if isinstance(answer, float):
            await asyncio.sleep(answer)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(text=str(answer))

    def chat(chat_ctx):
        if seen is not None:
            seen.extend(i.text_content for i in chat_ctx.items)
        return SimpleNamespace(collect=collect)

    return SimpleNamespace(chat=chat)


@pytest.mark.asyncio
async def test_they_write_their_own_hello(rig, monkeypatch):
    seen = []
    rig.agent.session.llm = fake_llm('1. "Hi Priya! How are you?"\n', seen)
    assert await rig.agent._write_greeting() == "Hi Priya! How are you?"
    assert "You are Meera" in seen[0] and "Your phone is ringing" in seen[1]
    monkeypatch.setattr(agent_main, "GREETING_WAIT_S", 0.01)
    for bad in (5.0, RuntimeError("down"), ""):
        rig.agent.session.llm = fake_llm(bad)
        assert await rig.agent._write_greeting() == "Hello?"


@pytest.mark.asyncio
async def test_the_phone_rings_until_the_hello_is_ready(rig, monkeypatch):
    async def ready(_room):
        return True

    async def say(line, allow_interruptions=True):
        rig.sent.append(("said", line))

    monkeypatch.setattr(agent_main, "wait_for_player_audio", ready)
    rig.agent.session.llm = fake_llm("Hey, Priya.")
    rig.agent.session.say = say
    rig.agent.voice = SimpleNamespace(speaker="x", lang="en-IN")
    await rig.agent.on_enter()
    assert [m for m, _ in rig.sent] == ["call_started", "said"] and rig.sent[1][1] == "Hey, Priya."


# -- listening and speaking -------------------------------------------------


def test_voice_follows_the_main_language():
    for text in ("ठीक है।", "Package तो ठीक है बेटा।", "Monday को meeting में बात करते हैं।"):
        assert mostly_hindi(text), text
    for text in ("अच्छा, tell me about it.", "Okay beta.", "20%", "अरे, this week is mad for everyone."):
        assert not mostly_hindi(text), text


@pytest.mark.asyncio
async def test_a_short_first_word_does_not_pick_the_language():
    async def chunks():
        for c in ("अच्छा? ", "Tell me ", "what happened."):
            yield c

    first, _ = await hold_first_sentence(chunks())
    assert not mostly_hindi(first)


def test_turn_taking(settings, monkeypatch):
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "k")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "s")
    smart = build_turn_taking(settings)
    assert smart["turn_handling"]["turn_detection"].model == "turn-detector-v1" and smart["vad"] is not None
    settings.turns.smart_end_of_turn = False
    assert smart["turn_handling"]["preemptive_generation"]["enabled"]
    plain = build_turn_taking(settings)
    assert plain["turn_handling"]["turn_detection"] == "stt" and plain["vad"] is None


# -- config and text --------------------------------------------------------


def test_they_answer_in_the_language_being_spoken_now():
    text = build_character_system_prompt(make_call("rajesh").sheet, PlayerProfile("Dhairya", "man"))
    assert "stay there" not in text
    assert "When they come back to English, come back too" in text


def test_english_letters_only():
    assert not has_devanagari(fallback_romanize("आपको मेरी चिंता हो रही है ना?"))
    assert clean_roman_text("paapa paid Rs. 47,000") == "Papa paid ₹47,000"


# -- the mic log ------------------------------------------------------------


@pytest.mark.asyncio
async def test_mic_log_explains_silence_without_what_was_said():
    noted, on_session, on_room, rpc = [], {}, {}, {}

    def listen(store):
        return lambda name: lambda fn: store.setdefault(name, fn)

    session = SimpleNamespace(on=listen(on_session), input=SimpleNamespace(audio_enabled=True))
    room = SimpleNamespace(on=listen(on_room), local_participant=SimpleNamespace(register_rpc_method=listen(rpc)))
    late = []
    log_mic(
        session,
        room,
        SimpleNamespace(mic=lambda name, detail="", data=None, ago_s=0.0: noted.append((name, detail))),
        on_note=lambda: late.append(1),
    )

    on_session["user_state_changed"](SimpleNamespace(old_state="listening", new_state="speaking"))
    on_session["user_state_changed"](SimpleNamespace(old_state="speaking", new_state="listening"))
    on_session["user_transcription_timeout"](SimpleNamespace(speech_duration=1.24))
    await rpc["mic_note"](SimpleNamespace(payload='{"name": "page_hidden"}'))
    await rpc["mic_note"](SimpleNamespace(payload='{"name": "NOT a note", "detail": "x"}'))
    await rpc["mic_note"](SimpleNamespace(payload="broken"))
    on_room["participant_disconnected"](None)
    session.input.audio_enabled = False  # the call is over, so leaving is normal
    on_room["participant_disconnected"](None)
    assert noted == [
        ("speech_start", ""),
        ("speech_end", "0.0s"),
        ("no_words", "1.2s of speech, nothing recognised"),
        ("browser:page_hidden", ""),
        ("connection_lost", ""),
    ]
    assert len(late) == 1


@pytest.mark.asyncio
async def test_what_the_phone_reports_is_saved_with_the_call(rig, tmp_path):
    rpc, room = {}, SimpleNamespace(on=lambda _name: lambda fn: fn)
    room.local_participant = SimpleNamespace(register_rpc_method=lambda name: lambda fn: rpc.setdefault(name, fn))
    tracer = rig.agent.tracer  # DEV_TRACE is off, like on the server
    rig.call.voice, rig.call.log = "ratan", tracer.log
    log_mic(SimpleNamespace(on=room.on), room, tracer, on_note=rig.agent.save_late_note)

    async def note(**body):
        await rpc["mic_note"](SimpleNamespace(payload=json.dumps(body)))

    await note(name="call_tapped", agoMs=4000, data={"idle_s": 50})
    assert rig.store.read_record(SID) is None  # nothing to add to yet
    rig.call.test_outcome = "too_little"
    await rig.agent.finish_call("player_ended")
    await note(
        name="sound_check",
        detail="end",
        agoMs="soon",
        data={"playing": True, "level": 0.1, "mic": "x" * 500, "NOT ok": 1, "nested": {"a": 1}, "bad": float("nan")},
    )
    inside = rig.store.read_record(SID)["internal"]
    assert (inside["voice"], inside["face_id"]) == ("ratan", "meera")
    first, last = inside["log"][0], inside["log"][-1]
    assert first["name"] == "browser:call_tapped" and first["at"] < last["at"]
    assert last["data"] == {"playing": True, "level": 0.1, "mic": "x" * 160}
    assert "sound_check" not in json.dumps(rig.store.read_public(SID))


# -- trace and inspector ----------------------------------------------------


def test_trace_reaches_the_inspector_but_never_the_public_store(tmp_path, settings):
    buf = StringIO()
    tracer = DevTracer(SID, tmp_path, enabled=True, console=Console(file=buf, force_terminal=False, width=200))
    call = make_call()
    turn = exchange(call, "I want 20% [really]", "Maybe next quarter.")
    call.result_payload = {"outcome": "partial", "color": "amber", "headline": "Meera said later."}
    call.outcome = "partial"
    tracer.call_start(call, settings, speaker="voice", connect_wait_ms=100)
    tracer.stt(1, turn.user_raw, 3.2)
    tracer.llm_reply(1, turn.npc_raw, 700)
    tracer.tts_speak(1, "voice", 1400)
    tracer.mic("no_words", "1.2s")
    tracer.call_end(call, "player_ended", 3000)
    tracer.debrief(5000, "debrief_failed", 2, "{}", "", None)
    tracer.creator_done("complete", {"character": {"name": "Neha", "sealedSheet": "secret"}}, 10)
    out = buf.getvalue()
    for marker in ("CALL STARTED", "[STT]", "[really]", "[LLM]", "[TTS]", "[MIC]", "DEBRIEF", "CALL ENDED"):
        assert marker in out, marker
    assert "secret" not in out
    assert route_public_get(SessionStore(tmp_path), f"/sessions/{SID}.events.jsonl")[0] == 400
    assert list_sessions(tmp_path)[0]["session_id"] == SID
    status, _, body = route_inspector_api(tmp_path, f"/api/sessions/{SID}")
    assert status == 200 and len(json.loads(body)["events"]) == 8


def test_trace_off_writes_nothing(tmp_path, settings):
    DevTracer(SID, tmp_path, enabled=False).stt(1, "hello")
    assert not list(tmp_path.iterdir())


def test_livekits_id_is_saved_but_never_sent_to_the_browser(settings, tmp_path):
    store, call = SessionStore(tmp_path), make_call()
    call.livekit_session_id = "RM_abc"
    store.save(call, settings)
    assert store.read_record(SID)["internal"]["livekit_session_id"] == "RM_abc"
    assert "RM_abc" not in json.dumps(store.read_public(SID))
