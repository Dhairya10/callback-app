# Post-Test Root Cause Analysis & Fix Plan — Callback

Dec 27, 2026 · Deep evaluation of all 3 live test calls:
- **The Raise (Meera):** `sess_01MAV21SDD7W30K2TYRHC2HRWH` (128s, 6 turns, ended manually)
- **Papa and the Startup:** `sess_01MAV279T56SE9MT9NGMNWBRK7` (181s, 12 turns, ended manually)
- **The Bangalore Deposit (Mr. Murthy):** `sess_01MAV2DJ4WT8TAXAZMVMQ19Z0K` (169s, 10 turns, deal ₹1,60,000)

> **Status:** Root-cause analysis & proposed plan only. **No code changes have been made yet** — awaiting review & approval of each decision (especially Section 2's architecture choice).

---

## Executive Summary

Every single failure you hit during testing traces directly to a concrete bug or architectural mismatch verified in the `.events.jsonl` call logs:

| # | Symptom Observed | Verified Root Cause | Severity |
|---|---|---|---|
| **1** | Numbers pronounced in Hindi even in English calls | `sarvam.TTS` hardcoded `target_language_code="hi-IN"` for all 3 scenarios ([agent/main.py:408](../agent/main.py#L408)) | **Critical** |
| **2** | Clues & hidden facts handed out on Turn 1–2 unprompted | System prompt + `[PRIVATE GAME STATE]` mention the exact clue from Turn 0; Murthy's sheet also leaks `"haven't inspected"` & he volunteers walkthrough on T2 | **Critical** |
| **3** | Rigid/over-complicated feel + judge misfires | `gemini-decision-2` fired false flags (`"Okay, thanks. Bye."` → `answer_for_boss=0.77`), missed valid empathy (`"chinta"` → `label_feeling=0`), froze Papa at `trust=37` for 12 turns, and added `220–766ms`/turn | **High (Design Call)** |
| **4** | Call didn't disconnect after `"Bye"` (Raise & Papa) | `rules.py` has **zero** goodbye/walk-away exit path; only `accept_offer`, `abusive`, `patience=0`, or `600s` end calls | **Critical** |
| **5** | Silence filler repeated the same phrase forever (`"Take your time."` ×5) | `session.say(go_quiet)` triggers `agent_state_changed → listening`, which re-arms `timers.on_agent_listening()` in an infinite self-triggering loop (and overwrites `turn.npc_raw`!) | **Critical** |
| **6** | Papa repeated `"नौकरी मत छोड़ो"` in 10/12 turns & every NPC spammed `"Rohan"` | **Two bugs:** (a) `guard.py` matched bare `"resign"` while missing `"मत"` in `REFUSAL_OR_QUESTION_RE`, falsely blocking Papa's own refusals on T1/T2/T3/T5 and replacing them with `"बेटा, नौकरी मत छोड़ो।"`! (b) `"Rohan"` appears 4× in the system prompt with no name-frequency cap | **Critical** |
| **7** | No calling ringtone before agent picks up | No audio plays during `status === "calling"` in `useCallSession.ts` | **Medium** |
| **8** | Zero small talk / abrupt jump into negotiation | Canned `opens` lines skip greeting/context-setting; prompt lacks conversational warm-up pacing | **Medium** |
| **9** | Debrief text too large + inconsistent growing thought sizes | `.moment-quote` is `25px/33px` and thought chain scales `18px → 21px → 26px` in [web/app/globals.css](../web/app/globals.css#L1017-L1069) | **Medium (UX)** |

---

## Detailed Root-Cause Evaluation

### 1. Why All Characters Pronounced Every Number in Hindi

**Evidence from logs:**
- In both **Meera** (`sess_01MAV21SDD7W30K2TYRHC2HRWH`) and **Mr. Murthy** (`sess_01MAV2DJ4WT8TAXAZMVMQ19Z0K`), you spoke **100% English**, and `gpt-6.2-sol` generated **100% English text** (e.g., `"I’m returning ₹1,20,000 after ₹35,000 for painting..."`, `"5% is what everyone’s getting this year"`).
- Yet `bulbul:v4-flash` read every single digit in Hindi (*"एक लाख बीस हज़ार"*, *"पाँच प्रतिशत"*).

**Root Cause:**
1. In [agent/main.py:404-411](../agent/main.py#L404-L411), `sarvam.TTS` is initialized with `target_language_code="hi-IN"` unconditionally for **every** scenario:
   ```python
   tts = sarvam.TTS(
       model=settings.voices.model,
       speaker=settings.voices.speaker_for(scenario.id),
       target_language_code="hi-IN",  # Forces Hindi number normalization even on pure English!
       ...
   )
   ```
   When `target_language_code="hi-IN"`, Sarvam's TTS text normalizer converts all digits (`5%`, `₹47,000`, `20%`) into Hindi spoken words regardless of the surrounding English prose.
2. In **Papa** (`papa.yaml`), the opening line is hardcoded in Hindi and the prompt forces Devanagari Hindi words (`पाँच-छह महीने`, `बारह महीने`, `पाँच साल`), so even if a player starts in English, Papa forces Hindi immediately.

**Verified SDK Capability & Proposed Fix:**
- Checked `livekit-plugins-sarvam==1.9.7`: `sarvam.TTS` supports `target_language_code="en-IN"` (in fact, `en-IN` is the SDK default!) **and** exposes `tts.update_options(target_language_code=...)` dynamically mid-session.
- **Fix:**
  1. Default `target_language_code="en-IN"` at call start for **all 3 scenarios** (or per-turn language matching).
  2. Switch `target_language_code="hi-IN"` **only** when the player actually initiates Hindi/Hinglish (detected via Devanagari characters or Hindi words in the user's STT transcript) AND switch back to `"en-IN"` when replying in pure English.
  3. Instruct the LLM: *"Match the player's language. Default to Indian English if the player speaks English; only switch to Hinglish/Hindi if the player initiates Hindi. Always write numbers as digits (e.g., `5%`, `12 months`, `₹47,000`), never spelled out in Hindi words unless speaking full Hindi."*
  4. Start Papa's opening line in warm neutral English/light Indian English (or match player's language after a short neutral `"Hello? Rohan?"`), rather than forcing full Hindi before the user speaks a word.

---

### 2. Characters Handing Over Clues/Secrets on a Platter + Gameplay Architecture Evaluation

#### 2A. Exact Trace Proof of Premature Leaks
- **Meera — Turn 2** (you had only said `"Hey hi Meera. Yes, I wanted to connect regarding."` + `"That only."`):
  > `"Of course, Rohan. Right now, 5% is what everyone’s getting this year, and it’s not only up to me. But tell me what you had in mind."`
- **Papa — Turn 1** (your very first sentence):
  > `"रोहन, इतनी अच्छी नौकरी कौन छोड़ता है? बिज़नेस में क्या होता है, मुझे पता है—एक paying customer से घर कैसे चलाओगे? बेटा, नौकरी मत छोड़ो।"`
- **Mr. Murthy — Turn 1** (you had literally only said `"Yes, Mr. Murthy."`!):
  > `"See, Rohan, I’m returning ₹1,20,000 after ₹35,000 for painting as agreed, ₹8,000 for cleaning, and ₹47,000 for repairs. I haven’t looked yet, but bachelor flat, no? Last tenant, I trusted. See what happened."`
- **Mr. Murthy — Turn 2** (you asked `"Okay, what do you expect from me?"`):
  > `"Just clear out your things and keep the keys ready, Rohan. Let me know when you’re handing over, no? We’ll walk through the flat together."` *(Volunteered the win-condition walkthrough himself!)*

**Root Cause (3 compounding prompt bugs):**
1. Every scenario's `character_sheet` ([raise.yaml](../agent/scenarios/raise.yaml), [papa.yaml](../agent/scenarios/papa.yaml), [deposit.yaml](../agent/scenarios/deposit.yaml)) unconditionally tells the LLM from Turn 0: *"Drop the clue '...' naturally in passing."*
2. `build_private_note()` ([agent/rules.py:557](../agent/rules.py#L557)) repeats `Clue ("..."): not mentioned yet.` right inside the Turn 1 private note — making the LLM treat it as a checklist item to blurt out immediately!
3. Hidden leverage facts (`"You haven't actually inspected the flat yet"` in `deposit.yaml`) were placed directly in the base character sheet without an instruction to **withhold them until challenged**, so Murthy confessed on Turn 1 unprompted.

#### 2B. Honest Evaluation: Have We Over-Complicated Gameplay? Do We Need `gemini-decision-2` + `rules.py`?

Looking objectively at all 3 real call logs, the current `gemini-decision-2` + `rules.py` architecture caused **four real-world friction points**:

1. **Judge misfires & blind spots in real speech:**
   - Meera T6: `"Okay, thanks. Bye."` → Judge fired `answer_for_boss = 0.77` (completely wrong!).
   - Deposit T9: `"Sure, sure, I'll come this Sunday only."` → Judge fired `ask_itemized_repairs = 0.65` (wrong!).
   - Papa T7: `"काफी चिंता है उस चीज को लेके..."` (explicitly naming Papa's worry!) → Judge scored `label_feeling < 0.35`, giving `+0` trust!
   - Deposit T4: `"Okay, can you give me a breakdown of?"` → Judge scored `ask_how_what = 0.44` (missed `0.50` threshold by `0.06`).
2. **Spreadsheet-rigid gating kills natural momentum:**
   - On **Papa**, you stayed calm, thoughtful, and asked great open questions for **12 turns (3 minutes)** — yet because `trust` started at `25` and only ticked up `+6` twice (`25 → 37`, still below `45`), `limit` stayed frozen at `"Naukri mat chhodo"` for the **entire call**, and when you asked `"आपको business की इतनी knowledge कैसे है?"` on Turn 9 (`ask_about_clue = 0.67`), Papa brushed you off because `37 < 45`!
   - On **Meera**, when you asked about the clue on Turn 3 (`ask_about_clue = 0.97`), it didn't unlock because `trust` was `40 < 45` — even though *Meera herself* had just dropped the clue on Turn 2!
3. **Split-brain between LLM and code:**
   - The LLM understood the conversation ended (`"Thanks for your time, Rohan. Take care."`, `"ठीक है, बेटा, bye।"`), while `rules.py` didn't know because no judge flag existed for goodbye/walk-away.
4. **Latency cost:**
   - Synchronous `gemini-decision-2` added `214ms–766ms` before the LLM could even start thinking on every single turn.

#### Architecture Variants We Can Evaluate (A/B Testable!)

| Variant | How It Works | Pros | Risks / Trade-offs |
|---|---|---|---|
| **Variant A — Pure LLM + Function Tools (No Judge, No Score Math)** | Give `gpt-6.2-sol` (or `gpt-6.3-astra`) the full character persona, explicit **earned-progression guidelines** (when to soften, when to reveal deeper motive, never cave on Turn 1–2, exact bounds), and 2–3 LiveKit `@function_tool` calls: `end_call(outcome, agreed_deal, headline, reason)` and optional `update_state(offer, mood)`. Keep **Debrief (`gpt-6.3-astra`)** + **Post-call thoughts** independent at the end (or generated cleanly from the full transcript!). | **Most natural conversation** by far; `-300ms` to `-500ms` faster per turn; zero judge misfires; character naturally handles small talk, nuance, Hindi/English switching, and goodbyes; dramatically simpler codebase (~60% less moving parts). | LLM could be slightly too generous or too stubborn across runs until prompt resistance is tuned; `wait_faces` & debrief moments come from the debrief model (or lightweight turn tags) rather than rigid point deltas. |
| **Variant B — LLM + Tool-Driven Lightweight Guardrails (No Judge Model)** | Same natural LLM + function tools (`propose_or_agree_deal`, `end_call`), **no `gemini-decision-2`**, **no 0–100 trust/patience math**. Lightweight Python guardrails only enforce hard invariants: (a) cannot unlock final win deal before `>= 3` substantive player turns (prevents Turn-1 caving), (b) deterministic `Result` color & headline mapping from `agreed_deal` / `end_reason`, (c) max call duration & silence cap. | Best of both worlds: **natural human conversation + `-350ms` latency savings + zero judge bugs**, while preventing Turn-1 sycophancy and guaranteeing exact `Result` screens & call disconnection. | Still relies on LLM judgment for *when* a player earned the concession (requires 2–3 test calls to calibrate prompt firmness). |
| **Variant C — Keep `gemini-decision-2` + `rules.py`, Fix All Bugs** | Keep current 20-flag judge & trust/patience math, but add `end_conversation` flag, loosen trust thresholds, fix Papa guard regex, gate clue drop until Turn 3+, fix silence loop. | Strict deterministic math & repeatable numeric tuning. | Keeps the `250–750ms` judge latency tax, ongoing false positives/negatives in real speech, and "video game threshold" rigidity. |

> **Recommendation:** Build **Variant B (LLM + Tool-Driven Lightweight Guardrails, no Judge)** as the primary engine — AND optionally keep an `ENGINE_MODE=llm_tools | rules_judge` switch in `agent/settings.yaml` so you can literally run the exact same scenario back-to-back in both modes during testing and hear which one feels better!

---

### 3. Why 2 of 3 Calls Never Disconnected After Saying "Bye"

**Exact Evidence from Logs:**
- **Raise (`sess_01MAV21SDD7W30K2TYRHC2HRWH`, Turn 6 at `79.9s`):**
  - You: `"Okay, thanks. Bye."`
  - Meera (`80.9s`): `"Thanks for your time, Rohan. Take care."`
  - Call remained open for **51 more seconds** until you manually hung up at `132.2s`.
- **Papa (`sess_01MAV279T56SE9MT9NGMNWBRK7`, Turn 12 at `165.5s`):**
  - You: `"ठीक है बाबा, bye."`
  - Papa (`166.5s`): `"ठीक है, बेटा, bye। अपना ख़याल रखना, रोहन।"`
  - Call remained open until you manually hung up at `183.9s`.

**Root Cause:**
1. `rules.py` only transitions `phase → ENDED` on:
   - `abusive == True`
   - `patience == 0`
   - `CLOSING_FINAL_REPLY` (entered **only** if `accept_offer == True` or player proposes an amount within `limit`)
   - `600s` timer expiry
2. There is **no mechanism** for either the player or the character to end a call via mutual farewell / walking away without a deal (`"Bye"`, `"Take care"`, `"We'll talk later"`).
3. **Clean Fix (works in both Variant A/B and Variant C):**
   - Give the character LLM a LiveKit **`@function_tool` `end_call(end_reason, agreed_deal)`** that it invokes immediately after delivering its closing line whenever: (a) a deal is mutually confirmed, (b) the player says goodbye / walks away, or (c) the character loses patience and hangs up.
   - Wait for the farewell TTS audio to finish playing (`session.say` / current speech playout complete), then automatically call `end_call_flow(...)` so the call hangs up cleanly 1–2 seconds after `"Take care"` / `"Bye"`!

---

### 4. Unnatural Silence Filling — Repeating the Exact Same Phrase Forever

**Exact Evidence from Logs (`sess_01MAV21SDD7W30K2TYRHC2HRWH`):**
```text
[ 80.9s] T6 LLM: 'Thanks for your time, Rohan. Take care.'
[ 91.1s] TIMER check_in_8s go_quiet -> 'Take your time.'
[100.2s] TIMER check_in_8s go_quiet -> 'Take your time.'
[109.2s] TIMER check_in_8s go_quiet -> 'Take your time.'
[118.1s] TIMER check_in_8s go_quiet -> 'Take your time.'
[127.1s] TIMER check_in_8s go_quiet -> 'Take your time.'
```
And on **Papa (`177.8s`)**, 11 seconds *after* Papa said `"ठीक है, बेटा, bye। अपना ख़याल रखना, रोहन।"`, the timer fired `"क्या हुआ? कुछ बोलो."`!

**Root Cause (2 bugs in [agent/timers.py](../agent/timers.py) + [agent/main.py](../agent/main.py)):**
1. **Infinite self-retriggering loop:** When the 8s silence timer calls `session.say(fixed_lines["go_quiet"])`, LiveKit transitions `agent_state` to `speaking` and then back to `listening` (~1s later). Our `@session.on("agent_state_changed")` handler sees `"listening"` and calls `timers.on_agent_listening()` **all over again** — launching an endless 8-second loop of the exact same static string!
2. **Overwriting `turn.npc_raw`:** Because `session.say(...)` routes through `tts_node` while `self._current_turn` still points to the last user turn, `"Take your time."` overwrote Meera's real Turn 6 reply in `sess_*.json` (and `"क्या हुआ? कुछ बोलो."` overwrote Papa's real Turn 12 goodbye!).
3. **Static phrase ignores context:** Hardcoding one canned string (`"Take your time."`) makes no sense after a goodbye or mid-argument.

**Proposed Fix:**
1. Track `_consecutive_silences` in `CallTimers`, incremented on each timer fire and **reset ONLY when `on_user_started_speaking()` fires** (never when the agent finishes a silence nudge).
2. **Hard stop & progressive natural escalation (max 2 nudges, then hang up):**
   - **Silence #1 (`~10s`):** Generate a short **context-aware** 1-sentence check-in via `session.generate_reply(instructions="The caller has been quiet for 10 seconds. Say one brief, natural, in-character check-in based on what was just discussed (do not repeat previous check-ins).")` — e.g., *"Still thinking it over?"* or *"Hello, still there?"*.
   - **Silence #2 (`~22s` total silence):** Generate a brief wrap-up nudge (*"Hey, I might have to drop if you're busy — should we pick this up later?"*).
   - **Silence #3 (`~35s` total silence):** Character says a quick natural goodbye and **automatically ends the call** (`end_call_flow("no_response")`). Never loops again.
3. Guard `tts_node` so timer/system announcements never overwrite `self._current_turn.npc_raw`.

---

### 5. Papa Repeating `"नौकरी मत छोड़ो"` Every Turn + Name Spam (`"Rohan"`) Across All 3 Calls

#### 5A. Why Papa Said `"नौकरी मत छोड़ो"` in 10 of 12 Turns (Smoking-Gun Regex Bug!)
Look at the actual `GUARD BLOCKED` log lines from `sess_01MAV279T56SE9MT9NGMNWBRK7.events.jsonl`:
```text
[11.4s] T1 GUARD BLOCKED unauthorized_papa_deal one_year
  orig = 'शर्मा जी का बेटा settle हो गया, और तुम सोमवार को resign करने चले हो!'
  safe = 'बेटा, नौकरी मत छोड़ो।'

[30.3s] T2 GUARD BLOCKED unauthorized_papa_deal one_year
  orig = 'सोमवार को resign मत करो, बेटा।'
  safe = 'बेटा, नौकरी मत छोड़ो।'

[49.3s] T3 GUARD BLOCKED unauthorized_papa_deal one_year
  orig = 'सोमवार को resign मत करो, नौकरी रखते हुए पहले दो-तीन और customers लाकर दिखाओ।'
  safe = 'बेटा, नौकरी मत छोड़ो।'

[80.8s] T5 GUARD BLOCKED unauthorized_papa_deal one_year
  orig = 'मेरे हिसाब से, रोहन, सोमवार को resign मत करो।'
  safe = 'रोहन, नौकरी मत छोड़ो।'
```
**Root Cause ([agent/guard.py:55-68](../agent/guard.py#L55-L68)):**
- `PAPA_ONE_YEAR_AGREE_RE` matched the bare word **`resign`** (`\b(?:...|resign)\b`).
- `REFUSAL_OR_QUESTION_RE` did **not** include the Hindi negation word **`मत`** (*"don't"*)!
- So every time Papa naturally said *"सोमवार को resign मत करो"* (*"Don't resign on Monday"*) or *"तुम resign करने चले हो!"*, `guard.py` **falsely treated Papa's own refusal as an unauthorized deal**, deleted his natural reply, and replaced it with `"बेटा, नौकरी मत छोड़ो।"` on Turns 1, 2, 3, and 5!
- Worse: those 4 forced repetitions sat in Papa's own chat history, so `gpt-6.2-sol` copied the pattern and kept repeating `"नौकरी मत छोड़ो"` on Turns 4, 7, 8, 9, and 11 as well!

#### 5B. Why Every Character Spammed `"Rohan"` on Practically Every Single Turn
- **Meera:** 5 of 6 turns contained `"Rohan"`
- **Papa:** 11 of 12 turns contained `"रोहन"` (often paired with `"बेटा"` in the same sentence!)
- **Mr. Murthy:** **9 of 9 turns** contained `"Rohan"` (`"See, Rohan..."`, `"Just clear out..., Rohan."`, `"I’m returning..., Rohan."`, `"Yes, Rohan..."`, `"Fair question, Rohan."`, `"Okay, Rohan..."`, `"You’re welcome, Rohan."`, `"Sunday is fine, Rohan..."`)

**Root Cause ([agent/config.py:300-318](../agent/config.py#L300-L318)):**
- `build_character_system_prompt()` mentions `"Rohan"` 3–4 times (`Player character: Rohan (रोहन)`, `character_variants["rohan"]` sample quotes containing `"Rohan"`, and `GENDER RULE: Always address the player as male (Rohan)`) with **zero instruction** against overusing the name. LLMs heavily anchor on repeated proper nouns in system prompts unless explicitly told not to.

**Proposed Fix:**
1. Fix (or remove if switching to Variant B) `PAPA_ONE_YEAR_AGREE_RE` so it only checks actual *permission* phrases and recognizes `"मत"`, `"नहीं"`, `"ना"`, `"don't"`, `"mat"`.
2. Add explicit naturalness rule in the character prompt: *"Use the player's name sparingly — at most once at the greeting and maybe once later in the call. Do NOT say their name in every reply, and do NOT repeat the same stock phrase back-to-back."*

---

### 6. Missing Calling Ringtone Before Call Connects

**Root Cause:**
- In [web/hooks/useCallSession.ts](../web/hooks/useCallSession.ts), when `status` transitions to `"calling"` (`"Calling…"`), there is zero audio playback while waiting for `/api/token` + LiveKit connection + agent pickup (typically 2–4 seconds).

**Proposed Fix:**
1. Add a clean `/audio/ringtone.mp3` path in `web/public/audio/ringtone.mp3` (generate a realistic Indian/standard dual-tone ringback placeholder right away using Python/Web Audio fallback, so it works out-of-the-box AND you can drop in your own custom `ringtone.mp3` anytime without code changes).
2. Start looping playback immediately inside `startCall()` (within the user's button-tap gesture so iOS Safari & Chrome allow audio) when `status === "calling"`.
3. Immediately stop and reset the ringtone on `call_started` RPC, first remote audio track playback, or any error/end state so it never overlaps with the character's `"Hello"`.

---

### 7. No Small Talk / Abrupt Jump Straight Into Negotiation

**Root Cause:**
- All three `fixed_lines.opens` launch immediately into confrontation (`"So, I saw your message about your salary"`, `"अब बताओ, ये नौकरी छोड़ने का क्या चक्कर है?"`, `"See, I will be very frank with you"`), and Turn 1 prompts immediately lay out numbers + objections + clues in one breath.

**Proposed Fix:**
1. **Warm, realistic phone openings (`opens`):**
   - **Meera:** `"Hey Rohan, thanks for calling back! Hope your week’s been going okay — got a couple minutes to catch up?"` (then naturally bridges into the salary message once the player replies).
   - **Papa:** `"Hello Rohan, beta! How are you doing? Everything okay there?"` (starts natural and warm before reacting to the startup/job topic once it comes up, or gently asking *"I saw your message earlier — what's going on?"* on Turn 2).
   - **Mr. Murthy:** `"Hello Rohan! How are you doing, packing all going smoothly? Thanks for calling back."` (lets the player say hi before easing into the deposit handover).
2. **Pacing rule in system prompt:**
   - *"This is a real phone call, not a debate transcript. Match the caller's pace: reciprocate brief small talk for 1–2 exchanges before getting into numbers or pushback. Never dump all your objections, numbers, or hints in a single reply — let things unfold organically across turns."*

---

### 8 & 9. UX — Debrief Font Size Too Big & Inconsistent Thought Chain Sizes

**Current CSS ([web/app/globals.css:1017-1069](../web/app/globals.css#L1017-L1069)):**
- `.debrief-h1`: `34px / 1.05`
- `.moment-quote`: `25px / 33px` (wraps long spoken quotes into 5–6 giant lines on a 390px screen)
- `.thought-step-1`: `18px / 25px` (`padding-left: 0`)
- `.thought-step-2`: `21px / 28px` (`padding-left: 18px`)
- `.thought-step-3`: `26px / 33px` (`padding-left: 46px` — bigger than the quote itself!)

**Proposed Clean Typography Scale:**
- `.debrief-h1`: **`26px / 1.12`** (compact, balanced next to the `64px` avatar)
- `.moment-quote`: **`19px / 26px`** (Newsreader — crisp, readable, still distinct from thoughts)
- `.thought-step-1`, `.thought-step-2`, `.thought-step-3`: **all unified at `15.5px / 22px`** (Newsreader italic), differentiated cleanly via:
  - Progressive indentation: `0px` → `16px` → `32px` (with the `↳` arrow on steps 2 & 3)
  - Progressive color: `#9E9E99` (step 1) → `#D2D2CE` (step 2) → mark color `#7BD88F` / `#F2827C` / `#F2C46D` (step 3)
- Slightly tighten `.debrief-sheet` gap (`34px` → `26px`) and `.moment-block` gap (`14px` → `10px`) so all 3 moments scan comfortably on mobile.

---

## Decisions Needed Before Execution

Please review and let me know your call on these **3 choices** so I can implement everything cleanly in one pass:

1. **Conversation Engine Variant (Section 2B):**
   - **Option 1 (Recommended):** Switch to **Variant B (LLM + Function Tools + Lightweight Guardrails, no `gemini-decision-2` judge)** AND keep an `engine.mode: llm_tools | rules_judge` flag in `agent/settings.yaml` so you can A/B test both variants side-by-side anytime!
   - **Option 2:** Go **Variant A (Pure LLM + Function Tools)** directly with minimal guardrails.
   - **Option 3:** Keep **Variant C (`gemini-decision-2` + `rules.py`)** and only fix the bugs above.
2. **Default Language Behavior (Section 1):**
   - Confirm: **All 3 characters (including Papa) start in Indian English (`en-IN`)** and only switch to Hindi/Hinglish (`hi-IN`) if the user speaks Hindi first? *(Or should Papa specifically still speak Hinglish while Meera & Mr. Murthy default to `en-IN`?)*
3. **All Other Fixes (Sections 3–9):**
   - Auto-disconnect on goodbye/walk-away, contextual silence check-in with max-2 hard stop, fix Papa's guard & name spam, add `/audio/ringtone.mp3` placeholder + playback, add warm small-talk openings & pacing, and update Debrief typography (`19px` quotes, uniform `15.5px` indented thoughts). Any tweaks to these before I execute?
