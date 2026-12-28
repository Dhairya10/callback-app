# Callback

**Practise the calls you keep putting off.**

Callback is a browser-based Hindi/Hinglish/English voice negotiation practice app powered by **LiveKit**, **Sarvam AI** (`saaras:v4` STT + `bulbul:v4-flash` TTS + Transliterate), **Google Gemini** (`gemini-decision-2` turn judge), and **OpenAI** (`gpt-6.2-sol` character & private thoughts + `gpt-6.3-astra` debrief).

---

## Repository Structure

```text
sarvam-app/
├── agent/          # Python LiveKit voice worker, deterministic rules engine, debrief & :8082 store
├── web/            # Next.js 15 standalone frontend, /api/token, /api/debrief/[sessionId], trick MP4s
├── tools/          # Local-only developer pipeline inspector UI (http://127.0.0.1:8090)
├── tests/          # Offline pytest suite (rules, sentence guard, debrief invariants, store, trace)
└── docs/           # Engineering Spec, architecture diagrams, design & blocker trackers
```

---

## Prerequisites

- **Python 3.11 or 3.12** + [**uv**](https://docs.astral.sh/uv/)
- **Node.js 22+** + **npm**
- API credentials:
  - LiveKit Cloud (`LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`)
  - Sarvam AI (`SARVAM_API_KEY`)
  - OpenAI (`OPENAI_API_KEY`)
  - Google Gemini (`GEMINI_API_KEY`)
  - PostHog (`POSTHOG_API_KEY` / `NEXT_PUBLIC_POSTHOG_KEY` — optional for local dev)

---

## 1. Install Dependencies

```bash
# Python voice agent (+ pytest dev group)
uv sync --project agent

# Next.js web app
npm --prefix web install
```

---

## 2. Configure Environment Files

Create both local env files (gitignored) from their templates:

```bash
cp agent/.env.example agent/.env
cp web/.env.example web/.env.local
```

Fill in your keys:
- **`agent/.env`**: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `SARVAM_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` (leave `DEV_TRACE=1` for live local pipeline logs).
- **`web/.env.local`**: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_AGENT_NAME=callback-agent`, `AGENT_INTERNAL_URL=http://127.0.0.1:8082`.

---

## 3. Run Locally

Open two terminals (plus an optional third terminal for live pipeline inspection):

### Terminal 1 — Python Voice Agent (LiveKit Worker + `:8082` Debrief Reader)
```bash
uv run --project agent python -m agent.main dev
```
*(To test production port layout — LiveKit health on `:8081` alongside the `:8082` debrief reader — run `uv run --project agent python -m agent.main start`.)*

### Terminal 2 — Next.js Web App
```bash
npm --prefix web run dev
```
Open **`http://localhost:3000`** in your browser, pick **Aditi** or **Rohan**, open any chat (**Meera**, **Papa**, or **Mr. Murthy**), and tap the green call button.

### Terminal 3 (Optional) — Local Pipeline Inspector
With `DEV_TRACE=1` set in `agent/.env`, run the standalone dev-only inspector (never deployed to production or exposed to end users):
```bash
uv run --project agent python tools/inspector.py
```
Open **`http://127.0.0.1:8090`** to watch every turn stream live: STT transcript, all 20 `gemini-decision-2` probabilities vs thresholds, `rules.py` state diffs (`trust`/`patience`/`limit`/`secret`), `[PRIVATE GAME STATE]` prompt notes, `guard.py` rewrites, TTS E2E latency, background 3-step thoughts, and raw vs validated `gpt-6.3-astra` debrief payloads.

---

## 4. Run Tests & Production Build

```bash
# Run all Python unit tests (offline, <1s)
uv run --project agent pytest -c agent/pyproject.toml tests -v

# Type-check & build the Next.js standalone bundle
npm --prefix web run typecheck
npm --prefix web run build
```

---

## 5. Switching Conversation Engine Modes & Tuning Settings

All runtime knobs live in [`agent/settings.yaml`](agent/settings.yaml) (no code edits needed; restart the agent after changing).

### Conversation Engine Variants (`engine.mode`)

| Variant | Config | What Runs Live per Turn | Guardrails & Pacing | Best For |
|---|---|---|---|---|
| **1. `llm_tools` *(Default — Recommended)*** | `engine.mode: llm_tools`<br>`min_substantive_turns_for_top_deal: 3`<br>`min_turns_before_clue: 3` | `saaras:v4` STT → `gpt-6.2-sol` LLM + `@function_tool` (`update_deal_progress`, `end_call`) → `bulbul:v4-flash` TTS (`en-IN` default, `hi-IN` only if Hindi). **No judge call** (~300–500ms faster/turn). | Staged clue/backstory context (hidden on Turns 1–2), anti-sycophancy turn floor (blocks top win before 3 substantive turns), hard deal bounds (`5–20%`, `₹1,20,000–₹1,75,000`, Papa stages), tool-driven goodbye disconnect, non-looping silence escalation. | Most natural conversation with reliable game pacing and lowest latency. |
| **2. Pure LLM (Minimal Guardrails)** | `engine.mode: llm_tools`<br>`min_substantive_turns_for_top_deal: 0`<br>`min_turns_before_clue: 0` | Same `llm_tools` pipeline with no turn-count floors — the LLM immediately sees the clue and decides freely when to concede or end the call. | Hard numeric/stage bounds and goodbye disconnect still enforced by `end_call` / `update_deal_progress` tools; zero turn gating. | Testing completely unconstrained LLM negotiation feel. |
| **3. `rules_judge` (Deterministic Scoring Engine)** | `engine.mode: rules_judge` | `saaras:v4` STT → `gemini-decision-2` (20-question sync judge) → `rules.py` (`trust`/`patience`/`limit`/streaks) → `gpt-6.2-sol` + `guard.py` sentence validator → `bulbul:v4-flash` TTS. | Strict 0–100 `trust` & `patience` math, 2x trick bonuses, anti-spam 3-streak cap, deterministic limit formulas, Turn-3+ clue gating, plus `end_call` tool for goodbye disconnect. | Comparing repeatable numeric game-balance rules against LLM-driven pacing. |

#### How to Switch Between Modes
- **Option A — Edit [`agent/settings.yaml`](agent/settings.yaml)** (persists across restarts):
  ```yaml
  engine:
    mode: llm_tools                    # "llm_tools" or "rules_judge"
    min_substantive_turns_for_top_deal: 3  # set to 0 for pure-LLM feel
    min_turns_before_clue: 3               # set to 0 to make clue available from Turn 1
  ```
  Then restart Terminal 1 (`Ctrl+C`, then `uv run --project agent python -m agent.main dev`).
- **Option B — One-off CLI override** (no file edits):
  ```bash
  # Test rules_judge mode without editing settings.yaml
  ENGINE_MODE=rules_judge uv run --project agent python -m agent.main dev

  # Switch back to llm_tools
  ENGINE_MODE=llm_tools uv run --project agent python -m agent.main dev
  ```
*(Both `tools/inspector.py` and the terminal trace log which `engine_mode` each call ran under, so you can compare transcripts and latencies side-by-side.)*

### Other Runtime Knobs (`agent/settings.yaml`)
- `silence.vad_min_silence_ms` (default `350` ms) — endpointing pause before turning user speech over to the agent.
- `call.min_debrief_seconds` (default `60` s) — minimum call length to unlock the debrief screen.
- `judge.thresholds` & `judge.conflict_rules` — calibrated per-question thresholds for `gemini-decision-2` (used in `rules_judge` mode).
- `voices` — locked `bulbul:v4-flash` speakers per scenario.
- **Custom ringtone:** replace [`web/public/audio/ringtone.mp3`](web/public/audio/ringtone.mp3) with your own MP3 (keep the same filename).

---

## 6. Deploy to Fly.io (`sin` Singapore)

Both apps deploy to Fly.io Singapore (`sin`) pointing at LiveKit Cloud (`ap-south` Mumbai).

### Deploy `agent/` (`sarvam-agent`, private worker + 1GB `/data` volume)
```bash
cd agent
fly launch --no-deploy --copy-config
fly volumes create sessions_data --region sin --size 1
fly secrets set \
  LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... \
  SARVAM_API_KEY=... OPENAI_API_KEY=... GEMINI_API_KEY=... \
  POSTHOG_API_KEY=...
fly deploy
```
*(Do **not** set `DEV_TRACE=1` in production secrets. `agent/fly.toml` intentionally exposes no public HTTP service; `:8082` is reachable only over Fly's private IPv6 `.internal` mesh.)*

### Deploy `web/` (`callback-web`, public Next.js app)
```bash
cd web
fly launch --no-deploy --copy-config
fly secrets set \
  LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... \
  NEXT_PUBLIC_POSTHOG_KEY=...
fly deploy
```

### Pull Production Session Logs Locally
```bash
fly ssh sftp get /data/sessions ./agent/logs/prod_sessions -a sarvam-agent
# Browse them in the local inspector:
uv run --project agent python tools/inspector.py --dir ./agent/logs/prod_sessions
```
