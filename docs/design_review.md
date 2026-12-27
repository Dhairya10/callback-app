# Design Review — Callback Wireframes

Dec 27, 2026 · Audit of the live [Callback Wireframes Canvas](https://claude.ai/artifact/XaX8URwsLZMRffgozPwGbd#page-dcb81aee8d83) (27 artboards) ahead of frontend implementation.

The core flow, typography, color system, 27 artboards, `Callback` branding, and the updated `Waiting · then the thoughts open` (`#artboard-6f80a9f9f307`) choreography are super clean and ready for build. Below are only the small gaps, un-artboarded secondary states, and quick clarifications we need from design so engineering doesn't have to guess edge-case UI.

---

## 1. Quick Copy / Note Cleanup (1 item)

1. **Stale note in `DEBRIEF, SHARED`:**
   - The `DEBRIEF, SHARED` reference note still says `(at the bottom, under your own lines) / {Meera}’s thoughts are coming up…` from the earlier Waiting design.
   - `#artboard-6f80a9f9f307` (`Waiting · then the thoughts open`) clearly supersedes it (replaces the headline, no player lines, plain white ring). Just flagging so the canvas stays 100% internally consistent.

---

## 2. Un-Artboarded States (Copy Exists, Visual Layout Not Shown)

These states are referenced in the canvas notes or required in production, so a quick visual spec (or even a 1-line layout rule from the designer) will keep them on-brand:

1. **End-Call Confirmation Sheet (`Call 1` / `Call 2`):**
   - **Copy in notes:** `End the call?` / `You’ll see how it went.` / `Keep talking` / `End`.
   - **Need to confirm:** Is this a bottom sheet or a centered modal card over a dimmed scrim? What are the button styles (e.g., filled white `Keep talking` + outlined or red `End`, with `0px` square corners)?
2. **In-Call Mic Error & Disconnect Failure States (`Call 1`):**
   - **Copy in notes:**
     - `Allow your mic to talk`
     - `Your mic is blocked. Allow it in your browser, then call again.`
     - `We can’t find a mic. Plug one in, or try your phone.`
     - `We can’t hear you. Check your mic.`
     - `Connection lost. Hold on…`
     - `You’re back. {Name} is waiting.`
     - `We couldn’t reconnect. This call is over.` (with `Call again` / `Home`)
   - **Need to confirm:**
     - For 2-line error messages in the timer slot under the name, should the portrait stay pinned at its fixed vertical position (reserved 2-line slot) or shift down?
     - On `We couldn’t reconnect. This call is over.` (and similarly on a `Calling…` timeout or `429` rate-limit error), do `Call again` / `Home` replace the circular `Chat` + red `End` buttons at the bottom using the standard red-outcome polarity (**filled white `CALL AGAIN`** + **outlined `HOME`**)?
3. **Empty-Moments Debrief State (`Thoughts`):**
   - **Copy in notes:** `A quiet one. Try one trick next time and see what happens.`
   - **Need to confirm:** Centered or left-aligned inside the `#0A0A0A` body below the colored header, and does the `Next time, try` trick card still appear beneath it?
4. **Rate-Limit (`429`) & Initial Connection Failure Copy:**
   - No copy is specified yet if a visitor hits the hourly call limit (`15/hr/IP`) or if the call never connects after `35s`. Can we reuse the failed-reconnect screen layout with simple plain copy (e.g., `"Couldn't connect the call. Try again in a moment."` / `"You've hit the call limit for now. Try again in an hour."`)?

---

## 3. Quick Confirmations Only (No New Artboards Needed)

1. **Desktop / Laptop (`1280×800`) after `First screen · laptop`:**
   - Only `First screen · laptop` has a 2-column desktop layout. Confirm that all subsequent screens (`Choose your character` → `Thoughts`) simply center the `390px` phone column on `#0A0A0A` (optionally with a subtle `1px` `#1E1E1E` vertical frame border on wide screens).
2. **`CHAT_IN_CALL` (`Call 2`) Hang-Up Moment:**
   - Notes mention the green top bar (`#1C4A2E`) shows `{Name} hung up` before transitioning to Result. Confirm: does the bar stay `#1C4A2E` for `~0.8–1.0s` before morphing to the Result screen?
3. **Head-Tilt Angle on `Waiting` Face Changes:**
   - Confirm exact subtle head-tilt feel (`±3°–4°` eased rotation on each of the up to 3 face switches + `2.9s` blink).
4. **Trick Card Poster Frames (Optional / Non-Blocking):**
   - MP4 videos for the 4 tricks are being produced separately. If the designer has 4 static still frames (matching the dark grainy single-light aesthetic) for the video `poster` / fallback attribute, sharing them will make initial load seamless before the MP4 plays.
