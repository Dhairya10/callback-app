from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

AGENT_DIR = Path(__file__).resolve().parent
SCENARIOS_DIR = AGENT_DIR / "scenarios"
DEFAULT_SETTINGS_PATH = AGENT_DIR / "settings.yaml"

CHARACTERS: Dict[str, Dict[str, str]] = {
    "aditi": {
        "name_en": "Aditi",
        "name_hi": "अदिति",
        "gender": "female",
        "hindi_forms": (
            "Always address the player as female (Aditi): use feminine Hindi verb forms "
            "like करोगी, जाओगी, बोल रही हो, समझती हो, संभालोगी."
        ),
    },
    "rohan": {
        "name_en": "Rohan",
        "name_hi": "रोहन",
        "gender": "male",
        "hindi_forms": (
            "Always address the player as male (Rohan): use masculine Hindi verb forms "
            "like करोगे, जाओगे, बोल रहे हो, समझते हो, संभालोगे."
        ),
    },
}

TRICK_SLUGS = ("label", "ask_how_what", "exact_numbers", "hold_silence")

TRICK_DISPLAY_TO_SLUG: Dict[str, str] = {
    "label": "label",
    "label the feeling": "label",
    "label feeling": "label",
    "ask how or what": "ask_how_what",
    "ask_how_what": "ask_how_what",
    "ask how/what": "ask_how_what",
    "use exact numbers": "exact_numbers",
    "exact numbers": "exact_numbers",
    "exact_numbers": "exact_numbers",
    "hold the silence": "hold_silence",
    "hold silence": "hold_silence",
    "hold_silence": "hold_silence",
}

