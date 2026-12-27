# Implementation Blockers Tracker — Callback

Dec 27, 2026 · Single tracker for every technical, evaluation, hosting, and design item to review or close before starting `agent/` and `web/` implementation.

> **Status Legend:** `OPEN` (must close before starting build) · `OPEN (NON-BLOCKING FOR BACKEND)` · `RESOLVED IN SPEC` (fixed in [Engineering Spec.md](./Engineering%20Spec.md), verify during build) · `CLOSED`

---

## Summary Table

| # | Blocker | Severity | Status | Owner | Blocking What? |
|---|---|---|---|---|---|
| 1 | LiveKit real voice probe (`04b`) + `gpt-6.2-sol` OpenAI plugin check | **High** | **CLOSED** | User | *(Passed: `1.35s` med via Responses WS)* |
| 2 | 5 scenario win-condition judge flags untested & uncalibrated | **High** | **CLOSED** | User | *(Passed 100%, 66/66, 0 FP)* |
| 3 | Fly.io Mumbai (`bom`) retired for new apps → switch to Singapore (`sin`) | **Medium** | **RESOLVED IN SPEC** | User (CLI check at deploy) | Deployment config (`fly.toml`) |
| 4 | Port `8081` conflict with LiveKit worker health server + multi-process model | **High** | **RESOLVED IN SPEC** | Dev (build verify) | Production deploy stability |
| 5 | Minor un-artboarded secondary UI states ([design_review.md](./design_review.md)) | **Low** | **OPEN (NON-BLOCKING FOR BACKEND)** | Designer / User | Final `web/` polish |

---

## Detailed Blocker Breakdown

### Blocker 1 — Run `04b_livekit_voice_probe.py` (LiveKit SDK + `gpt-6.2-sol` + `350ms` VAD + Real Latency)
- **Status:** **`CLOSED` (Dec 27, 2026)** — Live console call ran cleanly end-to-end with `saaras:v4` (`350ms` VAD), `openai.responses.LLM(model="gpt-6.2-sol", reasoning={"effort": "low"}, store=False)` (persistent WebSocket), and `bulbul:v4-flash` (`ratan_hi_customer_expressive`).
- **Measured results ([04b_livekit_timings.json](../scripts/results/04b_livekit_timings.json)):**
  - Turn 1: `1.55s` · Turn 2: `1.15s` · **Median: `1.35s`** (`user_end -> agent_speak`, excluding `350ms` VAD pause and `~190ms` sync judge).
  - Adding `0.35s` VAD + `0.19s` sync `gemini-decision-2` + `~0.08s` Fly `sin` hop projects **`~1.97s` real end-to-end latency** — **under the `2.0s` target while keeping `judge.apply_mode: sync`!**
- **SDK catch resolved early:** Confirmed `livekit-agents==1.9.7` requires `await session.start(agent=agent, room=ctx.room)` (keyword-only `room=`), synced into [Engineering Spec.md](./Engineering%20Spec.md) §4.1.
- **Refreshed:** [FINAL_DECISION_REPORT.md](../scripts/results/FINAL_DECISION_REPORT.md) and [settings.recommended.yaml](../scripts/results/settings.recommended.yaml) updated via `06_decide.py`.

---

### Blocker 2 — Calibrate & Verify the 5 Scenario Win-Condition Judge Flags
- **Status:** **`CLOSED` (Dec 27, 2026)** — Live run against `gemini-decision-2` passed **100% (66/66 checks, 0 FP, 0 FN, 0 errors)** with median `0.190s` / p95 `0.391s` and wide probability separation (`min_pos_prob`: `0.805–0.984` vs `max_neg_prob`: `0.019–0.162`).
- **Artifacts updated:** [02_judge_win_conditions.json](../scripts/results/02_judge_win_conditions.json), [judge_tuned_thresholds.json](../scripts/results/judge_tuned_thresholds.json), [FINAL_DECISION_REPORT.md](../scripts/results/FINAL_DECISION_REPORT.md), and [settings.recommended.yaml](../scripts/results/settings.recommended.yaml) (all **20 thresholds** now locked).

---

### Blocker 3 — Fly.io Mumbai (`bom`) Retired for New Apps → Pivot to Fly Singapore (`sin`)
- **Status:** `RESOLVED IN SPEC` (Fly account + card on file confirmed; run `fly platform regions` when setting up `fly.toml`). Architecture, [Engineering Spec.md](./Engineering%20Spec.md), and [system-architecture.svg](./diagrams/system-architecture.svg) are updated to **`sin` (Singapore)**.
- **Evaluation of dev's finding:** **100% confirmed.** Fly.io consolidated new app deployments to 6 global regions (`sin`, `nrt`, `fra`, `lhr`, `iad`, `sjc`) and no longer offers `bom` (Mumbai) for new apps.
- **Why Fly Singapore (`sin`) is the right pick:**
  - Keeps **0s cold start** warm Python worker, **1GB persistent Volume** (`/data/sessions`), and **private `.internal:8082` debrief fallback** between `web` and `agent` inside Fly's `\$5/mo` personal free allowance.
  - **Latency impact:** Browser ↔ LiveKit Cloud Mumbai (`ap-south`) is unchanged. LiveKit `ap-south` ↔ Fly `sin` adds `~30–40ms` one-way (`~60–80ms` round-trip) plus `~40–60ms` to Sarvam, partially offset by fast Singapore peering to OpenAI (`gpt-6.2-sol`) and Google (`gemini-decision-2`). Net turn impact is `~+60–100ms` — acceptable and vastly better than 10–20s cold starts on LiveKit free managed workers or 30–50s sleep delays on Render/Koyeb.
  - *(Note: Hosting `web` on Cloud Run Mumbai `asia-south1` or Cloudflare Workers would break Fly `.internal` private networking to `agent`'s Volume, requiring public auth'd HTTP exposure instead. Keeping both `web` and `agent` on Fly `sin` is much cleaner.)*
