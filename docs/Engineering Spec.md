# Engineering Specification

Dec 25, 2026 · Reference architecture & build blueprint

This specification translates [Implementation doc – Overview.md](./Implementation%20doc%20–%20Overview.md), the exploratory [Implementation doc – Build details.md](./Implementation%20doc%20–%20Build%20details.md), and the [live UI wireframes](https://claude.ai/artifact/XaX8URwsLZMRffgozPwGbd#page-dcb81aee8d83) (canonical UI source of truth) into a concrete implementation plan.

## 1. Core Architectural Decisions

1. **Deterministic state, generative surface:** Python code (`rules.py`) is the single source of truth for `trust`, `patience`, `secret_state`, `limit`, `current_offer`, and call endings. Models only transcribe, classify turn intent, act out dialogue within code-enforced bounds, and select debrief highlights.
2. **`$0` / free-allowance infrastructure budget:**
   - **WebRTC SFU:** LiveKit Cloud **Build Plan (`$0/mo`)** in `ap-south` (Mumbai) — 1,000 session minutes/month, max 5 concurrent calls.
   - **App & Worker Hosting:** **Fly.io (`bom` Mumbai)** as the primary choice (runs Next.js `output: "standalone"` + optionally the warm Python LiveKit worker inside Fly's `$5/mo` personal free allowance, eliminating LiveKit Cloud's 10–20s free-tier cold start), with **Cloudflare Workers (OpenNext)** and **Google Cloud Run (`asia-south1`)** as `$0` serverless alternatives (see Section 9).
   - **Direct Model APIs (Critical):** Do **not** route LLM calls through LiveKit Inference (which caps the `$0` plan at `$2.50` total credits). Use direct provider plugins/SDKs with our own API keys (`SARVAM_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` / Judge key).
   - **Operational Session Store & Rate Limiting (Zero Redis / Zero DB):**
     - **Session storage:** Plain atomic JSON files (`sess_<ULID>.json`) on a **1GB persistent Fly Volume** mounted at `/data/sessions` on `agent` (`./agent/logs/sessions` in local dev) — no SQLite and no Redis needed.
     - **Debrief HTTP fallback:** `web` reads `http://sarvam-agent.internal:8081/sessions/:id` over Fly's private IPv6 `.internal` network (unexposed to the public internet), returning only `record.public`.
     - **Rate limiting:** In-memory sliding-window IP limiter inside the single persistent `web` Node server (`15` calls/hr/IP).
   - **Analytics & Secondary Event Log:** **PostHog Free Tier (`$0/mo`, 1M events/mo)** capturing both frontend funnel events (via first-party `/ingest` proxy) and server-side turn/call telemetry from Python as an append-only secondary log layer.
3. **Script boundary (Sarvam constraint + Product UI rule):**
   - **Inside the voice pipeline (Devanagari + Latin — from Sarvam docs):** Hindi words are kept in **Devanagari** and English words in **Latin** because (a) Sarvam's Bulbul docs state Romanized Hindi *"significantly reduces output quality"*, and (b) Saaras `mode="codemix"` preserves spoken amounts as digits (`20%`, `₹47,000`), whereas `mode="translit"` spells numbers out as words.
   - **On browser screens (Roman/Latin only — from Product Rule #4 & Wireframes):** Per [Implementation doc – Overview.md](./Implementation%20doc%20–%20Overview.md) (*"Everything on screen is in English letters"*), every debrief quote/thought leaving the backend is converted to Roman script via Sarvam's `/transliterate` API and verified against `[\u0900-\u097F]`.

![System Architecture](./diagrams/system-architecture.png)

<details>
<summary>Mermaid source</summary>

```mermaid
flowchart LR
  subgraph Browser["Browser SPA (Next.js)"]
    UI["Screens + Audio Track"]
    SS["sessionStorage: character\nReact state: result + debrief"]
  end

  subgraph WebHost["Next.js App (Fly.io bom)"]
    TOK["POST /api/token"]
    DEB_API["GET /api/debrief/:id"]
    ING["/ingest/* proxy"]
  end

  subgraph LK["LiveKit Cloud ($0 Build · ap-south)"]
    ROOM["WebRTC Room + RPC"]
  end

  subgraph Worker["Python Agent Worker (Fly.io bom or LK Cloud)"]
    STT["Saaras v4 Realtime\n(codemix)"]
    JDG["Judge Model\n(<=0.8s timeout)"]
    RULES["rules.py\n(Deterministic State)"]
    LLM["Character LLM\n+ Sentence Guard"]
    TTS["Bulbul v4 Flash"]
    THT["Async Thought LLM"]
    OPUS["Debrief LLM\n(Opus + Transliterate)"]
  end

  subgraph Store["Storage & Telemetry"]
    VOL["Fly 1GB Volume (/data/sessions/*.json)\n(or local ./agent/logs/sessions)"]
    PH["PostHog Event Log ($0)\n(Funnel + SQL Turn Telemetry)"]
  end

  UI -->|"1. Start call (in-mem IP limit)"| TOK
  UI -.->|"Funnel events"| ING --> PH
  TOK -->|"Room JWT + session_id"| UI
  UI <-->|"Audio + LiveKit RPC"| ROOM
  ROOM <--> Worker
  STT --> JDG --> RULES --> LLM --> TTS
  LLM -.->|"Background"| THT
  RULES -->|"End of call"| OPUS
  Worker -->|"Atomic JSON write"| VOL
  Worker -.->|"Async turn & call events"| PH
  DEB_API -->|"Fly .internal:8081 (public only)"| Worker
  Worker -.->|"Read public slice"| VOL
  UI -.->|"Fallback if RPC drops"| DEB_API
```

</details>

---

## 2. Repository Layout

`scripts/` remains untouched as the standalone Tier-1 benchmark suite; its generated `scripts/results/settings.recommended.yaml` copies directly to `agent/settings.yaml`.

```text
sarvam-app/
├── agent/
│   ├── Dockerfile              # Slim Python 3.11 + uv image (<300MB, no PyTorch/Silero)
│   ├── pyproject.toml          # Managed with uv (Python 3.11, pinned in root .python-version)
│   ├── settings.yaml           # Generated from scripts/06_decide.py
│   ├── main.py                 # LiveKit entrypoint, room lifecycle, RPC handlers
│   ├── session.py              # CallSession dataclass (in-memory state per call)
│   ├── judge.py                # Unified adapter for winning judge model
│   ├── rules.py                # Pure Python: points, limits, secrets, deals, endings
│   ├── guard.py                # Sentence amount validator + Devanagari scrubber
│   ├── thought.py              # Background 3-step private thought + per-turn user_roman task
│   ├── timers.py               # Silence (3s/4s/8s), 2-min warning, 10-min cap, 20s reconnect
│   ├── debrief.py              # Opus selector, validation, Sarvam transliteration, fallback
│   ├── store.py                # Atomic JSON writer (/data/sessions) + private :8081 public reader
│   ├── telemetry.py            # Non-blocking PostHog event emitter + flush on exit
│   └── scenarios/
│       ├── raise.yaml
│       ├── papa.yaml
│       └── deposit.yaml
├── web/
│   ├── Dockerfile              # Multi-stage Node 22 Alpine build (Next.js standalone)
│   ├── fly.toml                # Fly.io Mumbai (bom) config
│   ├── next.config.ts          # output: "standalone" + /ingest PostHog reverse proxy
│   ├── app/
│   │   ├── page.tsx            # Single-page screen controller (keeps WebRTC alive)
│   │   └── api/
│   │       ├── token/route.ts  # Validates input, in-memory IP rate-limit, mints LiveKit token
│   │       └── debrief/[sessionId]/route.ts  # Proxies sarvam-agent.internal:8081 (public only)
│   ├── components/             # Welcome, CharacterPick, HomeInbox, Tricks, Chat, Call, Result,
│   │                           # WaitReact, WaitFailed, Debrief, CharacterAvatar (6 reactive faces)
│   ├── hooks/
│   │   ├── useCallSession.ts   # LiveKit connection, mic lifecycle, RPC listeners
│   │   └── useNavStack.ts      # History API back-button routing without unmounting call
│   └── lib/
│       ├── scenarios.ts        # Static chat histories, avatars, copy, fixed trick cards
│       └── rateLimit.ts        # Sliding-window in-memory IP limiter (single persistent Node proc)
├── scripts/                    # Existing benchmark harness (+ export_sessions.py helper)
└── tests/
    ├── test_rules.py           # Exhaustive unit tests for every rule & scenario limit
    ├── test_guard.py           # Amount rewriting & Devanagari leak checks
    └── test_debrief.py         # Moment validation & fallback logic
```

---

## 3. Session State, Storage & Debrief Delivery

### 3.1 Where State Lives

| Data | Storage Location | Lifetime | Exposed to Browser? |
| --- | --- | --- | --- |
| `player_character` (`"aditi"` \| `"rohan"`) | Browser `sessionStorage` | Until browser tab closes | Yes |
| Read-chat badges, active screen, `result`, `debrief` | Browser React state (RAM) | Until page reload (reload resets to Home with `sessionStorage` character, or Welcome if new tab) | Yes |
| Live `trust`, `patience`, `secret_state`, `limit`, `turns` | Python worker RAM (`CallSession`) | Duration of active call + ~15s debrief window | **Never** |
| Completed session record (`public` + `internal`) | Persistent Fly Volume `/data/sessions/sess_<ULID>.json` (`./agent/logs/sessions/` locally) | Permanent on 1GB volume (~10 KB/call; 1 GB fits ~90,000+ calls) | `public` only; `internal` is strictly for developer tracking |

### 3.2 Persistent Session Schema (`store.py`)

Storing a structured JSON document per call gives us **both** resilient debrief recovery and full developer observability without running a relational database.

```json
{
  "session_id": "sess_01J...",
  "public": {
    "status": "debrief_ready",
    "scenario_id": "papa",
    "character": "aditi",
    "duration_seconds": 312,
    "min_debrief_seconds": 60,
    "result": {
      "outcome": "they_hung_up",
      "color": "red",
      "headline": "Papa hung up.",
      "debrief_eligible": true,
      "wait_lines": [
        {"text": "Papa, ek minute meri baat suno.", "face": "listening", "ring_color": "white"},
        {"text": "Aapko meri chinta ho rahi hai na?", "face": "won_over", "ring_color": "green"},
        {"text": "Aap nahi samjhoge.", "face": "hurt", "ring_color": "red"}
      ]
    },
    "debrief": {
      "moments": [
        {
          "turn_index": 2,
          "mark": "green",
          "player_quote": "Aapko meri chinta ho rahi hai na?",
          "thoughts": [
            "Chinta? Haan, ho rahi hai.",
            "Kam se kam itna toh samjha.",
            "Chalo, sun leta hoon."
          ]
        }
      ],
      "next_time_trick": "ask_how_what"
    }
  },
  "internal": {
    "started_at": "2026-12-26T14:00:00Z",
    "ended_at": "2026-12-26T14:05:12Z",
    "models": {
      "judge": "gemini-decision-2",
      "character": "openai/gpt-6.2-sol",
      "debrief": "claude-opus-5-6"
    },
    "final_state": {
      "trust": 38,
      "patience": 0,
      "secret_state": "clue_dropped",
      "limit": "Naukri mat chhodo",
      "agreed_deal": null
    },
    "turns": [
      {
        "turn_index": 2,
        "user_raw": "आपको मेरी चिंता हो रही है ना?",
        "user_roman": "Aapko meri chinta ho rahi hai na?",
        "extracted_amounts": [],
        "timing_flags": {"held_silence": false, "over_40s": false, "interrupted": false},
        "judge_flags": ["label_feeling"],
        "judge_latency_ms": 240,
        "delta": {"trust": 16, "patience": 20},
        "state_after": {"trust": 41, "patience": 70, "limit": "Naukri mat chhodo"},
        "npc_raw": "चिंता नहीं होगी तो क्या होगा?",
        "thought_raw": ["चिंता? हाँ, हो रही है.", "कम से कम इतना तो समझा.", "चलो, सुन लेता हूँ."],
        "turn_e2e_ms": 1780
      }
    ]
  }
}
```

- **Plain atomic JSON files only (no SQLite):** Each call writes solely to its own `<session_id>.json` via temp-file + `os.replace()`. This avoids SQLite write-lock contention (`SQLITE_BUSY`) across concurrent calls, requires zero schema migrations as fields evolve, keeps local dev and production 100% identical, and matches the JSON format already consumed by `scripts/05_debrief_eval.py`. Because `sess_<ULID>` filenames sort chronologically, listing recent calls needs no index DB, while cross-session SQL analytics live in **PostHog**.
- **Private internal reader (`:8081`):** `store.py` exposes `GET /sessions/<session_id>` bound to `[::]:8081` (IPv6 for Fly `.internal`, unexposed in `agent/fly.toml` so unreachable from the public internet). It validates `^sess_[0-9A-Z]{26}$` and returns **only** `record["public"]`.
- **Developer export:** Pull all production JSON files anytime with `fly ssh sftp get /data/sessions ./agent/logs/prod_sessions -a sarvam-agent`.

### 3.3 End-of-Call to Debrief Handoff

1. **Trigger:** Call ends via deal closure (after final player reply), `patience <= 0`, `10:00` timer expiry, abuse hang-up, or `end_call` RPC from player.
2. **Immediate Mic & Result Transition (`<100ms`):**
   - Agent stops audio output, computes deterministic `result` + up to 6 Romanized `waitLines` (already pre-transliterated in the background per turn — see Section 4.3), saves `status: "ended"` to `SessionStore`, and sends `call_ended` RPC.
   - Browser **immediately stops and unpublishes the local microphone `MediaStreamTrack`** (turning off the mobile OS mic recording dot) and morphs the Call screen in-place into the colored Result screen.
   - For eligible calls (`>= min_debrief_seconds`), the Result screen **immediately enables the `"SEE WHAT {NAME} WAS THINKING"` button** (no disabled button or spinner on Result).
   - Browser **keeps the LiveKit room connection open in data-only mode** while waiting for the debrief.
3. **Interactive Wait Screen (`WaitReact`) & Debrief Generation (`0–20s`):**
   - If `duration_seconds < min_debrief_seconds` (60s): `call_ended` flags `debrief_eligible: false`; the Result screen shows `"Talk for a minute or more to see what {Name} was thinking."` + `TRY AGAIN` / `HOME`, disconnects the room immediately, and the worker exits.
   - If the player taps `"SEE WHAT {NAME} WAS THINKING"` **before** `debrief_ready` arrives, the browser opens **`WaitReact`** (`Waiting · then the thoughts open`): keeps the result-colored background, replays up to 6 `waitLines` (`2.8s` per line: `0s` line fade-in, `0.7s` character switches among 6 facial expressions + head tilt + fills 1 ring segment in white/red/green, loops if needed) above `"{Name}'s thoughts are coming up…"`.
   - Meanwhile, the Python worker awaits any in-flight last-turn thought (`<=1.5s`), runs `debrief.py` (Opus + validation + Sarvam transliteration of thoughts), writes the completed record to `SessionStore`, and sends `debrief_ready` (or `debrief_failed` if thoughts were missing) over LiveKit RPC.
   - When `debrief_ready` arrives while on `WaitReact`, any unfilled ring segments fill simultaneously in their own colors (`0.5s`), and the `180px` avatar animates down to `64px` into the top-left of the `Thoughts` header while the `#0A0A0A` thoughts sheet rises from below (`0.9s`; instant switch if `prefers-reduced-motion: reduce`). If `debrief_ready` arrived *before* the player tapped the button on Result, tapping opens `Thoughts` directly.
4. **HTTP Fallback & Teardown (Why `GET /api/debrief/[sessionId]` exists):**
   - **Normal path (LiveKit RPC):** While the player is on `Result` or `WaitReact`, the Python worker takes ~5–15s to finish Opus + transliteration and pushes `debrief_ready` over the still-open LiveKit room connection.
   - **Failure mode on phones:** If the player locks their phone, switches apps briefly, or hits a mobile network blip during those 5–15 seconds, the LiveKit WebRTC data channel drops *before* `debrief_ready` arrives—even though Python finishes saving `sess_<id>.json` on disk. Without a fallback, `WaitReact` would loop forever.
   - **HTTP safety net:** If the LiveKit room disconnects (or `4s` pass without `debrief_ready`), the browser polls `GET /api/debrief/[sessionId]` every 2s (up to 25s) to read `record.public` directly from the saved JSON file.
   - Once `debrief_ready` or `debrief_failed` arrives via either path, the browser caches `{ result, debrief }` in React state and closes the LiveKit room; the Python worker flushes logs and exits.

---

## 4. Voice Agent Implementation (`agent/`)

### 4.1 LiveKit + Sarvam Pipeline Wiring (`main.py`)

```python
stt = sarvam.STTRealtime(
    model=settings.stt.model,              # "saaras:v4"
    language="hi-IN",
    mode="codemix",                        # preserves digits (20%, ₹47,000) + Devanagari Hindi
    stream_type="fast",
    sample_rate=16000,
    endpointing="vad",
    vad_min_silence_ms=settings.silence.vad_min_silence_ms,  # 500ms default (350ms if tuned)
    vad_min_speech_ms=80,
    vad_sot_threshold=0.5,
)

tts = sarvam.TTS(
    model=settings.voices.model,           # "bulbul:v4-flash"
    speaker=settings.voices[scenario.id],  # locked _enhi_ voice per character
    target_language_code="hi-IN",
    speech_sample_rate=24000,
    output_audio_codec="linear16",
    min_buffer_size=30,
)

session = AgentSession(
    stt=stt,
    llm=build_direct_llm(settings.character),  # direct provider plugin, NOT LiveKit Inference
    tts=tts,
    vad=None,                                  # handled by Saaras STT VAD
    user_away_timeout=None,                    # handled by timers.py
    turn_handling={
        "turn_detection": "stt",
        "endpointing": {"mode": "fixed", "min_delay": 0.25, "max_delay": 2.0},
        "interruption": {"mode": "vad", "min_words": 2},
        "preemptive_generation": {"enabled": False},  # reply MUST wait for rules.py
    },
)
```

- **Call start sequence:** Agent joins room → parses `{ session_id, scenario_id, character }` from participant/job metadata → waits for player's audio track subscription → speaks `scenario.fixed_lines.opens` via `session.say(..., allow_interruptions=False)` → starts the `10:00` call clock when opening audio finishes playing, and fires `call_started` RPC with server timestamp.

### 4.2 Per-Turn Execution Hook (`on_user_turn_completed`)

Every completed user utterance runs through these exact steps before the character LLM generates a token:

1. **Closing-turn short-circuit:** If `state.phase == "CLOSING_FINAL_REPLY"` (a deal was already struck on the previous turn and the player just gave their final reply), skip judging/LLM, trigger graceful call end with the already-recorded deal, and exit hook.
2. **Code-side signal extraction:**
   - **Amounts:** Parse percentages (`\d+(?:\.\d+)?\s*%`) and rupee figures (`₹?\s*[\d,]+(?:\s*(?:lakh| हजार|k))?`) normalized to integers/floats.
   - **Timing flags** (from `timers.py`):
     - `held_silence`: `>= 3.0s` elapsed between NPC finishing an offer turn and user starting speech.
     - `talk_over_40s`: continuous user speech duration `> 40.0s`.
     - `talk_over_them`: user interrupted active NPC speech (`>= 2` words).
3. **Judge classification (`judge.py`):**
   - Pass last 4 turns + `current_offer` + scenario-specific questions to the winning judge model with `asyncio.wait_for(..., timeout=0.8)`.
   - Convert probabilities using tuned per-question thresholds; below threshold = `False`.
   - **Timeout behavior:** If `> 0.8s` (or if `settings.judge.apply_mode == "delayed_1_turn"`), proceed immediately with current state + code-extracted signals, and let the background task apply point deltas before the *next* turn.
4. **Deterministic rules transition (`rules.py`):** Runs pure state update (Section 5).
5. **Forced scripted exits:** If `rules.py` sets an immediate terminal state (`abusive`, `patience <= 0`, or `time_up`), speak the corresponding `fixed_line` with `allow_interruptions=False` and invoke `end_call_flow()`. Do not call the character LLM.
6. **Prompt update:** Rebuild system/context message with updated `[PRIVATE GAME STATE]` note (and inject `secret_story` if `secret_state == "OPEN"`).

### 4.3 Outbound Sentence Guard & Async Thought (`tts_node` override)

Override `Agent.tts_node` to buffer the character LLM stream by sentence boundaries (`[.?!।]\s+`):

1. **Clue detection:** Check each spoken NPC sentence against `scenario.clue_matchers` (keywords/phrases for `"not only up to me"`, `"बिज़नेस में क्या होता है"`, `"last tenant"`). When matched, flip `secret_state` from `HIDDEN` → `CLUE_DROPPED`. (If `turn_index >= 3` and still `HIDDEN`, append `"Naturally drop your clue line in passing this turn."` to the private note.)
2. **Number & Deal Guard (`guard.py`):**
   - Extract any `%` or `₹` amount in the NPC sentence.
   - **Allowed numbers set:** `{ state.current_offer, state.limit } ∪ scenario.allowed_static_numbers ∪ turn.user_extracted_amounts`.
   - If the NPC speaks an unauthorized number (e.g., offering `18%` when `limit` is `12%`), drop that sentence, run **one** fast non-streaming rewrite call (`"Rewrite in 1 short sentence offering at most {limit} without mentioning {bad_number}"`), re-verify, and if still invalid, substitute a scenario-safe refusal line.
   - For **Papa** (non-numeric deals): check agreement phrases (`"एक साल"`, `"one year"`, `"छोड़ दो नौकरी"`) when `limit != "one_year"` and apply the same rewrite/fallback guard.
3. **Background Private Thought & User-Line Romanization (`thought.py`):**
   - As soon as the full NPC reply text is assembled (while Bulbul audio is still playing, adding `0ms` to turn latency), spawn two concurrent background tasks:
     1. `generate_thought(turn)`: calls the character model to output strict JSON `{"thoughts": ["...", "...", "..."]}` (1: what they heard, 2: what it meant to them, 3: what they decided), stored on `turn.thought_raw`.
     2. `romanize_user_turn(turn)`: if `turn.user_raw` contains Devanagari (`[\u0900-\u097F]`), calls Sarvam `/transliterate` (`hi-IN` → `en-IN`, `spoken_form=False`, with deterministic Unicode romanization fallback) and caches `turn.user_roman`. Pre-computing `user_roman` each turn guarantees `call_ended` can send up to 6 clean Latin-script `waitLines` immediately in `<100ms` without waiting on a post-call transliteration round-trip.

### 4.4 Timers & Silence Engine (`timers.py`)

All silence timers start strictly on the `agent_state_changed` transition to `listening` (after TTS playback finishes in the room) and cancel immediately when `user_state_changed` transitions to `speaking`:

| Timer | Condition | Action |
| --- | --- | --- |
| **Initial mic check (`6s`)** | Turn 0, zero audio energy / zero STT partials received since `opens` | Send `no_sound: {active: true}` RPC; speak `fixed_lines.no_sound` (0 patience cost). Clear banner via `no_sound: {active: false}` on first speech. |
| **Post-offer silence credit (`3s`)** | Last NPC turn contained a new/repeated offer | Set `pending_silence_bonus = True` (awarded on user's next turn). |
| **Post-offer gap fill (`4s`)** | Same as above, once per distinct offer | Trigger short in-character follow-up (nudge or extra reason) and mark `offer_gap_filled = True`. |
| **General silence check-in (`8s`)** | No active offer gap-fill pending | Speak `fixed_lines.go_quiet` (once per silence window). |
| **2-minute warning (`480s`)** | Call elapsed == `max_seconds - warn_at_seconds_left` | Queue `fixed_lines.two_min_left` + repeat `current_offer` at next turn boundary. |
| **Hard time limit (`600s`)** | Call elapsed >= `max_seconds` | Let current exchange finish, speak `fixed_lines.time_up`, resolve outcome (`partial` if Papa already reached `"sochta_hoon"`, else `time_up` red), end call. |
| **Disconnect grace (`20s`)** | `participant_disconnected` event | Pause call clock & silence timers. Resume with `"You're back"` UI banner on reconnect; terminate session as `disconnected` after 20s. |

---

## 5. Deterministic Rules Engine (`agent/rules.py`)

`rules.py` has **zero network/model imports** so 100% of game balance runs in millisecond unit tests.

### 5.1 Ordered Evaluation per Turn

1. **Abuse exit:**
   - `abusive == True` → `patience = 0`, `outcome = "they_hung_up"`, immediate exit.
2. **Scoring & Streak Multipliers:**
   - Sum `trust` and `patience` deltas from `settings.yaml` for all active boolean flags (`helps`, `hurts`, and timing flags).
   - **Scenario 2x trick:** Multiply positive delta by `2` for `ask_how_what` (Raise), `label_feeling` (Papa), or `exact_numbers` (Deposit).
   - **Anti-spam cap:** Track `trick_streak` for consecutive turns using the same help trick; on `streak >= 3`, its positive delta becomes `0`.
   - **Premature secret penalty:** If `say_secret_unprompted` while `secret_state == "HIDDEN"`, apply `trust -= 10`.
   - **Invented claim tracking:** First `invented_big_claim` sets `challenged_claim = turn.user_raw` (private note tells NPC to probe it). If judge flags `contradicted_claim` (or a second conflicting `invented_big_claim`) on a later turn, apply `trust -= 15`.
   - Clamp `trust` and `patience` to `[0, 100]`.
   - If `patience == 0` → `outcome = "they_hung_up"`. If `patience <= 20` and `not warned_low_patience` → set `inject_warning_line = True`, `warned_low_patience = True`.
3. **Secret Progression:**
   - `HIDDEN` → `CLUE_DROPPED` (set by `tts_node` when NPC speaks clue).
   - `CLUE_DROPPED` → `OPEN` iff `ask_about_clue == True` and `trust >= 45`. (If `trust < 45`, stays `CLUE_DROPPED`; private note tells NPC to brush it off for now.)
4. **Scenario Limit Calculation:**

| Scenario | State Flags Tracked | Deterministic `limit` Formula |
| --- | --- | --- |
| **The Raise** | `gave_strong_proof`, `gave_answer_for_boss` | Default `5%`. If `trust >= 65` and `secret_state == "OPEN"` and `gave_answer_for_boss`: **`20%`**. Else if `trust >= 50` and `gave_strong_proof`: **`min(19, 8 + (trust - 50) // 2)`%**. |
| **Papa** | `asked_for_one_year`, `reached_sochta_hoon` | Default `"keep_job"`. If `trust >= 70` and `secret_state == "OPEN"` and `asked_for_one_year`: **`"one_year"`**. Else if `trust >= 45`: **`"weekends_or_think"`** (sets `reached_sochta_hoon = True`). |
| **Deposit** | `cleaning_dropped` (`₹8k`), `repairs_charge` (`₹47k` → `₹15k` → `₹0`) | Painting stays `₹35k` (fighting painting applies `blame_mock_compare` / `-trust`). `ask_cleaning_bill_or_self_clean` → `cleaning_dropped = True` (`₹0`). `ask_itemized_repairs` → `repairs_charge = min(repairs_charge, 15000)`. `trust >= 60` + `secret_state == "OPEN"` + `offer_walkthrough` → `repairs_charge = 0`. **`limit = 210000 - 35000 - cleaning - repairs`** (range `₹1,20,000` to `₹1,75,000`). |

5. **Offer & Deal Resolution:**
   - **Player accepts `current_offer`** (`accept_offer == True` and no conflicting counter-figure): lock `agreed_deal = current_offer`, set `phase = "CLOSING_FINAL_REPLY"`.
   - **Player proposes a figure/ask <= `limit`:** lock `agreed_deal = proposed_value`, set `current_offer = proposed_value`, set `phase = "CLOSING_FINAL_REPLY"`.
   - **Player proposes above `limit` (or general negotiation turn):** advance `current_offer` up toward `limit` (never exceeding `limit`).
   - When `phase` enters `"CLOSING_FINAL_REPLY"`, private note instructs NPC to deliver `fixed_lines.deal` confirming `agreed_deal`; player gets one final utterance to wrap up, then the call ends.

### 5.2 Outcome Mapping & Visual Tokens

| Scenario | Strong (Green `#0F2E26`) | Partial (Amber `#38280C`) | No Deal / Poor (Red `#3A1214`) |
| --- | --- | --- | --- |
| **The Raise** | `agreed_deal == 20%` | `6% <= agreed_deal <= 19%` | `agreed_deal == 5%`, hangup, time up, or player ended |
| **Papa** | `agreed_deal == "one_year"` | `agreed_deal == "weekends_or_think"` OR (`time_up` and `reached_sochta_hoon`) | Gave in to `"keep_job"`, hangup, time up (`"Papa had to go."`) without `sochta_hoon`, or player ended |
| **Deposit** | `agreed_deal == ₹1,75,000` | `₹1,45,000 <= agreed_deal <= ₹1,74,999` | `agreed_deal < ₹1,45,000`, hangup, time up, or player ended |

- **In-call chat top bar:** Always `#1C4A2E` (independent of outcome).
- **Line & thought marks:** Worked Green `#7BD88F` (bottom-42% highlight `rgba(123,216,143,0.38)`), Hurt Red `#F2827C` (`2px` underline), Missed Clue Amber `#F2C46D` (`2px` underline).

### 5.3 Wait-Screen Lines & The Six Reactive Faces (`build_wait_lines`)

To power `WaitReact` (`Waiting · then the thoughts open`) without ever sending raw trust/patience numbers to the browser, `rules.py` builds `wait_lines` (`1..6` items in chronological order) at call end:

1. **Line selection (`<= 6` lines):** Filter turns with `>= 3` words in `user_roman` (or all non-empty turns if `< 2` qualify). If `> 6` qualify, keep the first spoken turn (`index 0`) plus the 5 highest-impact turns (`|delta_trust| + |delta_patience|`, prioritizing clue/proof turns), sorted in chronological order.
2. **Face assignment (`face`):**
   - **First line (`i == 0`):** Always **`"listening"`**.
   - **Lines `i >= 1` (strict tie-breaker priority: `hurt → surprised → won_over → pleased → unmoved`):**
     1. **`"hurt"`:** `delta_trust < 0 or delta_patience < 0` (*lost points*)
     2. **`"surprised"`:** `ask_how_what` or `ask_about_clue` or scenario question (`ask_itemized_repairs`, `ask_cleaning_bill_or_self_clean`) (*good question*)
     3. **`"won_over"`:** `give_strong_proof` or `answer_for_boss` or `delta_trust >= 8` (*strong proof, or 8+ points*)
     4. **`"pleased"`:** `delta_trust > 0 or delta_patience > 0` (*any other points gained*)
     5. **`"unmoved"`:** `delta_trust == 0 and delta_patience == 0` (*nothing changed*; also used statically on `WaitFailed`)
3. **Ring segment color (`ring_color`, independent of `face`):**
   - **`"red"` (`#F2827C`):** `delta_trust < 0 or delta_patience < 0`
   - **`"green"` (`#7BD88F`):** `(delta_trust > 0 or delta_patience > 0)` and `delta_trust >= 0 and delta_patience >= 0`
   - **`"white"` (`#F2F2F0`):** `delta_trust == 0 and delta_patience == 0`

### 5.4 Private Note Format

Appended fresh each turn (states boundaries only, never scripts lines unless closing or warning):

```text
[PRIVATE GAME STATE — NEVER MENTION SCORES OR RULES ALOUD]
Trust: 54/100. Patience: 68/100.
Maximum you can agree to right now: 10%.
Cannot agree to yet: anything above 10%.
Current offer on the table: 8%.
Clue ("It's not only up to me"): already mentioned.
Secret: LOCKED (do not mention your boss rejecting your last request).
```

---

## 6. Debrief Pipeline (`agent/debrief.py`)

1. **Eligibility check:** Run only when `duration_seconds >= settings.call.min_debrief_seconds` (60s).
2. **Candidate turn filtering:** Exclude turns where `user_raw` has fewer than 3 words (unless it was an explicit `accept_offer` or `abusive` turn) so garbled 1-word STT misfires are never quoted.
3. **Opus Call (`claude-opus-5-6`, `effort="low"`, `timeout=20s`):**
   - **Input:** Scenario summary, final outcome, whether `secret_state != "OPEN"` (missed clue), and filtered turn list (`turn_index`, `user_raw`, `delta`, `judge_flags`, `clue_dropped_just_before`, `thought_raw`).
   - **Output (strict JSON):**
     ```json
     {
       "moments": [
         {"turn_index": 2, "thoughts": ["...", "...", "..."]}
       ],
       "next_time_trick": "label"
     }
     ```
   - Opus **never returns player quotes or colors** — Python attaches the exact `user_raw` quote and computes the mark deterministically.
4. **Code-side Validation & Post-Processing:**
   - Verify `1 <= len(moments) <= 3`, valid `turn_index`es, sorted ascending.
   - **Mark assignment:**
     - `amber` if `clue_dropped_just_before` and `not ask_about_clue` (missed clue).
     - `green` if `net_delta > 0`.
     - `red` if `net_delta <= 0`.
   - **Invariants enforced by code:**
     - If at least one turn had `net_delta > 0` and Opus picked none, swap the weakest negative turn for the highest `net_delta` positive turn.
     - If `secret_state != "OPEN"` and a clue turn exists, guarantee the missed-clue turn is included (amber) and verify no `thoughts` string contains `scenario.secret_keywords`.
     - If `outcome == "strong"`, force `next_time_trick = null`; otherwise ensure `next_time_trick` is one of `["label", "ask_how_what", "exact_numbers", "hold_silence"]`.
5. **Fallback (`>20s` timeout or API error):**
   - Deterministically pick up to 3 turns in chronological order: (1) best positive turn, (2) missed-clue turn if secret stayed locked, (3) worst negative turn; use their saved `thought_raw` directly.
   - Return `debrief_failed` ("We couldn't read {Name}'s mind this time") **only** if `thought_raw` is also missing on all candidate turns.
6. **Transliteration & Zero-Devanagari Gate:**
   - Batch-convert every `player_quote` and `thoughts` line containing `[\u0900-\u097F]` via Sarvam's Transliterate API (`source_language_code="hi-IN"`, `target_language_code="en-IN"`, `spoken_form=False`).
   - Final regex guard: if any Devanagari character remains (e.g. API hiccup), apply deterministic `indic-transliteration` / Unicode romanization fallback before returning so **zero Devanagari ever reaches the browser**.

---

## 7. Web App Architecture (`web/`)

### 7.1 Single-Page Screen Controller (`app/page.tsx`)

To prevent dropping the WebRTC room when switching between the Call screen and the Chat screen, the entire app runs inside one mounted root controller (`390px` phone-first layout on `#0A0A0A` with square `0px` corners on cards/buttons, Newsreader + Hanken Grotesk typography, plus the two-column `1280×800` desktop `WelcomeLaptop` layout once phone screens are done):

![Single-Page Screen State Machine](./diagrams/screen-flow.png)

<details>
<summary>Mermaid source</summary>

```mermaid
stateDiagram-v2
  [*] --> WELCOME
  WELCOME --> CHARACTER_PICK: Start (first visit in tab)
  WELCOME --> HOME: Start (character in sessionStorage)
  CHARACTER_PICK --> HOME: Tap Aditi / Rohan (saves to sessionStorage)
  HOME --> CHARACTER_SWITCH: Tap top-right avatar
  CHARACTER_SWITCH --> HOME: Same character / Back (no reset)
  CHARACTER_SWITCH --> HOME: New character (resets readChats)
  HOME --> TRICKS_CAROUSEL: "4 tricks to try"
  TRICKS_CAROUSEL --> HOME: Back / "Got it"
  HOME --> CHAT: Tap Meera / Papa / Mr. Murthy (marks chat read)
  CHAT --> CALL: Tap Missed Call or Call icon
  CALL --> CHAT_IN_CALL: Tap Chat button (call continues, #1C4A2E top bar)
  CHAT_IN_CALL --> CALL: Tap green bar / Back button
  CALL --> RESULT_SHORT: call_ended (< minDebriefSec)
  CHAT_IN_CALL --> RESULT_SHORT: call_ended (< minDebriefSec)
  CALL --> RESULT: call_ended (>= minDebriefSec)
  CHAT_IN_CALL --> RESULT: call_ended (>= minDebriefSec)
  RESULT --> DEBRIEF: Tap CTA (debrief_ready already cached)
  RESULT --> WAIT_REACT: Tap CTA (debrief still loading)
  RESULT --> WAIT_FAILED: Tap CTA (debrief_failed)
  WAIT_REACT --> DEBRIEF: debrief_ready (0.5s ring fill + 0.9s face shrink)
  WAIT_REACT --> WAIT_FAILED: debrief_failed
  DEBRIEF --> TRICK_SINGLE: "Next time, try {Trick}"
  TRICK_SINGLE --> DEBRIEF: Back / "Got it" (preserves scroll)
  RESULT_SHORT --> CHAT: Try again
  WAIT_FAILED --> CHAT: Play again
  DEBRIEF --> CHAT: Play again / Try again
  RESULT_SHORT --> HOME: Home
  WAIT_FAILED --> HOME: Home
  DEBRIEF --> HOME: Home
```

</details>

- **Hardware Back button (`useNavStack.ts`):** Every screen transition pushes lightweight state onto `window.history.pushState`. `popState` navigates between `CHAT_IN_CALL ↔ CALL`, `TRICK_SINGLE → DEBRIEF → RESULT`, and `CHAT / TRICKS → HOME`, and **never** terminates an active call. Tapping the red End button always opens the `"End the call? Keep talking / End"` confirmation sheet first.
- **Reactive Avatar & Wait Choreography (`CharacterAvatar.tsx` + `WaitReact.tsx`):**
  - Parameterizes each character's SVG portrait (Meera, Papa, Mr. Murthy) with 6 eye/brow/mouth expression layers (`listening`, `unmoved`, `hurt`, `surprised`, `won_over`, `pleased`) + subtle head-tilt rotation and `2.9s` blink, keeping the rest of the SVG static.
  - Surrounds the `180×180` avatar on `WaitReact` with a `208×208` segmented SVG progress ring (`N = waitLines.length`, up to 6 segments) cycling `2.8s` per quoted line above `"{Name}'s thoughts are coming up…"`, then smoothly morphing (`180px → 64px` avatar transition + `#0A0A0A` sheet slide-up) into `Debrief` once `debrief_ready` resolves (or instant transition under `prefers-reduced-motion: reduce`).
- **Outcome Button Polarity:**
  - **Green (`#0F2E26`) & Amber (`#38280C`) Debrief + `WaitFailed`:** Outlined **`PLAY AGAIN`** + filled `#F2F2F0` **`HOME`**.
  - **Red (`#3A1214`) Debrief + `ResultShort`:** Filled `#F2F2F0` **`TRY AGAIN`** + outlined **`HOME`**.

### 7.2 API Routes

1. **`POST /api/token`**
   - **Body:** `{ scenarioId: "raise" | "papa" | "deposit", character: "aditi" | "rohan", distinctId?: string }` (strict enum validation; rejects anything else with `400`).
   - **Rate limit (`lib/rateLimit.ts`):** Sliding-window in-memory `Map<ip, number[]>` inside the single persistent `web` Node server, capped at `15` calls/hour/IP (`429` with friendly retry message if exceeded).
   - **Room & Token:** Generates `sessionId = "sess_" + ulid()` and mints a LiveKit JWT (`ttl: "15m"`) for room `call_${sessionId}` with RoomAgentDispatch metadata `{ session_id, scenario_id, character, distinct_id }`.
   - **Returns:** `{ sessionId, livekitUrl, token }`.
2. **`GET /api/debrief/[sessionId]`**
   - Validates `^sess_[0-9A-Z]{26}$` and fetches `${AGENT_INTERNAL_URL}/sessions/${sessionId}` (`http://sarvam-agent.internal:8081` on Fly, `http://127.0.0.1:8081` locally), returning **only** `record.public` (`200`) or `404`. Never touches `record.internal`.

### 7.3 LiveKit RPC Contract

All in-call messages use `room.localParticipant.performRpc` (reliable delivery with ack):

| Method | Sender | Payload | UI Behavior |
| --- | --- | --- | --- |
| `call_started` | Agent → Web | `{ startedAtMs: number }` | Replaces `"Calling…"` with `00:00` count-up timer |
| `no_sound` | Agent → Web | `{ active: boolean }` | Toggles `"We can't hear you. Check your mic."` under name |
| `end_call` | Web → Agent | `{}` | Sent after user confirms `"End"`; triggers immediate agent wrap-up |
| `call_ended` | Agent → Web | `{ outcome, color, headline, durationSec, debriefEligible, minDebriefSec, waitLines }` | Stops browser mic track; morphs Call screen into colored Result screen (`"See what {Name} was thinking"` active immediately if eligible, else under-1-min screen) |
| `debrief_ready` | Agent → Web | `{ moments: [...], nextTimeTrick: string \| null }` | Caches debrief; if user is on `WaitReact`, fills remaining ring segments (`0.5s`) and morphs avatar (`180px → 64px`) into `Debrief` (`0.9s`) |
| `debrief_failed` | Agent → Web | `{}` | Triggered only if thoughts were never saved; transitions `WaitReact` (or Result CTA tap) to `WaitFailed` (Unmoved face + `"We couldn't read {Name}'s mind this time."` + `Play again` / `Home`) |

---

## 8. Observability & Secondary Event Log (PostHog)

PostHog Free Tier (1M events/month, `$0`, hard-capped so it never bills unexpectedly) acts as a **write-only secondary log and analytics layer** alongside `store.py` — never on the read path for serving debriefs (since PostHog ingestion has a 2–15s indexing delay).

### 8.1 Guardrails (Zero Latency or UX Regression)

1. **Non-blocking Python emission (`agent/telemetry.py`):** The `posthog` Python SDK queues `capture()` calls in memory (`<0.1ms`) and flushes on a background thread, adding **0ms** to the 2.0s voice turn loop. Always call `posthog.flush()` inside the worker's `finally:` block so events aren't lost on job exit.
2. **First-party proxy in Next.js (`next.config.ts`):** Rewrite `/ingest/*` → `https://us.i.posthog.com/*` so browser ad-blockers (common among technical hackathon judges) don't drop client funnel events.
3. **No DOM Session Replay during active calls:** Disable `session_recording` (or pause during `CALL` / `CHAT_IN_CALL`) and noisy `autocapture` so mobile browsers dedicate 100% of main-thread & network budget to WebRTC audio.
4. **Shared correlation IDs:** Generate an anonymous `distinctId` in `sessionStorage`, pass it to `POST /api/token` → LiveKit job metadata, and attach `call_session_id` to every client and server event so a visitor's entire multi-try journey links into one timeline.

### 8.2 Event Taxonomy (Secondary Log Schema)

| Source | Event | Key Properties Logged | Why It Helps |
| --- | --- | --- | --- |
| **Web** | `character_selected` | `character`, `is_switch` | Tracks Aditi vs Rohan split & switches |
| **Web** | `trick_card_viewed` | `trick_id`, `source` (`home` \| `debrief`) | Shows if players read tricks before or after failing |
| **Web** | `call_connect_started` / `mic_error` | `scenario_id`, `error_type` | Catches mic-permission drop-off before worker starts |
| **Web** | `debrief_viewed` / `try_again_clicked` | `scenario_id`, `call_session_id`, `outcome` | Measures replay loop & whether Try 2 beats Try 1 |
| **Agent** | `call_started` | `call_session_id`, `scenario_id`, `character`, `connect_wait_ms` | Measures real cold-start / pickup delay in production |
| **Agent** | `call_turn_logged` | `call_session_id`, `turn_index`, `user_roman`, `npc_roman`, `judge_flags`, `delta_trust`, `delta_patience`, `trust_after`, `patience_after`, `limit_after`, `judge_ms`, `first_sentence_ms`, `turn_e2e_ms`, `thought_3step` | Full append-only turn & latency backup log queryable via SQL (HogQL) without exposing hidden scores to the browser |
| **Agent** | `call_completed` | `call_session_id`, `scenario_id`, `character`, `outcome`, `agreed_deal`, `duration_sec`, `end_reason`, `secret_unlocked`, `debrief_trick`, `debrief_fallback_used` | Instant win/hangup rates by scenario & character + durable backup of outcomes |

---

## 9. Hosting Comparison & LiveKit `$0` Build Plan Strategy

### 9.1 Web & Agent Hosting Alternatives (Replacing Vercel)

Because voice media flows directly **Browser ↔ LiveKit Cloud Mumbai (`ap-south`)**, the web host only serves the Next.js UI bundle, 4 tiny trick clips (~1–2 MB), `/api/token`, and `/api/debrief/[id]`.

| Platform | India Region? | Pricing / Free Tier | Next.js Runtime | Can Also Host Warm Python Agent? | Verdict |
| --- | --- | --- | --- | --- | --- |
| **Fly.io** *(Recommended)* | **Yes — `bom` (Mumbai)** | `$5/mo` free usage allowance with card on file (`$1` 7-day trial without card); `shared-cpu-1x` 256MB = `~$2.19/mo`, 512MB = `~$3.69/mo` billed per second | Standard Docker (`output: "standalone"`), full Node, no function timeouts | **Yes** — running `agent/` on Fly `bom` (`~$1.20` for 10 days) **eliminates LiveKit's 10–20s cold start** + supports `$0.15/GB` persistent Volume for JSON logs | **Primary pick:** Co-located in Mumbai, standard containers, covers both `web` + warm `agent` within the `$5/mo` allowance during hackathon + judging |
| **Cloudflare Workers (OpenNext)** | **Yes — Indian edge PoPs** | `$0/mo` (100k req/day, `$0` egress, no card needed) | V8 isolates via `@opennextjs/cloudflare` adapter | No (needs separate worker host) | Best strictly-`$0` no-card option for `web/` if you don't mind the OpenNext adapter |
| **Google Cloud Run** | **Yes — `asia-south1` (Mumbai)** | `$0/mo` always-free tier (2M req/mo, scales to zero) | Standard Docker (`output: "standalone"`) | No (Cloud Run expects HTTP request-bound containers, not idle outbound WS workers) | Great `$0` Mumbai fallback for `web/`, but has 1–3s scale-from-zero UI cold starts |
| **Render / Koyeb / Railway** | **No** (Singapore is closest, +50–70ms) | Render/Koyeb `$0` tiers sleep after 15m (30–50s wake delay); Railway requires `$5/mo` after trial | Standard Node / Docker | Yes (on paid `$5–$7/mo` tiers) | Worse latency (no Mumbai) and harsh free-tier sleep delays on Render/Koyeb |

### 9.2 Operating Within LiveKit Cloud's `$0` Build Plan

LiveKit Cloud's free Build tier gives **1,000 session minutes/month** and **5 concurrent calls** in `ap-south`. Pairing **LiveKit Cloud `$0` Build SFU** with **Fly.io (`bom`)** solves its biggest pain point out of the box:

| `$0` LiveKit Constraint | Impact | Our Engineering Mitigation |
| --- | --- | --- |
| **Scale-to-zero cold starts (`10–20s`)** | LiveKit Cloud's free managed agent sleeps when idle, adding 10–20s of `"Calling…"` | **Primary (Fly.io `bom` warm worker):** Deploy `agent/Dockerfile` as a 512MB Fly Machine in `bom` (`python -m agent.main start`, `min_machines_running = 1` during judging week). Connects outbound over WebSocket to LiveKit Cloud `$0` SFU → **`0s` cold start**.<br>**Fallback (LiveKit Managed `$0` deploy):** Keep `agent/Dockerfile` PyTorch-free (`<300MB`) and keep frontend `"Calling…"` timeout at `35s`. |
| **`$2.50` LiveKit Inference cap** | Exhausts after ~50 mins if using LiveKit's model gateway | Use direct provider keys (`livekit-plugins-openai`, `anthropic`, `google`, `sarvam`) so `0` LiveKit Inference credits are consumed. |
| **1,000 min/mo & 5-concurrent hard cap** | Orphan rooms or spam drains quota | Enforce IP rate-limit on `/api/token` (15/hr/IP), `45s` worker auto-exit if player never publishes mic, `20s` disconnect timeout, and `600s` max call duration. |

### Required Environment Variables

```bash
# Shared (both web and agent)
LIVEKIT_URL=wss://<project>.livekit.cloud
LIVEKIT_API_KEY=...
LIVEKIT_API_SECRET=...
NEXT_PUBLIC_POSTHOG_KEY=phc_...                  # same project key used as POSTHOG_API_KEY in agent

# Web only
AGENT_INTERNAL_URL=http://sarvam-agent.internal:8081   # http://127.0.0.1:8081 in local dev

# Agent only
SARVAM_API_KEY=...
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
GEMINI_API_KEY=...                               # or JEV_API_KEY depending on 02_judge_eval.py winner
SESSION_LOG_DIR=/data/sessions                   # persistent Fly Volume path (./agent/logs/sessions locally)
```

---

## 10. Step-by-Step Build Plan

1. **Lock `settings.yaml` (In Progress):** Finish running `scripts/run_all.py` + voice audition in your benchmark thread and copy `scripts/results/settings.recommended.yaml` → `agent/settings.yaml`.
2. **Core Engine & Unit Tests (`agent/rules.py`, `guard.py`, `scenarios/*.yaml`):** Implement the pure-Python state machine, scenario limit formulas, number/Devanagari guards, and pass `tests/test_rules.py` + `tests/test_guard.py` offline.
3. **Storage, Telemetry & Debrief (`agent/store.py`, `telemetry.py`, `debrief.py`):** Implement atomic JSON session writer + private `:8081` public reader, non-blocking PostHog emitter, and Opus moment picker + deterministic validator + Sarvam transliteration + 20s fallback.
4. **LiveKit Voice Agent (`agent/main.py`, `judge.py`, `thought.py`, `timers.py`):** Wire `STTRealtime` + `on_user_turn_completed` + `tts_node` guard + silence timers + RPC handlers. Verify locally via `python -m agent.main console` and `dev`.
5. **Next.js Frontend (`web/`):** Build `output: "standalone"` config + `/ingest` PostHog proxy, `/api/token` + `/api/debrief/[sessionId]`, `useCallSession`, `useNavStack`, and translate the artboards & SVG expressions from the [live wireframes canvas](https://claude.ai/artifact/XaX8URwsLZMRffgozPwGbd#page-dcb81aee8d83) into React components.
6. **Deploy on Fly.io (`bom`) & Smoke Test:** `fly launch` both `web/` (1 machine, 256–512MB) and `agent/` (1 machine, 512MB + 1GB `/data` volume) in Mumbai `bom` pointing at LiveKit Cloud `ap-south`, verify instant (`<1s`) call pickup, 3s/4s/8s silence timers, mobile Safari/Chrome Chat toggle, and JSON + PostHog logs.