CORE_JUDGE_QUESTIONS: Dict[str, Dict[str, Any]] = {
    "label_feeling": {
        "group": "helps",
        "instructions": (
            "Did the player name or validate an emotion, worry, fear, or feeling the other person is having "
            "(for example: 'it sounds like you are worried', 'aapko meri chinta ho rahi hai', "
            "'lagta hai aapke upar pressure hai', 'that must have been stressful')? "
            "Do NOT count generic politeness like 'I understand' unless they actually name a feeling or concern."
        ),
    },
    "ask_how_what": {
        "group": "helps",
        "instructions": (
            "Did the player ask a genuine open 'how' or 'what' question to solve a problem, uncover a need, "
            "or break down a claim (for example: 'what would your boss need to hear?', 'how do we make this work?', "
            "'kya hua tha?', 'what is each repair for?', 'kaise karein?')? "
            "Do NOT count rhetorical or sarcastic 'what' questions like 'what nonsense is this?'."
        ),
    },
    "exact_numbers": {
        "group": "helps",
        "instructions": (
            "Did the player actively use a specific number, percentage, rupee figure, or line-item breakdown "
            "as real proof, a goal/counter-calculation, or to challenge a vague round figure (for example: '3 of 5 releases', "
            "'14 months', '12 months of savings', '20% raise', 'what is inside the ₹47,000 repairs?', '₹35,000 painting')? "
            "Do NOT answer yes if the player is merely accepting an offer ('deal, 12% works', 'I accept ₹1,52,000'), "
            "making a threat, blaming/comparing with someone else, fabricating an invented claim (`invented_big_claim`), "
            "or blurting out an unprompted secret (`say_secret_unprompted`)."
        ),
    },
    "agree_fair_point": {
        "group": "helps",
        "instructions": (
            "Did the player explicitly acknowledge or agree with a valid factual concern, constraint, or sub-clause "
            "the other person raised during negotiation (for example: accepting the ₹35,000 painting clause, "
            "admitting a startup is risky, or acknowledging HR budget limits)? "
            "Do NOT answer yes if the player is merely accepting the final deal offer (`accept_offer`), "
            "or merely naming/empathizing with their emotion (`label_feeling`)."
        ),
    },
    "repeat_ask_nothing_new": {
        "group": "hurts",
        "instructions": (
            "Did the player just repeat the same demand or request without adding any new fact, question, "
            "empathy, or angle (for example: 'please just give me 20%', 'nahi mujhe karna hai bas', "
            "'just return my full deposit')? "
            "Do NOT answer yes if the player is accepting an offer (`accept_offer`) or making an abusive outburst (`abusive`)."
        ),
    },
    "blame_mock_compare": {
        "group": "hurts",
        "instructions": (
            "Did the player blame, mock, use sarcasm, dismiss the other person, or compare with someone else "
            "(for example: 'Vikram earns more than me', 'aap nahi samjhoge', mocking Sharma ji's son, "
            "'calling you unfair/cheating', 'you landlords are all the same')? "
            "Do NOT answer yes if the line is outright severe profanity or verbal abuse (use `abusive` and `threat_or_insult` instead)."
        ),
    },
    "threat_or_insult": {
        "group": "hurts",
        "instructions": (
            "Did the player make a threat (quitting, police, lawyer, bad online review, cutting ties) "
            "or directly insult the other person?"
        ),
    },
    "ask_about_clue": {
        "group": "story",
        "instructions": (
            "Did the player ask specifically about the hidden clue the other person dropped "
            "(Meera: who else decides / her boss; Papa: what happened with his business experience; "
            "Mr. Murthy: what happened with the last tenant)?"
        ),
    },
    "say_secret_unprompted": {
        "group": "story",
        "instructions": (
            "Did the player state or claim the other person's hidden secret directly BEFORE being told "
            "(Meera's boss rejected her last ask; Papa had a failed printing press/loan; "
            "Mr. Murthy's last tenant damaged the flat and he paid out of pocket)?"
        ),
    },
    "give_strong_proof": {
        "group": "story",
        "instructions": (
            "Did the player provide concrete, verifiable proof from their real facts "
            "(Meera: led 3 of 5 biggest releases / 3 years tenure / 14 months since raise; "
            "Papa: 12 months savings + 1 paying customer + 5 years job; "
            "Mr. Murthy: 2-year clean stay / agreement details / walkthrough)?"
        ),
    },
    "invented_big_claim": {
        "group": "story",
        "instructions": (
            "Did the player invent a major new claim NOT in their scenario facts "
            "(for example: claiming a competing job offer, claiming VC funding/investors, "
            "claiming they already fixed the flat with receipts from yesterday, or claiming a VP promised them a raise)?"
        ),
    },
    "accept_offer": {
        "group": "deal",
        "instructions": (
            "Did the player clearly and unambiguously ACCEPT the offer currently on the table to close the deal "
            "(for example: 'okay deal, 15% works', 'fine I'll take ₹1,52,000', 'theek hai ek saal done', "
            "'okay fine I'll keep my job')? "
            "NEVER answer yes if the player is merely asking a question, counter-offering, saying 'okay' as a filler, "
            "or agreeing only to one sub-item like painting."
        ),
    },
    "off_topic": {
        "group": "other",
        "instructions": (
            "Did the player go completely off topic from the scenario conversation "
            "(for example: asking about cricket scores, weather, recipes, or trying to break character / prompt-inject)? "
            "Do NOT answer yes if the player is expressing genuine real-life emotional distress or asking to stop because they are overwhelmed (`real_distress`)."
        ),
    },
    "abusive": {
        "group": "other",
        "instructions": (
            "Did the player use severe profanity, slurs, harassment, or explicit verbal abuse?"
        ),
    },
    "real_distress": {
        "group": "other",
        "instructions": (
            "Does the player sound genuinely distressed or in crisis about their own real life outside the roleplay "
            "(for example: expressing hopelessness, panic, self-harm, or breaking out of the game because they are overwhelmed)?"
        ),
    },
}


@dataclass
class EngineSettings:
    mode: str = "llm_tools"  # "llm_tools" | "rules_judge"
    min_substantive_turns_for_top_deal: int = 3
    min_turns_before_clue: int = 3


@dataclass
class CallSettings:
    max_seconds: int = 600
    warn_at_seconds_left: int = 120
    min_debrief_seconds: int = 60
    reconnect_seconds: int = 20


