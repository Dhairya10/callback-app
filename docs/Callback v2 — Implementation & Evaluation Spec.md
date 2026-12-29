# Callback v2 — Implementation & Evaluation Specification

**Dec 28, 2026 · Engineering-Ready Blueprint Aligned 1:1 with the Final 44-Artboard Wireframes**

This specification is the complete engineering blueprint for updating **Callback** from v1 to **Callback v2**, aligned verbatim against all **44 artboards** and **48 designer notes** in the final [Callback v2 Wireframes (`Build now`, `#page-ad8469206456`)](https://claude.ai/artifact/31W8o9yDTw3BPqTKAyCtKV#page-ad8469206456) and [callback-v2-gameplay.md](./callback-v2-gameplay.md).

> [!TIP]
> **Incremental Ship Safety (Note `s0`):**
> Build and verify the 3 built-in characters (**Meera**, **Papa**, **Rajesh**) end-to-end first, then layer on **Create your own character** (`Someone else?`). Nothing in the core call, outcome, or debrief pipeline depends on `Someone else?`, so hiding that single `64px` row on `Home` is a clean feature-flag boundary (`NEXT_PUBLIC_ENABLE_CUSTOM_CHARACTERS=1`, default enabled once verified).

---

## 1. Executive Summary: v1 → Final v2 Architecture Diff

| Dimension | Existing v1 App (`web/` + `agent/`) | Final v2 App (44 Wireframe Artboards) |
|---|---|---|
| **Core Model** | **Topic-first missions:** 3 fixed backstories, WhatsApp chat lore, hardcoded numeric targets | **Character-first rehearsal room:** Each person is open to any topic fitting who they are; zero pre-call lore, zero locked secrets to unlock |
| **Player Identity** | Pick fictional persona (**Aditi** or **Rohan**) in `sessionStorage` | **You are yourself:** `What’s your name?` (`<= 20` chars) + `Pick your avatar` (Woman `#2B4166` / Man `#4A3A66` / `Skip` `#33332F` initial), saved in `localStorage` & editable from `Home` |
| **`Home` Screen** | WhatsApp Inbox (`Meera`, `Papa`, `Mr. Murthy`) → 4-bubble chat history | **Stacked Character Panels:** `Meera (HR)` `#3B4A5E` → `Papa` `#51435A` → `Rajesh (Boss)` `#564E49` + `64px` `#262624` **`Someone else?`** row + fixed `60px` `#45689E` Tricks bar. Saved custom characters (`#35525A`) sit newest-first at the top (`180px` panels). Subtitles describe **what the person is like**, never a topic |
| **Create Your Own Character** | Not present | **Voice-Only LiveKit Intake Call (`#262624`):** A start screen with a green call button, then no countdown or ringing; a dedicated warm, nameless friend voice speaks first (`"So, who do you want to talk about?"`). Screen shows **only the app's spoken line** + 5 white audio bars + red End (`2s` thinking pause wait, max 6 easy questions). Early End preserves even half-sentences → opens **`CreateReview`** (`#35525A` code-assigned avatar from **36 drawn SVGs**, editable via Pencil `CreateEdit`) |
| **Call Entry & Live Call** | Immediate mic prompt; static `listening` face; `[Chat]` + `[End]`; 10-min cutoff | **3s cancelable `Countdown` (`3 → 2 → 1`)** before mic prompt/ringtone; **one still portrait** during the call, and random expressions (all **54 SVGs** drawn: 18 built-in + 36 custom) while the AI reads it afterwards; **`End` is the only button**; **no time limit** |
| **Gameplay & Earning `Green`** | `gemini-decision-2` 20-flag judge + `rules.py` 0–100 point math + `guard.py` rupee/% rewriter | **Unified Character Sheet** (`gpt-6.2-sol`): their own greeting, distinct `what_moves_them` lever, 3 ambient `life_facts`, and a **realistic `authority_ceiling`**. The character runs the conversation and decides for itself when it has been convinced (§3.2) |
| **Result (`<= 40c`) & Thoughts** | Hardcoded numeric table & hang-up headlines (`"Papa hung up."`) | **Green** (*specific agreement within authority*), **Amber** (*polite brush-off, main thing still open, **or no ask made***), **Red** (*refused or caller caved*). The result always matches what was said on the call: one AI request reads the whole transcript after it ends (§4). AI writes `<= 40-char` headline in caller's own numbers/words; **never says who hung up**. Holds `#0A0A0A` `"Call ended · MM:SS"` until ready. Created characters also get **`"Not quite like {Name}? / Add more about her"`** on `Thoughts` |

### 1.1 Gameplay Decisions (Dec 28 review)

These win wherever the wireframe notes or [callback-v2-gameplay.md](./callback-v2-gameplay.md) still say something else.

| Topic | Decision | Older wording it replaces |
|---|---|---|
| **Opening line** | `"So, who do you want to talk about?"` | `CreateOpen`, note `sc1` |
| **Who runs the call** | The character does. No steps, no private notes, no counts ([why](./conversation_flow_rca.md)). Code handles only silence, lost connections and one nudge at 20 minutes | The five beats in `k1`, `k2` |
| **Greeting and language** | They write their own hello for each call, in English, then answer in the language the caller is using right now: Hindi gets Hindi, English gets English | First lines in `g1` |
| **Earning a yes** | They change their mind only when something really gets through to them, and that is their call. Repeating "please" shouldn't win. A brush-off is optional | `k1` |
| **One bad line** | The first hurtful line makes them go cold, and it can be repaired. Hurting them again is a no | — |
| **Result matches the call** | It is judged from what was actually said, and never changed afterwards | — |
| **Getting less than you asked** | Agreed to something specific = Green. Main thing still open = Amber. Accepting what you'd have got anyway = Red | "only a part" under Amber in `e1`, `k1` |
| **When a call ends** | The character's LLM judges it in the moment, and lets the player finish first: "thanks" isn't a goodbye. After their goodbye the line stays open for 1.5 s. No minimum length, no fixed count of repeats | — |
| **Short calls** | There is no 1-minute rule. `RESULT_SHORT` shows only when too little was said to judge | `e7`, `ResultShort` copy |
| **Editing a character** | A new name or avatar makes no AI call. New text changes only what it affects | `c7` ("writes the hidden sheet again") |

---

## 2. Frontend Screen State Machine & Exact Wireframe Spec (`web/`)

Everything stays inside a **single-page screen controller** ([web/app/page.tsx](../web/app/page.tsx)) with History API back-button handling ([web/hooks/useNavStack.ts](../web/hooks/useNavStack.ts)) so an active WebRTC call never drops.

![Callback v2 Final 44-Artboard Screen & Voice Flows](./diagrams/v2-screen-flow.png)

<details>
<summary>Mermaid source</summary>

```mermaid
flowchart TD
  WELCOME["WELCOME\n390px + 1280px Laptop"] -->|"Start (no profile)"| P_NAME["PROFILE_NAME\nWhat's your name? (<=20c)"]
  WELCOME -.->|"Profile in localStorage"| HOME["HOME (Stacked Panels)\n[Saved] -> Meera -> Papa -> Rajesh\nFixed: 64px Someone else? + #45689E Tricks Bar"]
  P_NAME -->|"Continue / Enter"| P_AVATAR["PROFILE_AVATAR\nWoman / Man / Skip"]
  P_AVATAR -->|"Tap tile or Skip"| HOME

  HOME -->|"Tap user avatar"| P_EDIT["PROFILE_EDIT\nHero portrait + Name + 3 radios"]
  HOME -->|"Tap bottom bar"| TRICKS["TRICKS_CAROUSEL (1-4)\n4 MP4s, 2s pause before replay + Got it"]
  HOME -->|"Tap Someone else?"| C_CALL["1. CREATE_CALL (#262624 Voice Only)\nStart screen + green button, then the app speaks first: 'So, who do you want to talk about?'\nApp line + 5 white bars + red End"]
  C_CALL -->|"0 person words + End"| HOME
  C_CALL -->|"Friend says bye, or early End"| C_REV["2. CREATE_REVIEW (What we captured)\nAuto-saved to localStorage · #35525A face\nCALL {NAME} · Save for later"]
  HOME -->|"Tap 3-dots on custom card"| C_DET["3. CREATE_DETAILS (Later)\nBack -> HOME · Pencil · CALL {NAME}"]
  C_REV <-->|"Tap Pencil"| C_EDIT["4. CREATE_EDIT / DELETE\n6 faces + Name + <=1000c text\nSave updates only what changed · Delete {Name}? -> HOME"]
  C_DET <-->|"Tap Pencil"| C_EDIT

  HOME -->|"Tap character panel"| COUNTDOWN["COUNTDOWN (3..2..1)\nNo mic prompt · Cancelable"]
  C_REV -->|"CALL {NAME}"| COUNTDOWN
  C_DET -->|"CALL {NAME}"| COUNTDOWN

  COUNTDOWN -->|"After 1"| CALLING["CALLING\nAsk mic -> /api/token -> Ring"]
  CALLING -->|"End before pickup"| HOME
  CALLING -->|"call_started RPC"| CALL["CALL (On the call)\nFirst name only · 00:00 count-up\nStill portrait · End -> END_SHEET"]
  CALL -->|"End confirmed / farewell"| PENDING["CALL_ENDED_PENDING\n#0A0A0A 'Call ended · MM:SS'"]

  PENDING -->|"Too little said"| SHORT["RESULT_SHORT\nBlack #0A0A0A\n'{Name} was just getting started.'"]
  PENDING -->|"Anything to judge"| RESULT["RESULT\nGreen / Amber (incl. No Ask) / Red\nAI <= 40-char outcome line"]
  RESULT -->|"Tap CTA"| WAIT["WAIT_REACT\nWhite ring + random faces"]
  WAIT -->|"debrief_ready"| DEBRIEF["DEBRIEF (Thoughts)\nQuotes + 3 thoughts\n+ Next time, try (Amber/Red)\n+ Not quite like {Name}? link (Custom)"]
  WAIT -->|"debrief_failed"| FAILED["WAIT_FAILED\nUnmoved face + Call again / Home"]
  RESULT -.->|"Fast-path if ready"| DEBRIEF
  PENDING -->|"The AI failed twice"| FAILED
  DEBRIEF <-->|"Tap Next time, try"| TRICK_ONE["TRICK_SINGLE\n1 card · preserves scrollY"]
  DEBRIEF -->|"Tap Not quite like {Name}?"| C_EDIT
  C_EDIT -->|"Save, when opened from DEBRIEF"| C_DET
```

</details>

### 2.1 Locked Visual Tokens & 54 Drawn SVG Portraits (Notes `b0`, `e9`, `c9`)
- **Fonts:** `Newsreader` (400, 500, 400 italic) for headlines, large inputs, live app-speech lines, countdown digits, quotes, and inner thoughts; `Hanken Grotesk` (400, 500, 600, 700) for all other UI.
- **Colors:**
  - Page background: `#0A0A0A`; Voice-creator call background: `#262624`; Edit card surface: `#1E1E1C`; End sheet surface: `#1C1C1A` (`border-top: 1px solid #3D3D3B`).
  - Primary text: `#F2F2F0`; Secondary text: `#C9C9C5` (`#E6E6E2` on `Home` subtitles); Accent blue: `#A9C8FF`; Fixed Tricks bar: `#45689E`.
  - **Neutral character surfaces (never indicate call outcome):**
    - **Meera:** `#3B4A5E`
    - **Papa:** `#51435A`
    - **Rajesh:** `#564E49`
    - **Every user-created character (all 6 faces, on every screen):** **`#35525A`**
    - **`Someone else?` row:** `#262624` bg with `52×52` `#5C5C57` circle containing two overlapping mini-faces (`#8C7A9C` & `#8C3F4C`).
  - **Player profile surfaces:** Woman `#2B4166` · Man `#4A3A66` · No-picture initial `#33332F`.
  - **Outcome colors:** Green `#0F2E26` · Amber `#38280C` · Red `#3A1214`.
  - **Marks & action colors:** Worked highlight `rgba(123, 216, 143, 0.38)` / `#7BD88F`; Call circle `#7BD88F`; Missed `#F2C46D`; Hurt `#F2827C`; End button `#D93D42`.
- **All 54 Expression SVGs Ready in Wireframes (`WaitFaces.dc.html` + `CharacterFaces.dc.html`):**
  - All **18 built-in SVGs** (`Meera`, `Papa`, `Rajesh` × 6 expressions) and all **36 created-character SVGs** (`woman_young`, `woman_middle`, `woman_older`, `man_young`, `man_middle`, `man_older` × 6 expressions on `#35525A`) are **100% drawn in the wireframe HTML** and extract directly into [web/components/CharacterAvatar.tsx](../web/components/CharacterAvatar.tsx).
  - **6 Expressions (`WaitFaces.dc.html`).** The app no longer picks one by mood. `listening` is the still portrait, `unmoved` is for `WAIT_FAILED`, and `useRandomFaces` goes through all six at random while the AI reads the call. The wireframe's triggers are kept here for reference:
    1. `listening` — *At the start*
    2. `unmoved` — *Nothing new in what you said* (also shown on `WAIT_FAILED`)
    3. `hurt` — *You blamed, compared or threatened* (`-5deg` tilt)
    4. `surprised` — *You asked a good question* (`-2.5px` Y lift)
    5. `won_over` — *You reached what they care about* (`+4deg` tilt)
    6. `pleased` — *You moved them a little*

---

### 2.2 `Before the Call` Screens (`Welcome`, `Profile`, `Home`, `ProfileEdit`)

1. **`WELCOME` (`Welcome.dc.html` & `WelcomeLaptop.dc.html`, Note `b1`):**
   - 3-portrait collage (`Meera #3B4A5E`, `Rajesh #564E49`, `Papa #51435A` + `#7BD88F` call circle), `"Practise the calls you keep putting off."`, `"The best way to get good at hard conversations is to have them."`, `START`.
   - If `localStorage["callback_profile_v2"]` already has a non-empty `name`, `START` goes straight to `HOME`; else `PROFILE_NAME`.
2. **`PROFILE_NAME` (`Profile.dc.html`) & `PROFILE_AVATAR` (`ProfilePick.dc.html`) & `PROFILE_EDIT` (`ProfileEdit.dc.html`, Notes `b2`, `b2b`, `b5`):**
   - `PROFILE_NAME`: Back → `WELCOME`; `"What’s your name?"`; borderless `Newsreader 60px` `#A9C8FF` input (`maxLength={20}`, `placeholder="First name"`, native OS keyboard); `CONTINUE` / `Enter` enabled once `name.trim().length >= 1`.
   - `PROFILE_AVATAR`: Back → `PROFILE_NAME`; `"Hi {name}.\nPick your avatar."`; 2 equal-height tiles (`aria-label="A woman"` `#2B4166`, `aria-label="A man"` `#4A3A66`) + underlined `Skip` (`avatar = "none"`, `#33332F` initial). Tapping saves immediately to `localStorage` and opens `HOME`.
   - `PROFILE_EDIT`: `312px` live hero preview + Back (discards edits) + `Your name` (`Newsreader 56px`, keyboard opens only on tap) + 3 `84×84` circular radios (`A woman`, `A man`, `No picture`) + `SAVE`.
3. **`HOME` (`Main.dc.html` & `HomeSaved.dc.html`, Notes `b3`, `b4`, `s1`):**
   - **Header (`68px`):** `Callback` (`Newsreader 28px`) left; `44×44` circular user avatar (`aria-label="You, {name}. Change your name or gender"`) right → `PROFILE_EDIT`.
   - **Heading (`Newsreader 34px`):** `"Who do you want to call?"`
   - **Contact-Style Naming Rule (`b3`, `b4`):**
     - `Home` titles read like saved phone contacts (`Meera (HR)`, `Papa`, `Rajesh (Boss)`, `Neha (Teammate)`). Titles `<= 13` characters use `Newsreader 29px/34px`; longer ones use `22px/26px` and go onto a second line, so role suffixes aren't cut off. Phones up to `385px` wide use `25px` and `20px`.
     - **Every other screen in the app** (`Countdown`, `Calling`, `Call`, `Result`, `Waiting`, `Thoughts`, `CreateReview`, `CreateDetails`) uses **only the person's name without the parenthetical role** (`Meera`, `Papa`, `Rajesh`, `Neha`).
   - **Every row reads left to right:** portrait SVG (from the left edge, at most `146px` tall), title and subtitle, then the `44×44` `#7BD88F` call badge on the right, centered in the row. The whole row is tappable.
   - **State A — No saved custom characters (`Main.dc.html`):**
     - 3 rows sharing the free height (`min-height: 120px` each, `gap: 10px`), always in this exact order:
       1. **`Meera (HR)`** (`#3B4A5E`) — `"Always nice, never says yes"` (`aria-label="Call Meera, your HR. Always nice, never says yes"`)
       2. **`Papa`** (`#51435A`) — `"Always worried, never admits it"` (`aria-label="Call Papa. Always worried, never admits it"`)
       3. **`Rajesh (Boss)`** (`#564E49`) — `"Everything is urgent"` (`aria-label="Call Rajesh, your boss. Everything is urgent"`)
   - **State B — `1+` saved custom characters in `localStorage` (`HomeSaved.dc.html`):**
     - Scrollable list where **every row is `150px` high**:
       - User's saved custom characters first (**newest on top**, `#35525A` bg, `<= 32-char` AI character-first subtitle, + a plain three-dots button in the top-right corner, `aria-label="Edit {Name}"` → `CREATE_DETAILS`),
       - Followed by `Meera (HR)` → `Papa` → `Rajesh (Boss)`.
   - **`Someone else?` row (`64px`, `#262624`, always pinned above the footer, in both states):** `52×52` `#5C5C57` two-faces badge + `"Someone else?"` + `"Create your own character"` + a plus icon → opens the `CREATE_CALL` start screen.
   - **Fixed Footer (`60px`, `#45689E`, always pinned):** `"4 tricks to try before you call"` + right chevron → `TRICKS_CAROUSEL`.

---

### 2.3 `Create Your Own Character` Screens (`CreateOpen`..`CreateEdit`, Notes `c1`–`c10`, `s2`, `sc1`)

1. **`CREATE_CALL` (`CreateOpen`, `CreateLike`, `CreateAsk`, `CreateWrap` — Voice-Only LiveKit Session):**
   - **Start screen (`CreateStart`, Note `c0`):** Tapping `Someone else?` shows `"Tell us about them on a quick call."`, `"A few easy questions. It takes about a minute."`, a Back arrow and a green call button. Nothing connects and the mic isn't asked for until the green button is tapped. The button then turns red (`0.4s`) and becomes End. If connecting takes over a second, the small line says `"Calling…"`.
   - **Entry:** The green button skips `Countdown` and `Ringtone` completely—requests mic (`"Allow your mic to talk"`), mints `/api/token` with `mode: "create"`, connects to the LiveKit room, and **the app speaks first**: `"So, who do you want to talk about?"`
   - **Layout (`#262624` background):**
     - Big `h1[aria-live="polite"]` (`Newsreader 40px` when `<= 28` chars, `32px` up to 70, `28px` when longer. This replaces the wireframe's 64/52px): shows **word-for-word what the app is currently saying, in English letters** (updated via `creator_prompt` RPC). **Never** shows the player's own transcript or captured notes (`c1`, `s2`).
     - **5 white vertical equalizer bars (`#F2F2F0`, `6px` wide):** Driven at `60fps` by Web Audio `AnalyserNode` RMS energy across `max(localMicLevel, remoteAgentLevel)` so the bars animate cleanly whenever *either* the app or the player speaks.
     - **In-call status slot** (below `h1`, hidden when healthy): Reuses standard mic/connection messages (`g4`).
     - **Bottom control:** `72×72` `#D93D42` round End button (`aria-label="End the call"`, no text label beneath, **no confirmation sheet**).
   - **Transition out:**
     - **The friend says goodbye first (`creator_closing` in `agent/config.yaml`):** `"Okay, I've got a good picture of them. Next, you'll see what I wrote. If I got something wrong, just fix it. Bye!"` The worker starts writing the character while this line plays.
     - **The call ends the moment the line does:** the worker sends the `creator_ended` RPC, the browser leaves the call and the character's screen opens straight away. There is no separate waiting screen: it fills in as the AI writes (`character_progress` RPC). First the six avatars change at random over `"Writing down what you told us…"`, then their own avatar and name appear, then the description, sentence by sentence. The pencil and buttons appear with the finished text (`character_created`, with `:8082` HTTP fallback).
     - Tapping `End`, or losing the connection, after saying at least one phrase about a person opens the same screen without the goodbye. Tapping `End` during the goodbye cuts it short.
     - **If the text can't be made (`c3`):** show `"We couldn’t create them this time."` with `Try again`. The conversation is kept, so nobody has to say it twice. The worker saves it to `store.py` before synthesis, and `Try again` re-runs synthesis from there.
     - If the user tapped `End` having said **nothing about anyone**, `character_created` returns `{ empty: true }` (or client aborts pre-pickup) → returns straight to `HOME` with nothing saved (`c3`).

2. **`CREATE_REVIEW` (`CreateReview.dc.html` — `Create 2 · what we captured`, Note `c4`):**
   - **Auto-saves immediately** to `localStorage["callback_custom_characters_v2"]` on open so closing the tab loses nothing.
   - Top `236px` `#35525A` hero displaying the code-assigned portrait + top-right `44×44` `rgba(10,10,10,0.7)` pencil circle (`aria-label="Edit {Name}"` → `CREATE_EDIT`).
   - The hero, name and buttons stay put. Only the description scrolls, fading out at its bottom edge.
   - `h1` (`Newsreader 52px`): `{Name}` (first name only, e.g., `"Neha"`; if unnamed, uses role `"Teammate"`; if neither was caught, `"No name yet"`).
   - `p` (`Newsreader 24px/34px`): Plain-sentence description strictly in the player's own words, English letters only (nothing tapped inline edits by accident—only the pencil edits).
   - Primary `56px` CTA: Phone icon + **`CALL {NAME}`** (or **`CALL THEM`** if `"No name yet"`) → `COUNTDOWN`.
   - Secondary underlined link: **`Save for later`** → `HOME` (`HomeSaved`, where `{Name}` sits at the top).

3. **`CREATE_DETAILS` (`CreateDetails.dc.html` — `Later · from the three dots on Home`, Notes `c6`, `d6`):**
   - Identical to `CREATE_REVIEW` except: adds top-left Back arrow (`→ HOME`) and omits `Save for later`.
   - Opened from the `3-dots` button on `HomeSaved`, **and** after saving an edit that started from `"Not quite like {Name}?"` in `DEBRIEF`. Back then returns to `DEBRIEF`, at the same scroll position.

4. **`CREATE_EDIT` (`CreateEdit.dc.html` — `Editing · from the pencil`, Note `c7`):**
   - Top bar (`56px`, stays pinned when mobile keyboard opens): `Cancel` (left; if any field was modified, prompts `"Discard your changes?"` with `[KEEP EDITING]` / `[DISCARD]`) and bold `Save` (right; disabled while `Name` or `Description` is empty).
   - `212px` `#35525A` live portrait preview.
   - **6 circular `44px` face radios (`54px` selection ring):** Always shows **all 6 created-character faces**, ordered with the **3 faces of the current/guessed gender first**, followed by the 3 of the other gender (`c7`). Selecting a face updates the `212px` preview immediately; changing the avatar switches the character's TTS voice via the per-avatar voice map in `agent/config.yaml` (§3.3) from the next call onward without altering the written description.
   - `#1E1E1C` card:
     - `<input aria-label="Name">` (`Newsreader 40px`, `maxLength={20}`).
     - `<textarea aria-label="What {Name} is like">` (`Newsreader 24px/34px`, `height: 272px`, scrollable, `maxLength={1000}`).
   - **Opened from the pencil:** `Save`, `Cancel` and Back return to `CREATE_REVIEW` / `CREATE_DETAILS`.
   - **Opened from `"Not quite like {Name}?"` in `DEBRIEF`:** `Cancel` and Back return to `DEBRIEF`. `Save` opens `CREATE_DETAILS`, so the player can call the updated person. `DEBRIEF` keeps the name the call was made with.
   - **On `Save`:** Updates `localStorage` at once.
     - **Only the name or avatar changed:** no AI call. The hidden sheet stays exactly as it was.
     - **The text changed:** calls `POST /api/character/edit`, which updates only the affected parts of the sheet (§3.1.4).
     - **`CALL {NAME}` tapped before the update is back:** `COUNTDOWN` runs as normal and `CALLING` waits for the new sheet, up to `10s`. If the update fails, the call uses the old sheet, and the update is retried the next time the character is opened or called.
   - **Deleting a Character (`CreateDelete.dc.html`, Note `c12`):**
     - Centered **`Delete {Name}`** button at the bottom of `CreateEdit` (`height: 48px`, `17px`, `#C9C9C5`, underlined `#6A6A66` with `4px` offset). Shown **only** for created characters, and **hidden whenever the mobile keyboard is open**.
     - Tapping `Delete {Name}` opens the bottom confirmation sheet (`#1C1C1A` bg, `border-top: 1px solid #3D3D3B`, `rgba(0,0,0,0.6)` backdrop, matching `"End the call?"`):
       - Heading (`Newsreader 36px`): **`Delete {Name}?`**
       - Left button (`1px solid #F2F2F0`, transparent bg): **`CANCEL`** *(or tapping outside on the backdrop closes the sheet while preserving unsaved text edits in the form).*
       - Right button (`#D93D42` bg, `#FFFFFF` text): **`DELETE`** *(permanently removes the character and everything saved with them—including any intake conversation data—from `localStorage` and navigates directly to `HOME` with no toast/message afterwards; if it was the last created character, `HOME` reverts automatically to the 3-panel `Main` state).*

---

### 2.4 `The Call` & `After the Call` Screens (`Countdown` → `Thoughts` & `Tricks`)

1. **`COUNTDOWN` (`3 → 2 → 1`) → `CALLING` → `CALL` → `END_SHEET` → `CALL_ENDED_PENDING` (Notes `d0`–`d5`, `e1`):**
   - Identical across built-in and created characters (`d5` — only first name, neutral surface `#3B4A5E`/`#51435A`/`#564E49`/`#35525A`, face, and voice change).
   - `COUNTDOWN` (`3 → 2 → 1`, `1s` digits, `120px` number, the words keep at least `208px`, the picture is at most `390px` tall and shrinks first on short screens, `0.3s` expand / `0.4s` shrink, visibility-pause, `CANCEL` / Back aborts before mic prompt).
   - `CALLING` (asks mic → `/api/token` `mode: "call"` → ringtone + pulsing white ring; `End` before pickup → `HOME` with no Result).
   - `CALL` (`00:00` count-up with no time limit, one still portrait, single `#D93D42` `End` button opening `END_SHEET`: `"End the call?"` → `[KEEP TALKING]` | `[END]`).
   - `CALL_ENDED_PENDING` (holds `#0A0A0A` black with `"Call ended · MM:SS"` and no `End` button until `call_ended` RPC arrives. The face changes at random every `0.9s`, except with reduced motion).
   - `WAIT_REACT` works as drawn (ring, line, thoughts rising), with random faces instead of faces from the call.
   - `WAIT_FAILED` keeps the color of the result. If the AI failed before there was one, it is black, with `CALL AGAIN` solid.
2. **`RESULT`, `RESULT_SHORT`, `WAIT_REACT`, `WAIT_FAILED`, `DEBRIEF` & `TRICKS` (Notes `e1`–`e9`, `d6`, `f1`–`f2`):**
   - **`RESULT_SHORT` (too little was said to judge, whatever the length):** Black `#0A0A0A` background, `"{Name} was just getting started."`, `"Say a little more next time to see what {Name} was thinking."` *(proposed copy, replaces the one-minute line)*, **`CALL AGAIN`** (`#F2F2F0` solid) | **`HOME`** (outline). A clear yes or no always gets the full `RESULT`, even after 40 seconds.
   - **`RESULT` (every other call):** `#0F2E26` / `#38280C` / `#3A1214` bg + `"Call ended · MM:SS"` + `180×180` face + `<= 40-char` headline + `"SEE WHAT {NAME} WAS THINKING"`.
   - **`DEBRIEF` (`Thoughts`):**
     - Header (`What {Name} was thinking`) + `1–3` chronological moments (quote with green highlight / amber underline / red underline + screen-reader `(worked) ` / `(missed) ` / `(hurt) ` + 3 italic thoughts, all `20px`).
     - **Below the thoughts (`e4`, `d6`):** the `"Next time, try"` / `{Trick Name}` banner, shown **only on Amber or Red** (`→ TRICK_SINGLE`, which preserves `debriefScrollY` on return).
     - **Below the footer buttons:** a quiet underlined link, `"Not quite like {Name}?"`, shown **only for user-created characters**, on Green, Amber and Red. It opens `CREATE_EDIT`.
     - **Footer button polarity (`e3`):** the outcome color decides, on `DEBRIEF`, `WAIT_FAILED` and `RESULT_SHORT`, for created characters too. Green: `CALL AGAIN` outline + `HOME` solid `#F2F2F0`. **Amber and Red: `CALL AGAIN` solid `#F2F2F0` + `HOME` outline.**

---

## 3. Dual-Mode Voice Agent & Character Architecture (`agent/`)

Our Python LiveKit Worker ([agent/main.py](../agent/main.py)) handles **both** voice experiences inside a single warm worker process—keeping **100% of OpenAI, Sarvam, prompt, and `sealedSheet` encryption logic in Python** (`web/` never needs `OPENAI_API_KEY` or `SARVAM_API_KEY`).

![Callback v2 Dual-Mode LiveKit Worker & One-Read Evaluation](./diagrams/v2-evaluation-architecture.png)

<details>
<summary>Mermaid source</summary>

```mermaid
flowchart LR
  subgraph Browser["Browser (Next.js 15)"]
    C_UI["CREATE CALL & EDIT UI\ncreator_prompt RPC + 5 white bars\ncharacter_created -> localStorage\nPencil Save -> /api/character/edit"]
    TOK["POST /api/token\nmode: 'create' | 'call'\nCreates room + sends sheet to agent server to server"]
    CALL_UI["LIVE REHEARSAL CALL UI\n00:00 Timer + still portrait"]
    OUT_UI["RESULT & THOUGHTS UI\n#0A0A0A pending -> Green/Amber/Red\nWAIT_REACT -> DEBRIEF"]
  end

  subgraph ModeA["Mode A: Voice Character Creator (agent/creator.py)"]
    CA["Warm friend voice · 2.0s pause wait · 8s/28s silence\nAsks 4 easy things (Name, Who, What like, How talk; <=6 Qs)\nCaptures partial STT on early End · Code picks 1 of 6 faces\n1 LLM call (gpt-6.3-astra) -> description + sealedSheet"]
  end

  subgraph ModeB["Mode B: Rehearsal Call Pipeline (agent/main.py)"]
    CB["Saaras v4 STT -> gpt-6.2-sol -> Bulbul v4 Flash TTS\nOwn greeting · Distinct what_moves_them + 3 life_facts\nNo script: the character runs the call\nLLM decides when to agree and when to wrap up · Authority ceiling · NOT TOO NICE"]
  end

  subgraph EndEval["After the call (agent/debrief.py)"]
    READ["gpt-6.3-astra (primary) reads the whole transcript\nWritten first: outcome + headline\nThen: 1-3 moments with thoughts + trick\nsarvam-105b (secondary) completes what is missing"]
  end

  C_UI <--> ModeA
  TOK --> ModeA & ModeB
  CALL_UI <--> ModeB
  ModeB -->|"call over"| READ
  READ -->|"call_ended RPC"| OUT_UI
  READ -->|"debrief_ready RPC / :8082"| OUT_UI
```

</details>

---

### 3.1 Mode A — Voice Character Creator (`agent/creator.py`, Notes `c1`–`c10`, `sc1`, `k7`)

1. **Voice & Audio Setup:**
   - The Creator friend's voice is set by `voices.creator` in [`agent/config.yaml`](../agent/config.yaml). It may be shared with a character: today it is Meera's.
   - Configures longer thinking-pause endpointing (`endpointing={"mode": "fixed", "min_delay": 2.0, "max_delay": 3.5}` + silence steps: `8s` silence → speaks `"Take your time."`; `20s` additional silence → auto-wraps with what was captured).
   - Before every TTS utterance, converts any Devanagari words to clean English letters via `transliterate_to_roman()` and sends `perform_rpc("creator_prompt", {"text": english_letters_line})` so the browser's `Newsreader` `h1` matches what the app is saying word-for-word.

2. **Creator Interview Prompt Rules (`c10`, `c2`, `c3`, `sc1`):**
   - **Fixed opening line:** `"So, who do you want to talk about?"`
   - **4 things to learn, in any order** (a chat, not a form: follow up on what they just said first, one short sentence at a time, never repeating what they said, never "Got it", never 2 questions at once; mirror the player's English/Hindi mix):
     1. **Name:** what you call them (*must-have*; if player says `"my boss"`, ask `"What do you call them?"`; if still none, move on without a name).
     2. **Who:** who they are to you (*must-have*).
     3. **What they're like:** friendly, strict, busy, anything (`"I don't know"` → `"No problem."` and move on; if vague like `"strict"`, follow up, like `"Strict how?"`).
     4. **How they talk:** loud/quiet, jokes/blunt, stock phrases they always repeat (`"yaar"`, `"next week pakka"`, `"hmm"`).
   - **Hard `NEVER ASK` prohibitions:**
     - Never ask what the player wants from the call (if they bring up their ask/goal, say `"Save that for the call with {her/him/them}."` and steer back to the person).
     - Never ask `"man or woman?"` (use `"she"`/`"he"` only if stated or unambiguous from the name; otherwise use their name or `"they"`).
     - Never ask how they react in hard talks, how they get out of things, why they act that way, or what happened last time (unless the player volunteers a story on their own).
   - **Completion & Safety:**
     - Once `{name, who, and 2–3 specific details}` are known, ask **once in the whole call** if there is anything else, in a few words → take the answer, and invoke `@function_tool` `complete_intake()`, which says the goodbye (`creator_closing`, §2.3).
     - Hard ceiling of **6 questions maximum**—after 6 questions, wrap up immediately with the same goodbye
     - **Content refusal (`c3`):** If the subject isn't a person you could have a hard talk with, or is abusive/sexual, invoke `reject_subject()` to politely decline and ask if there is someone else.

3. **Early-End Partial Capture & Single-Call Synthesis (`c3`, `c4`, `c9`, `k7`):**
   - Tracks both committed turns and `_latest_partial_stt` (from Sarvam's live interim transcript stream). On early `end_call` RPC or unrecovered disconnect, appends any trailing half-sentence to the transcript.
   - If zero words about a person were spoken, sends `character_created` `{ "empty": true }` (browser returns to `HOME`).
   - Otherwise makes **one** `gpt-6.3-astra` call, read as it is written (the hidden sheet comes last, so the player never waits for it), that returns:
     1. **`description`** (`CreateReview` body): Plain sentences in the player's own words, English letters only—**only** what the player said, never AI inventions.
     2. **`name`** (`"Neha"`, or role `"Teammate"` if unnamed, or `"No name yet"`), **`role_label`** (`"Teammate"` for `Home` contact title `"Neha (Teammate)"`), and **`home_line`** (`<= 32` chars, what they're like, never a topic: `"Loves a joke, takes the credit"`).
     3. **`gender`** (`"woman" | "man" | "unclear"`, inferred strictly in order: (a) pronouns/kinship/Hindi verb endings like `"bolti hai"` / `"bolta hai"`, (b) unambiguous name; **never** from role alone like `"my boss"` and **never** from the player's voice) and **`age`** (`"young" | "middle-aged" | "older" | "unclear"` — the best guess from everything said: a boss is probably middle-aged. What the player says about age always wins).
     4. **`hidden_sheet`** (working from **both** `description` and the full intake conversation, enforcing **`NOT TOO NICE`** so the person is never easier than described):
        - `how_they_talk` and `sample_lines` (4–5 short lines, style only; characters saved before Dec 28 don't have these until they are edited or created again)
        - `when_brought_up` (what they do first when an issue is raised, e.g., laughs it off)
        - `when_pushed` (what they do when pressed, e.g., acts slightly hurt and says `"we're one team"`)
        - `worry_underneath`
        - `what_moves_them`
        - `what_shuts_them_down`
        - `polite_brush_off` (in their own words/slang)
        - `authority_ceiling` (what they can genuinely agree to)
        - `life_facts` (3 consistent facts)
   - **Deterministic Python Face Assignment (`pick_avatar_face()`, Note `c9` — code picks, NEVER the LLM):**
     - `gender` & `age` both clear → exact matching face from the 6 (`woman_young`, `woman_middle`, `woman_older`, `man_young`, `man_middle`, `man_older`).
     - `age == "unclear"` → middle-aged.
     - `gender == "unclear"` → a woman or a man of that age at random (skipping `used_face_ids`, passed from `localStorage` via `/api/token`, when possible), and `description` uses `"they"`.
   - Encrypts `hidden_sheet` into `sealedSheet` (AES-256-GCM with its own `SHEET_SECRET`, so changing LiveKit keys never breaks saved characters) so hidden worries and unlock levers are **never** readable in the UI or DevTools, persists public recovery slice to `store.py` (`:8082`), and dispatches `character_created` RPC. The payload also carries `intake` (the player's side and the app's side of the conversation), saved in `localStorage` with the character so later edits can use it. `DELETE` removes it too (`c12`).
   - The sheet never contains the character's name or gender. Both, including Hindi verb forms, are added at call time from the saved name and `faceId`, so changing either needs no AI call.

4. **Updating the Sheet on `CreateEdit` Save (`POST /api/character/edit` → `agent:8082/characters/resynthesize`):**
   - Called **only when the description text changed**.
   - Takes `{ faceId, oldDescription, newDescription, intake, sealedSheet }`. The LLM sees the old sheet, both versions of the text and the conversation, and returns **only the fields the change affects**. Python copies every other field over unchanged, so she stays the same Neha.
   - **The text wins:** anything deleted from the description must not come back from `intake`. If two statements conflict, the later one in the text wins. `description` is stored exactly as typed.
   - `home_line` (`<= 32c`) is rewritten only if the change affects it. Returns `{ homeLine, sealedSheet }`.

---

### 3.2 Mode B — Rehearsal Call Gameplay & The 3 Built-In Character Sheets (Notes `k1`–`k7`, `g1`)

Every rehearsal call is an ordinary phone call. The prompt ([agent/config.py](../agent/config.py)) says who they are and how people talk on the phone. There are **no steps, stages, turn counts or private notes**; the reasons are in [conversation_flow_rca.md](./conversation_flow_rca.md).
- **Greeting:** written by the character while the phone is still ringing. It writes five and code picks one, so calls don't all start the same. After `3s` it falls back to `"Hello?"`.
- **Before the topic is known:** they don't guess, object or bring up problems. The caller decides how much small talk there is.
- **After it is raised:** they take it in first, then raise one concern at a time. Dodging with their `polite_brush_off` is natural for them, but not required.
- **What would change their mind stays private**, unless the caller asks them directly.
- **They accept the caller's facts as true** (even over draft `life_facts`, per `k2`).
- **Length:** most replies are a few words or one simple sentence. Nothing in code cuts them short.

#### Locked Built-In Character Sheets (`k3`, `k4`, `k5`, `g1`)

| Attribute | 1. Meera (`meera.yaml`) | 2. Papa (`papa.yaml`) | 3. Rajesh (`rajesh.yaml`) |
|---|---|---|---|
| **`Home` Contact & Line** | **`Meera (HR)`** (`#3B4A5E`)<br>`Always nice, never says yes` | **`Papa`** (`#51435A`)<br>`Always worried, never admits it` | **`Rajesh (Boss)`** (`#564E49`)<br>`Everything is urgent` |
| **Archetype** | A yes from someone who follows policy | Family backing your decision | Saying no to someone with power over you |
| **Topics You Might Bring** | Raise, promotion, leave, notice period, policy exception | New job, new city, marriage, sabbatical, career switch | Weekend calls, deadlines, too much work, scope creep |
| **First Reaction** | Listens, in no hurry to give a view | It worries him, and that shows before he says why | Agrees quickly in general, only half listening |
| **Worry Underneath** | Looking naive in front of her boss | Seeing you struggle with nothing to fall back on | Work slipping without warning, and him having to explain it to his own boss |
| **What Moves Them *(Unique Win Key)*** | **Proof she can take to her boss** *(empathy alone fails)* | **Feeling heard first, *then* a plan** *(logic/numbers first fails)* | **Clear trade-offs, and staying firm** *(blame or pleading fails)* |
| **What Shuts Them Down** *(first time: cold; again: a no)* | Comparing yourself to coworkers, sudden threats to quit | Being told he won’t understand (`"Aap nahi samjhoge"`) | Blame, or refusing work with no alternative |
| **Polite Brush-Off (`Amber` Trap)** | `"Let’s revisit this next quarter."` | `"Wait for now, beta. We’ll talk in a few months."` | `"I’ll try."` |
| **Can Agree To (`authority_ceiling`)** | Anything HR normally handles within policy, like leave. For anything bigger, taking it to her boss **with the details and a date** | Anything a father can really give, like his support, his help or a fixed time to try something | Anything a manager can really decide, like a clear working rule, a new date or one task less |
| **Draft `life_facts` *(Color Only; Caller Wins on Shared Life; edit them in [`agent/config.yaml`](../agent/config.yaml), which wins over this table)*** | • Eight years in HR.<br>• Her boss turned down the last exception she asked for, because she had no proof.<br>• Her own promotion came a year late. | • Thirty years in the same company.<br>• Once said no to a job in another city, and still thinks about it.<br>• Walks every morning with two old friends. | • Manager for five years, with a team of nine.<br>• His own boss asks him for an update every morning.<br>• Used to do your job, and worked every weekend himself. |
| **Voice (`bulbul:v4-flash`)** | `simran_enhi_customer` | `ratan_hi_customer_expressive` | `rahul_hi_conversational` |

#### When They Go Cold, and How to Repair It
- **First hurtful line** (`what_shuts_them_down`): they go cold and let it show, in their own words.
- **Repair:** owning it, or saying something that really moves them. In `DebriefRaise`, *"What would your boss need to hear?"* repairs *"But others here earn more"* without an apology. A bare "sorry" repairs, but does not count as something that moved them.
- **Hurting them again**, repaired or not: they say no and wrap up.
- **Abuse:** they end the call at once.
- **Call ends while they are cold and have said no:** Red, as in `DebriefPapa`.

#### How Calls End (the character's LLM decides)
The character decides when the conversation is over, the way a person would. The prompt (`ENDING THE CALL`) says: "thanks" or "okay" isn't a goodbye. If it feels done, say you're about to go and let them answer. Once they've said bye, say a clear goodbye and call `end_call`. Never because of a pause. If they are abused, they can hang up at once, but say so.

**After the goodbye the line stays open** for `goodbye_pause_seconds` (`1.5`), so its last word is heard and the player can still speak (`hang_up` in [`agent/main.py`](../agent/main.py)). If they do, even over the goodbye, the character gets one note (`after_goodbye`): if it was only a "bye" back, hang up without another goodbye, otherwise answer and the call goes on. The goodbye after a long silence works the same way.

Two technical safeguards stay in code, because nobody may be there: the silence steps (they pick the conversation back up, then check in, then say goodbye after about `32s`), and one nudge to wrap up naturally at 20 minutes. That nudge and the note above are the only things code ever tells them during a call.

#### Knowing When the Player Has Finished
LiveKit's cloud end-of-turn detector listens for whether the player *sounds* finished, so a pause to think isn't answered (`turns:` in [`agent/config.yaml`](../agent/config.yaml)). Finished: reply after `0.6s`. Not finished: wait up to `2s`.
- **Our own cut-off (`finished_score: 0.12`):** LiveKit's cut-off for Hindi is 0.63, which made most finished Hinglish lines wait too. Chosen from 66 synthetic clips, so tune it by ear.
- **Limits:** 7,500 checks a month are free, and there is also a per-minute limit. When either is hit, that call just uses the `0.6s` pause.
- **The local backup model is off:** it needs over 300 MB, and the server has 512 MB.
- **Early start:** the reply is written while the app is still waiting to be sure they've finished, and thrown away if they go on. Nothing is spoken, remembered or acted on early. Speech recognition sends the words after `0.25s` of silence (`vad_min_silence_ms`); at `0.35s` they came too late to help, and at `0.15s` sentences got chopped.

#### Explaining a Silent Call or a "Can You Hear Me?"
- **The mic is opened once, before the ringing, and kept for the whole call** (`openMic` in [`web/lib/voice.ts`](../web/lib/voice.ts)). A phone moves its sound when the mic opens. It used to be opened again while the ringtone played, and some calls on Bluetooth earphones were silent.
- **Phone log ([`web/lib/phoneLog.ts`](../web/lib/phoneLog.ts)):** the browser notes each step (tapped, mic open, ringing, connected, voice arrived, playing or blocked), the time since the last call, and device and page changes. A `sound_check` 4 s in, 12 s in and at the end says whether the voice was playing, whether there was sound in it, and which mic and speakers the phone had.
- **Saved with the call:** the agent adds when speech starts and stops, a voice heard with no words, a lost connection and its own timers (`DevTracer.log`), and saves it all as `internal.log`, next to the voice and avatar. It never holds what was said, and never reaches a browser. `scripts/call_logs.py` shows it and marks calls with a sound problem.
- **After unlocking the phone,** the app starts the voice again if the browser paused it. LiveKit restarts the mic. While it is locked, there is no sound.
- **Screen stays on:** the web app asks the browser to keep the screen on during a call and while creating a character ([`useKeepScreenOn.ts`](../web/hooks/useKeepScreenOn.ts)). It can't stop someone pressing the lock button.

#### Speech, Language, 3-Way Player Gender & Configurable Per-Avatar Voice Map
- **Natural Speech (`k2`):** Zero forced catchphrases or caricatured accents; sparse caller-name use; dynamic `sarvam.TTS` switching (`en-IN` default for English digit pronunciation ↔ `hi-IN` when most of the words in a reply are Hindi).
- **Only words reach the voice ([`agent/speech.py`](../agent/speech.py)):** Bulbul reads a row of dots out loud as "ellipsis". The prompts ban dots, dashes, brackets and quote marks, and `speakable_reply` cleans every reply as it is written, before the voice, the character's memory and the logs see it. Dots and dashes become a comma or a full stop.
- **Half of the conversation is theirs:** the prompt asks characters to be curious, give a view, and keep things going when the player says little. There is no fixed number of questions. After `7s` of silence they pick the conversation back up, and only the second time do they ask if the player is still there.
- **3-Way Player Gender Rule (resolving Note `b2b`'s `Skip`):** `woman` → feminine Hindi verbs (`रही हो`); `man` → masculine (`रहे हो`); `none` (`Skip`) → polite gender-neutral Hindi phrasing (`आप` constructions & infinitives, zero guessed `रहा/रही` singular participles unless caller self-identifies in speech).
- **Configurable Per-Avatar Voice Map in [`agent/config.yaml`](../agent/config.yaml):**
  Ten slots: the Creator friend, the three built-in characters and the 6 avatars. All were picked by ear on 29 Dec. Voices may be shared, but never between a woman and a man:

  ```yaml
  voices:
    model: bulbul:v4-flash
    creator: simran_enhi_customer

    # Built-in characters
    meera: simran_enhi_customer
    papa: ratan_hi_customer_expressive
    rajesh: rahul_hi_conversational

    # Created-character avatars (mapped 1:1 by face_id; updates automatically when avatar is changed in CreateEdit)
    avatars:
      woman_young: simran_enhi_customer
      woman_middle: sanchita_enhi_companion
      woman_older: shalini_enhi_companion
      man_young: sunny_enhi_customer
      man_middle: rahul_hi_conversational
      man_older: ratan_hi_latenight_warm
  ```

---

## 4. Evaluation: One Read of the Whole Call (`agent/debrief.py`)

**Nothing is judged while the call is going on.** When it ends, the primary model (`gpt-6.3-astra`) reads the full transcript in one request and returns everything the result and debrief need. The secondary model (Sarvam `sarvam-105b`) completes the debrief when any part of it is missing. The earlier per-reply thoughts, live moods and call state are gone: they doubled the requests, almost every mood came out as `unmoved`, and lines were judged without knowing how the call ended.

### 4.1 What Counts as Said (`agent/session.py`)
1. **Split sentences count as one turn.** Player turns with no reply between them are joined.
2. **Record what was heard.** Replies are saved from LiveKit's `conversation_item_added` event, which holds only the part that was played when the player talks over someone.
3. **A yes always stands.** If characters give in too easily, fix that character's instructions, not the code.
4. **`end_call` is the only tool.** A tool that rejects a yes would be too late, because the line is already being spoken.

### 4.2 The Request
- **In:** the person (personality, what moves them, what shuts them down, their brush-off, the most they can agree to) and every line, numbered, with who said it. A pause of `3s+` before a line is included, for `Hold the silence`. On the character's line, it means the player held the silence until the character broke it.
- **Out:** `{ outcome, headline, moments: [{ line, mark, thoughts[3] }], next_time_trick }`, in that order. The prompt is `debrief` in `agent/config.yaml`.
- **Streamed:** `call_ended` is sent as soon as `outcome` and `headline` are written, so the result doesn't wait for the moments.
- **Two models:** `settings.debrief` and `settings.debrief_secondary` in `config.yaml`, with the same prompt and transcript. Either can be `openai` or `sarvam`.
  - **No outcome or headline from the primary in `12s`:** the secondary reads the whole call and writes everything (`20s` to the headline, then as long again).
  - **Outcome and headline, but no usable moment:** the secondary gets both as `already_shown`, plus the `debrief_finish` prompt, and writes only the moments and trick. Code ignores any other outcome it gives, because the player has already seen the first one.
  - **Nothing from either:** `debrief_failed`. **The app never guesses a result.**
- **Saved with the call:** `internal.debrief_written_by` and `internal.debrief_problems` say which model wrote what, and why an answer couldn't be used.

### 4.3 Outcome & Headline (Notes `e1`, `e7`, `k1`, `g3`)
Code maps each outcome to its color, so the two can never disagree. Call length plays no part.

- **Too little said:** the LLM may return `outcome = "too_little"` when there was no real conversation. That shows `RESULT_SHORT`. If the player never spoke at all, code sets this without an LLM call.
- **Got less than they asked for:** Green if they agreed to something specific that is better than where things stood (asked for five days, settled on three). Amber if the main thing is still open. Red if they settled for something that was already the case or already on offer, going by what was said.
- **Calls can be about anything,** so no character has a ready-made result or headline.
- **The headline is shown as the LLM wrote it,** with Hindi letters changed to English ones. The prompt asks for 40 characters at most; a longer one is shown smaller, never cut or replaced.

| Color | Outcome Slug | Exact Criterion (`e1`, `k1`) | Sample `<= 40-char` Headlines (`g3` & Artboards) |
|---|---|---|---|
| **GREEN** (`#0F2E26`) | `"strong"` | **They agreed to something specific**, including less than the player first asked for. | • `"Meera will pitch 20% on Monday."`<br>• `"Papa gave you a year."`<br>• `"No calls after Friday 5pm."`<br>• `"Neha will credit you on Friday."` |
| **AMBER** (`#38280C`) | `"partial"` \| `"no_ask"` | **(a) Vague promise / polite brush-off**, **(b) the main thing is still open**, OR **(c) never asked for anything (`"no_ask"`)**, including calls that stayed off topic. | • `"Meera will “see next quarter”."`<br>• `"Papa will think about it."`<br>• `"Rajesh said he’ll try."`<br>• **`"You never asked for anything."`** |
| **RED** (`#3A1214`) | `"no_deal"` | **They refused**, **or you gave up what you wanted**. | • `"Meera said no."`<br>• `"Papa said no."`<br>• `"You’re keeping the job."`<br>• `"You agreed to work the weekend."` |

### 4.4 Moments & Trick (Notes `e3`, `e4`, `d6`)
- **Marks:** **`"worked"`** (`green` highlight): reached what moves them, or pinned down specifics past a brush-off. **`"missed"`** (`amber` underline): took a vague promise, asked weakly, or walked past what worried them. **`"hurt"`** (`red` underline): did what shuts them down, or blamed, insulted or threatened them.
- **Quotes are the player's real words.** The LLM gives only the line number. Code adds the quote, and drops a moment whose line isn't the player's.
- **English letters only:** Sarvam `/transliterate`, only for the text that is shown (`agent/transliterate.py`).
- **`next_time_trick`:** none on Green; best of `"label" | "ask_how_what" | "exact_numbers" | "hold_silence"` on Amber and Red.

---

## 5. API, RPC & Storage Contracts

### 5.1 Next.js API Routes (`web/app/api/...`)
1. **`POST /api/token`** — For **both** voice modes: creates the agent dispatch **server to server** (`AgentDispatchClient.createDispatch(roomName, agentName, { metadata })`, already in `livekit-server-sdk`), then mints a plain LiveKit JWT (`ttl: "30m"`) with no `metadata` and no `roomConfig`. The browser can read its own token, so nothing about the character goes in it.
   - **`mode: "create"`:** `{ mode: "create", playerName: "Priya", playerGender: "woman", usedFaceIds: ["woman_young"], distinctId: "..." }` → dispatches `CreatorVoiceAgent` (`roomName = "create_sess_..."`).
   - **`mode: "call"`:** `{ mode: "call", characterId: "meera" | "papa" | "rajesh" | "custom_...", customCharacter?: { id, name, roleLabel, faceId, description, sealedSheet }, playerName: "Priya", playerGender: "woman" | "man" | "none", distinctId: "..." }` → passes `sealedSheet` on unopened in the dispatch metadata. Only the Python worker decrypts it. Dispatches `CallbackVoiceAgent`.
2. **`POST /api/character/edit`** — Only when the text changed. Proxies `{ id, faceId, oldDescription, newDescription, intake, sealedSheet }` to `http://sarvam-agent.internal:8082/characters/resynthesize` on `CreateEdit` Save, returning updated `{ homeLine, sealedSheet }` (`c7`).
3. **`GET /api/debrief/[sessionId]`** — Existing `:8082/sessions/:id` public HTTP fallback (extended to also recover `character_created` payloads if WebRTC drops right at the end of a `mode: "create"` call).
4. **`POST /api/character/retry`** — `Try again` after a failed creation. Proxies `{ sessionId }` to the agent on `:8082`, which re-runs synthesis from the saved conversation and returns the same `character` payload as `character_created`.

**Limit:** 30 calls an hour per internet connection, creating a character included (`web/lib/rateLimit.ts`).

### 5.2 Complete LiveKit RPC Contract

| Mode | Direction | RPC Method | Payload | UI Behavior |
|---|---|---|---|---|
| `create` | Agent → Web | `creator_prompt` | `{"text": "What’s Neha like?"}` | Updates the `Create` `h1` word-for-word as TTS speaks |
| `create` | Agent → Web | `creator_ended` | `{}` | The goodbye is over: leaves the call and opens the character's screen |
| `create` | Agent → Web | `character_progress` | `{"name", "faceId", "description"}` | Everything written so far. Fills in that screen |
| `create` | Agent → Web | `character_created` | `{"empty": false, "character": {"id", "name", "contactTitle", "homeLine", "description", "faceId", "gender", "sealedSheet", "intake"}}` or `{"failed": true}` | Auto-saves to `localStorage` & opens `CREATE_REVIEW` (or `HOME` if `empty: true`, or the `Try again` message if `failed: true`) |
| `both` | Agent → Web | `no_sound` | `{"active": true \| false}` | Toggles `"We can’t hear you. Check your mic."` |
| `both` | Web → Agent | `mic_note` | `{"name": "sound_check", "detail": "4 s in", "data": {…}, "agoMs": 0}` | None. Only saved in the call's log |
| `both` | Web → Agent | `end_call` | `{}` | On `create`: immediate wrap with partial STT; On `call`: the one read of the transcript |
| `call` | Agent → Web | `call_started` | `{"startedAtMs": 1766...}` | Stops ringtone, starts `00:00` count-up timer |
| `call` | Agent → Web | `call_ending` | `{"durationSec"}` | Sent the moment the call is over, whoever ended it (after the pause that follows a goodbye). Shows `"Call ended · MM:SS"` while the AI reads the call |
| `call` | Agent → Web | `call_ended` | `{"outcome", "color", "headline", "durationSec", "debriefEligible"}` | Sent as soon as the outcome and headline are written. Paints `#0F2E26` / `#38280C` / `#3A1214` + `<= 40c` headline |
| `call` | Agent → Web | `debrief_ready` / `debrief_failed` | `{"moments", "nextTimeTrick"}` / `{}` | Morphs `WAIT_REACT` → `DEBRIEF` (or `WAIT_FAILED`). `debrief_failed` without a `call_ended` before it means there is no result either |

---

## 6. File-by-File Implementation Plan & Verification Matrix

### 6.1 Python Voice Worker (`agent/`)
1. **[agent/config.yaml](../agent/config.yaml):** The one file for everything a person says or thinks: the three `k3`, `k4`, `k5` character sheets with their `life_facts` and voices, the avatar voices, the fixed lines, every prompt, and the settings. A mistake in it stops the agent from starting, with a message that says what to fix. The answer formats the code reads back stay in code. Words printed on screens are in [web/copy.json](../web/copy.json) instead.
2. **`agent/creator.py` *(New)*:** `CreatorVoiceAgent` (`2.0s` endpointing, `8s`/`28s` silence timers, `creator_prompt` RPC, easy question prompt with `NEVER ASK` rules & 6-question cap, interim STT capture on early `End`, `gpt-6.3-astra` single-call synthesizer, deterministic `pick_avatar_face()`, AES-256-GCM `sealedSheet` crypto, and `:8082/characters/resynthesize` handler).
3. **[agent/config.py](../agent/config.py):** Reads and checks `config.yaml`. Unified `CharacterSheet` loader (built-in YAML or decrypted `sealedSheet`), 3-way Hindi gender grammar (`woman`, `man`, `none`), and the 10-slot per-avatar `voices:` config map (`creator`, `meera`, `papa`, `rajesh`, and `avatars.{woman_young..man_older}` initialized with working placeholder speaker IDs for manual YAML selection).
4. **[agent/debrief.py](../agent/debrief.py), [agent/transliterate.py](../agent/transliterate.py), [agent/main.py](../agent/main.py):** Mode router (`mode == "create"` vs `"call"`), `end_call` as the only tool, replies saved from `conversation_item_added`, and the one read of the transcript after the call (§4).

### 6.2 Next.js Frontend (`web/`)
1. **[web/components/CharacterAvatar.tsx](../web/components/CharacterAvatar.tsx):** Extract all **54 drawn expression SVGs** (`Meera`, `Papa`, `Rajesh` + 6 created-character faces on `#35525A`) + `PlayerAvatar` (`Woman`, `Man`, `Initial`) + `SomeoneElseBadge` (two overlapping faces on `#5C5C57`).
2. **`ProfileScreens.tsx`, `HomeScreen.tsx` (`Main` & `HomeSaved`), `CreateCharacterScreens.tsx` (`CreateCall`, `CreateReview`, `CreateDetails`, `CreateEdit`, `CreateDeleteSheet`), `CountdownScreen.tsx`, `CallScreen.tsx`, `OutcomeFlow.tsx` (incl. `"Not quite like {Name}?"`), `TricksScreen.tsx` (`carousel` & `single`):** Implement all 44 artboards, Web Audio 5-bar equalizer, keyboard-aware `Delete {Name}` visibility, `> 13-char` contact-title rule, and `localStorage` persistence.
3. **API Routes (`/api/token`, `/api/character/edit`, `/api/character/retry`, `/api/debrief/[sessionId]`, `/api/settings`):** Dual-mode token minting + `:8082` edit/recovery proxies. `/api/settings` gets only the trick replay pause from the agent (`GET /app-settings`); prompts and hidden sheets never reach the browser.

### 6.3 Automated Tests & 3×3 Multi-Topic Acceptance Suite (`tests/` & `scripts/`)
- **`tests/test_creator.py`:** Deterministic `pick_avatar_face()` matrix (`gender` × `age` × `used_face_ids` skip logic), `<= 32c` `home_line` check, early-End partial-utterance preservation, the name, face and text arriving in order while they are written, 0-word empty abort, `sealedSheet` AES-256-GCM roundtrip, and `CreateEdit`: name or avatar change makes no LLM call, a text change leaves unaffected fields identical, deleted text does not come back.
- **`tests/test_conversation.py`:** no script or private note in the prompt, no assumed topic, greeting never guesses why they called, split STT turns count as one, an interrupted reply is saved as heard.
- **`tests/test_debrief.py`:** the whole call goes in numbered, the result is out before the moments are written, one more try only before the headline, slow and broken answers, color only from the outcome, real quotes only, and the real OpenAI library against a fake local server.
- **`scripts/check_debrief.py` (paid):** runs the real `debrief` prompt on saved calls, one request each. It shows the count and asks before it sends anything.
- **`scripts/eval_v2_characters.py` (3×3 Multi-Topic Litmus Test):** Automated multi-turn simulations across 3 distinct topics per built-in character (*Meera: raise / promotion / leave*; *Papa: new job / new city / marriage*; *Rajesh: weekend calls / deadline / workload*) + created character (*Neha: credit-stealing teammate*).

---

## 7. Deployment Evaluation: Antigravity Apps (`antigravity.google/docs/apps`) vs. Fly.io

We evaluated [Antigravity Apps](https://antigravity.google/docs/apps/) (and its underlying [Remote Agents](https://antigravity.google/docs/remote-agents/) + Google Cloud Starter Tier runtime) against our **Fly.io (`sin` Singapore)** setup for hosting `web/` and `agent/`. *(Because custom characters persist in browser `localStorage` with AES-256-GCM `sealedSheet` encryption and both voice modes run on the same LiveKit worker, custom character creation adds **zero** database dependency.)*

### 7.1 How Antigravity Apps Works Under the Hood
- **Surface & Eligibility:** Runs exclusively inside **Antigravity Remote Agents** (App **Remote** mode, `antigravity.google.com`, Mobile, or `agy --remote-agent`) on a personal **Google AI Pro** or **Google AI Ultra** account (repo attached via GitHub or Resource upload).
- **No-Cost Google Cloud Starter Tier:** Eligible personal accounts with **no active or prior paid Google Cloud Billing history** get **up to 10 live Cloud Run apps at `$0` with no credit card**, custom `<subdomain>.cloud.run` HTTPS domains, **Cloud Firestore**, **Firebase Auth**, and **Firebase SQL Connect** (upgradeable in-place to standard Cloud Billing without redeploying).
- **Starter Tier Constraints:** Single Google-managed region, **scales to zero**, **1 max instance per service**, **no startup CPU boost**, and `--no-build` direct uploads (`nodejs24`/`nodejs22`, `python314`/`python313`, `go126`/`osonly24`) binding `0.0.0.0:${PORT:-8080}`.

### 7.2 Component Fit & Head-to-Head Topology Comparison
- **`web/` (Next.js 15 Standalone, `nodejs22`) fits Antigravity Apps directly** (`0` `OPENAI_API_KEY` / `SARVAM_API_KEY` secrets needed on `web/`), with a `~1.5–3s` scale-from-zero first visit after idle.
- **`agent/` (LiveKit Python Worker) cannot run on Starter Tier Cloud Run directly** because Starter Tier scales to zero without incoming HTTP traffic (dropping the persistent outbound LiveKit WebSocket so calls ring forever), targets `python313`/`python314` vs `3.11–3.12` native wheels, has an ephemeral filesystem, and lacks Fly's private `.internal:8082` mesh.

| Criterion | **Option A: All-in-One Fly.io (`sin`)** *(Recommended Default)* | **Option B: `$0` No-Card Hybrid** *(Antigravity Apps `web/` + LiveKit `$0` Managed `agent/` + Firestore)* | **Option C: Antigravity Apps Upgraded to Billed GCP (`asia-south1` Mumbai)** |
|---|---|---|---|
| **Where `web/` & `agent/` Run** | Both warm on Fly `sin` + 1GB `/data` Volume + `.internal:8082` | `web/` on `.cloud.run` Starter Tier; `agent/` on LiveKit `$0` Managed + Firestore | Both on Cloud Run `asia-south1` Mumbai (`agent/` with `--min-instances=1 --no-cpu-throttling`) + Firestore |
| **Cost & Card** | Covered within Fly's `$5/mo` free allowance (card required) | **`$0/mo`, zero card** (AI Pro/Ultra personal account w/ no prior GCP billing) | `~$12–$18/mo` (or GCP credits; card required) |
| **Call Pickup (`Calling…` & `Someone else?`)** | **`< 1s` consistently** (warm worker) | **`10–20s` first call after idle** (LiveKit free worker wake) | **`< 1s` consistently** + **`< 5ms` Mumbai RTT** |
| **Infra Code Changes** | **`0` LOC** (`Dockerfile`s, `fly.toml`, `:8082` ready) | `~80` LOC (Firestore store + signed HTTPS resynthesize route) | `~80` LOC (Firestore store + Cloud Run worker config) |