- **Exact step to close:**
  ```bash
  # Confirm `sin` is available on your Fly account (install flyctl first if not installed locally)
  fly platform regions
  ```
- **Exit criteria:** Confirm `sin` appears as available for your Fly account (and confirm you have a card on file if using Fly's `\$5/mo` personal allowance rather than the 7-day `\$1` trial).

---

### Blocker 4 — Port `8081` Double-Use with LiveKit Worker Health Server & Multi-Process Lifecycle
- **Status:** `RESOLVED IN SPEC` (must be verified in local `start` mode during implementation).
- **Evaluation of dev's finding:** **100% confirmed — critical catch.**
  1. LiveKit Agents Python worker runs a built-in HTTP health server on port **`8081`** in production (`start` mode), while using port `0` in `dev` mode — so binding our debrief reader to `:8081` would pass local `dev` testing and crash on `fly deploy` (`Address already in use`).
  2. LiveKit spawns a **separate child process per call**, so starting the debrief HTTP server inside `entrypoint()` (or `prewarm()`) would collide across concurrent calls and vanish when calls exit.
- **Resolution locked in [Engineering Spec.md](./Engineering%20Spec.md) & [system-architecture.svg](./diagrams/system-architecture.svg):**
  - Move the private debrief HTTP reader (`store.py`) to **port `8082`** (`[::]:8082`, unexposed in `agent/fly.toml`, `AGENT_INTERNAL_URL=http://sarvam-agent.internal:8082`, `DEBRIEF_HTTP_PORT=8082`).
  - Start the `:8082` HTTP server **once in `main.py`'s main supervisor process** (daemon thread under `if __name__ == "__main__":`, before `cli.run_app(WorkerOptions(...))`).
- **Verification criteria during build:** Run `python -m agent.main start` locally and confirm `GET http://127.0.0.1:8081/` returns LiveKit health `200 OK` while `GET http://127.0.0.1:8082/sessions/<id>` serves `record.public` across multiple concurrent/sequential calls.

---

### Blocker 5 — Designer Clarifications on Secondary Un-Artboarded States
- **Status:** `OPEN (NON-BLOCKING FOR BACKEND)` — Tracked in [docs/design_review.md](./design_review.md).
- **Summary:** Only a few secondary states lack dedicated artboards (End-call confirmation sheet styling, 2-line mic/reconnect error wrapping & `Call again`/`Home` button polarity, empty-moments spacing, desktop container frame after Welcome).
- **Exit criteria:** Share [docs/design_review.md](./design_review.md) with designer and note quick replies before polishing `web/` (or let engineering apply the sensible defaults already outlined in `design_review.md`).

---

## Closed / Non-Blocking Items (Tracked for Completeness)

| Item | Status | Notes |
|---|---|---|
| **App Name (`Callback`)** | `CLOSED` | Finalized on wireframes & synced into [Engineering Spec.md](./Engineering%20Spec.md) + diagrams. |
| **Waiting Screen UX (`#artboard-6f80a9f9f307`) & 4–5s Debrief Sync** | `CLOSED` | Plain white continuous ring (`85%` in `3s`), up to 3 face switches (`~0.9s` each), `0.4s` ring close + `0.9s` morph, `waitFaces` RPC payload, `2.5s` last-turn thought cap, `8s` HTTP fallback poll trigger. |
| **Debrief Model (`gpt-6.3-astra`) & Dropping Anthropic** | `CLOSED` | Replaced all Opus references with `openai:gpt-6.3-astra` (`effort=medium`, `max_output_tokens >= 4096`); removed `ANTHROPIC_API_KEY`. |
| **Rules & STT Edge Cases** | `CLOSED` | Added `judge.conflict_rules`, `real_distress` / `off_topic` rules, `net_delta == 0` non-red guard, `thought.py` `{"heard","means","decided"}` schema, trick slug normalization, Hindi number words, clock-time filter (`4:00`), and transliteration name cleanup (`Mira→Meera`, `paapa→Papa`, `Rs.→₹`). |
| **4 Trick MP4 Videos** | `NON-BLOCKER` | User building MP4s in parallel; `web/` will support MP4 + static poster fallback cleanly. |
| **Character Portraits (3×6 faces + Aditi/Rohan)** | `NON-BLOCKER` | Will be extracted/authored as clean React SVGs directly from the live wireframes canvas during `web/` build. |
| **Provider API Keys** | `CLOSED` | User confirmed all required keys (`SARVAM`, `OPENAI`, `GEMINI`, `LIVEKIT`, `POSTHOG`) are configured. |