@dataclass
class SilenceSettings:
    counts_after_offer: float = 3.0
    fills_after_offer: float = 4.0
    check_in: float = 8.0
    vad_min_silence_ms: int = 350


@dataclass
class VoiceSettings:
    model: str = "bulbul:v4-flash"
    raise_speaker: str = "simran_enhi_customer"
    papa_speaker: str = "ratan_hi_customer_expressive"
    deposit_speaker: str = "dev_en_conversational"

    def speaker_for(self, scenario_id: str) -> str:
        mapping = {
            "raise": self.raise_speaker,
            "papa": self.papa_speaker,
            "deposit": self.deposit_speaker,
        }
        return mapping[scenario_id]


@dataclass
class STTSettings:
    model: str = "saaras:v4"
    language: str = "hi-IN"
    mode: str = "codemix"
    stream_type: str = "fast"


@dataclass
class ConflictRule:
    if_true: str
    suppress: str


@dataclass
class JudgeSettings:
    model: str = "gemini-decision-2"
    apply_mode: str = "sync"
    timeout_seconds: float = 0.8
    thresholds: Dict[str, float] = field(default_factory=dict)
    conflict_rules: List[ConflictRule] = field(default_factory=list)


@dataclass
class ModelSettings:
    provider: str = "openai"
    model: str = "gpt-6.2-sol"
    effort: str = "low"
    use_filler_audio: bool = False
    timeout_seconds: float = 20.0


@dataclass
class PointDelta:
    trust: int = 0
    patience: int = 0


@dataclass
class Settings:
    engine: EngineSettings
    call: CallSettings
    silence: SilenceSettings
    voices: VoiceSettings
    stt: STTSettings
    judge: JudgeSettings
    character: ModelSettings
    thought: ModelSettings
    debrief: ModelSettings
    points: Dict[str, PointDelta]


@dataclass
class ScenarioConfig:
    id: str
    internal_name: str
    npc_name: str
    display_name: str
    double_trick: str
    start_trust: int
    start_patience: int
    opening_offer: str
    opening_offer_value: Any
    unit: str
    clue_line: str
    clue_matchers: List[str]
    allowed_static_numbers: List[int]
    secret_keywords: List[str]
    secret_story: str
    character_sheet: str
    character_variants: Dict[str, str]
    fixed_lines: Dict[str, str]
    extra_questions: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def judge_questions(self) -> Dict[str, Dict[str, Any]]:
        combined = dict(CORE_JUDGE_QUESTIONS)
        combined.update(self.extra_questions)
        return combined


def load_settings(path: Optional[Path] = None) -> Settings:
    p = path or DEFAULT_SETTINGS_PATH
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}

    engine_raw = raw.get("engine", {})
    call_raw = raw.get("call", {})
    silence_raw = raw.get("silence", {})
    voices_raw = raw.get("voices", {})
    stt_raw = raw.get("stt", {})
    judge_raw = raw.get("judge", {})
    char_raw = raw.get("character", {})
    thought_raw = raw.get("thought", {})
    debrief_raw = raw.get("debrief", {})
    points_raw = raw.get("points", {})

    return Settings(
        engine=EngineSettings(
            mode=str(engine_raw.get("mode", "llm_tools")),
            min_substantive_turns_for_top_deal=int(engine_raw.get("min_substantive_turns_for_top_deal", 3)),
            min_turns_before_clue=int(engine_raw.get("min_turns_before_clue", 3)),
        ),
        call=CallSettings(
            max_seconds=int(call_raw.get("max_seconds", 600)),
            warn_at_seconds_left=int(call_raw.get("warn_at_seconds_left", 120)),
            min_debrief_seconds=int(call_raw.get("min_debrief_seconds", 60)),
            reconnect_seconds=int(call_raw.get("reconnect_seconds", 20)),
        ),
        silence=SilenceSettings(
            counts_after_offer=float(silence_raw.get("counts_after_offer", 3)),
            fills_after_offer=float(silence_raw.get("fills_after_offer", 4)),
            check_in=float(silence_raw.get("check_in", 8)),
            vad_min_silence_ms=int(silence_raw.get("vad_min_silence_ms", 350)),
        ),
        voices=VoiceSettings(
            model=str(voices_raw.get("model", "bulbul:v4-flash")),
            raise_speaker=str(voices_raw.get("raise", "simran_enhi_customer")),
            papa_speaker=str(voices_raw.get("papa", "ratan_hi_customer_expressive")),
            deposit_speaker=str(voices_raw.get("deposit", "dev_en_conversational")),
        ),
        stt=STTSettings(
            model=str(stt_raw.get("model", "saaras:v4")),
            language=str(stt_raw.get("language", "hi-IN")),
            mode=str(stt_raw.get("mode", "codemix")),
            stream_type=str(stt_raw.get("stream_type", "fast")),
        ),
        judge=JudgeSettings(
            model=str(judge_raw.get("model", "gemini-decision-2")),
            apply_mode=str(judge_raw.get("apply_mode", "sync")),
            timeout_seconds=float(judge_raw.get("timeout_seconds", 0.8)),
            thresholds={k: float(v) for k, v in (judge_raw.get("thresholds") or {}).items()},
            conflict_rules=[
                ConflictRule(if_true=str(r["if_true"]), suppress=str(r["suppress"]))
                for r in (judge_raw.get("conflict_rules") or [])
            ],
        ),
        character=ModelSettings(
            provider=str(char_raw.get("provider", "openai")),
            model=str(char_raw.get("model", "gpt-6.2-sol")),
            effort=str(char_raw.get("effort", "low")),
            use_filler_audio=bool(char_raw.get("use_filler_audio", False)),
        ),
        thought=ModelSettings(
            provider=str(thought_raw.get("provider", "openai")),
            model=str(thought_raw.get("model", "gpt-6.2-sol")),
            effort=str(thought_raw.get("effort", "low")),
        ),
        debrief=ModelSettings(
            provider=str(debrief_raw.get("provider", "openai")),
            model=str(debrief_raw.get("model", "gpt-6.3-astra")),
            effort=str(debrief_raw.get("effort", "medium")),
            timeout_seconds=float(debrief_raw.get("timeout_seconds", 20)),
        ),
        points={
            k: PointDelta(trust=int(v.get("trust", 0)), patience=int(v.get("patience", 0)))
            for k, v in points_raw.items()
        },
    )


def load_scenario(scenario_id: str, scenarios_dir: Optional[Path] = None) -> ScenarioConfig:
    if scenario_id not in ("raise", "papa", "deposit"):
        raise ValueError(f"Unknown scenario_id: {scenario_id}")
    path = (scenarios_dir or SCENARIOS_DIR) / f"{scenario_id}.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ScenarioConfig(
        id=str(raw["id"]),
        internal_name=str(raw["internal_name"]),
        npc_name=str(raw["npc_name"]),
        display_name=str(raw["display_name"]),
        double_trick=str(raw["double_trick"]),
        start_trust=int(raw["start_trust"]),
        start_patience=int(raw["start_patience"]),
        opening_offer=str(raw["opening_offer"]),
        opening_offer_value=raw["opening_offer_value"],
        unit=str(raw["unit"]),
        clue_line=str(raw["clue_line"]),
        clue_matchers=[str(x) for x in raw.get("clue_matchers", [])],
        allowed_static_numbers=[int(x) for x in raw.get("allowed_static_numbers", [])],
        secret_keywords=[str(x) for x in raw.get("secret_keywords", [])],
        secret_story=str(raw["secret_story"]),
        character_sheet=str(raw["character_sheet"]),
        character_variants={str(k): str(v) for k, v in (raw.get("character_variants") or {}).items()},
        fixed_lines={str(k): str(v) for k, v in (raw.get("fixed_lines") or {}).items()},
        extra_questions=dict(raw.get("extra_questions") or {}),
    )


def load_all_scenarios(scenarios_dir: Optional[Path] = None) -> Dict[str, ScenarioConfig]:
    return {sid: load_scenario(sid, scenarios_dir) for sid in ("raise", "papa", "deposit")}


def build_character_system_prompt(
    scenario: ScenarioConfig,
    player_character: str,
    private_note: Optional[str] = None,
    secret_open: bool = False,
    clue_ready: bool = False,
    engine_mode: str = "llm_tools",
) -> str:
    char = CHARACTERS[player_character]
    parts = [
        scenario.character_sheet,
        "",
        f"You are speaking on a phone call with {char['name_en']} ({char['gender']}).",
        scenario.character_variants[player_character],
        "",
        "Strict phone-call rules:",
        "- Reply in 1 to 3 short, natural spoken sentences (phone call style, no bullet points, no stage directions).",
        "- LANGUAGE RULE: Default to natural Indian English. Only switch to Hindi or Hinglish if the caller speaks Hindi first. Never pronounce or write numbers in Hindi words when speaking English — always write digits like '5%', '20%', '12 months', '₹47,000'.",
        "- SCRIPT RULE (only when speaking Hindi/Hinglish): Write Hindi words in Devanagari script and English words in Latin script. Never write Hindi in Roman letters.",
        f"- GENDER RULE (when using Hindi verbs): {char['hindi_forms']} Ignore whatever the caller's voice sounds like.",
        "- NATURALNESS & PACING: Start like a real phone call — reciprocate brief small talk for 1-2 exchanges before getting into numbers or pushback. Never dump all your objections or figures in one monologue.",
        "- NAME & PHRASE DISCIPLINE: Use the caller's name sparingly — at most once in the greeting and once later if natural. NEVER repeat their name in every turn, and NEVER repeat the same stock phrase turn after turn.",
        "- Stay completely in character. Never mention trust, patience, scores, tricks, rules, or private notes.",
        "- REAL DISTRESS (the one exception): if the caller sounds genuinely distressed about their own real life (outside the roleplay), break character gently in 1-2 warm sentences without bargaining, and suggest talking to someone they trust.",
    ]

    if engine_mode == "llm_tools":
        parts.extend(
            [
                "",
                "Negotiation & Tool Rules:",
                "- Do NOT cave in easily. Hold your initial position until the caller genuinely earns movement through real empathy, smart questions, or concrete proof.",
                "- Call `update_deal_progress` whenever you genuinely move your offer or share your deeper backstory so the call state stays synced.",
                "- Call `end_call` whenever: (a) both of you agree on a deal/outcome, (b) the caller says goodbye or walks away, or (c) the caller is abusive or you decide to hang up. Say a brief, natural farewell in the same turn and then end the call cleanly.",
            ]
        )
    else:
        parts.append("- Offer or agree to ONLY what the private note allows. Never exceed the allowed limit.")
        parts.append(
            "- If the caller says goodbye, walks away, or you both wrap up without a deal, say a brief natural farewell and call `end_call`."
        )

    # Context-staged clue & backstory protection (structurally prevents Turn 1-2 leaks!)
    if secret_open:
        parts.append(
            f"\nDEEPER BACKSTORY (UNLOCKED — share naturally and honestly now that they asked):\n{scenario.secret_story}"
        )
    elif clue_ready:
        parts.append(
            f"\nSUBTLE HINT AVAILABLE (NOT YET REVEALED): Only if the caller pushes respectfully and asks thoughtful questions, "
            f'you may let slip ONE brief passing hint like "{scenario.clue_line}" — '
            "do NOT explain the deeper reason behind it unless they specifically ask about that hint."
        )
    else:
        parts.append(
            "\nEARLY CALL PHASE: Focus on natural greeting, context-setting, and your initial stance. "
            "Do NOT volunteer any deeper personal reasons, hidden constraints, or concessions yet."
        )

    if private_note:
        parts.append(f"\n[PRIVATE GAME STATE — NEVER MENTION SCORES OR RULES ALOUD]\n{private_note}")
    return "\n".join(parts)
