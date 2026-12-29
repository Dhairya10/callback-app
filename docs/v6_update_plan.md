# Callback v6 update plan: silent calls, clear goodbyes, and a smoother creation flow

29 Dec 2026 · Status: **built, checked for free, and live since 29 Dec, 5:10 PM IST.** Not tried on real calls yet. What differs from the plan is under [As built](#as-built).

## Summary

| # | What you saw | What I found | Fix |
|---|---|---|---|
| 1 | Papa and Abhishek were silent | **The phone didn't play the sound.** You can hear them in the recordings, so the voices are fine | Open the mic once, before the ringing, so the phone isn't moving its sound while the ringtone plays. Log what the phone did |
| 2 | Did Abhishek's avatar change? | It should have, if you tapped Save. Our logs don't record the avatar, so I can't confirm it | Save the avatar and voice with every call |
| 3 | Calls end abruptly | Characters treat "thanks" as goodbye, and the app cuts the sound the moment they finish | They say they're about to go, wait for you, then say bye |
| 4 | Too much text, too large | One line was 21 words, shown at 40 px over 7 lines | One short sentence at a time, in smaller text |
| 5 | Blank screen before the description | It shows grey boxes until everything is written | Changing faces and a clear message, then the name, face and text as they arrive |
| 6 | The creation goodbye is odd | It says "you can change anything", but not what or why | A clearer line |

I also found out why Abhishek became an old man: see [part 2](#2-abhisheks-avatar).

---

# 1. The silent calls

## It isn't the voice

You can hear the characters in LiveKit's recordings, which hold what the agent sent. So Sarvam made the audio and the agent sent it, but your phone didn't play it. **Papa and the old man keep their voices.**

| Time (IST) | Call | Avatar's voice | Heard on the phone? |
|---|---|---|---|
| 3:41 PM | Papa | `ratan_hi_customer_expressive` | No |
| 3:42 PM | Papa | `ratan_hi_customer_expressive` | No |
| 3:42 PM | Meera | `simran_enhi_customer` | Yes |
| 3:49 PM | Creating Abhishek | `simran_enhi_customer` | Yes |
| 3:50 PM | Abhishek, old man | `ratan_hi_latenight_warm` | No |
| 3:51 PM | Abhishek, after you changed him | `rahul_hi_conversational`, if the change was saved | No |
| 3:52 PM | Rajesh | `rahul_hi_conversational` | Yes |

Your mic worked in all of them. Only the sound coming back was missing.

## What the timing shows

You heard the ringing, and you were on Bluetooth earphones for every call. So earphones alone can't explain it, or every call would have been silent. What differed is how long the app had been idle before the call:

| Call | Time since the last call ended | Heard? |
|---|---|---|
| Papa, first call | No call before it | No |
| Papa, second call | 50 s | No |
| Meera | **11 s** | **Yes** |
| Creating Abhishek (no ringtone) | 95 s | **Yes** |
| Abhishek, old man | 99 s | No |
| Abhishek, after you changed him | 43 s | No |
| Rajesh | **8 s** | **Yes** |

- Every normal call after a longer break was silent. The two made within about 10 seconds of the last one had sound.
- The creation call came after a long break and still had sound. Unlike the others, it has no ringtone.

**My best explanation:** after a break, the phone has to move its sound from music mode to call mode when the mic opens. In a normal call, that happens **while our ringtone is playing**, and the character's voice gets lost. Right after another call, the phone may still be in call mode, so nothing has to move. In the creation call, no ringtone is in the way.

This is seven calls, so it's a strong hint, not proof. The browser blocking the sound is unlikely, because the ringing came from the same page.

## Check it first, on the live app

Two short calls to Meera, who worked last time. Leave the app alone for two minutes before each one.

| Call | If I'm right |
|---|---|
| 1. With your earphones | Silent |
| 2. Without your earphones | You hear her |

- **You hear her in call 1:** the idle time isn't the cause, and I need to look again.
- **Both are silent:** it isn't the earphones. The ringtone and the mic are still suspects.

## The fix

**Open the mic once, before the ringing, and keep it open for the whole call.** Today the app opens the mic to check it's allowed, closes it, rings, and opens it again while the ringtone plays. With this change, the phone has moved to call mode before the first ring, and nothing moves after that. The ringing may sound a little less rich than now. The creation call opens the mic the same way, so it gets the same change.

**Log what the phone did** a few seconds into each call: whether it is playing, whether sound is arriving, and which mic it chose (built-in or Bluetooth). Never the audio itself. The voice and avatar are saved with every call too. The `call_logs.py` page will show all of this.

**What this can't promise:** Android decides where the sound goes, not the web page. If a call is silent again, the log will show what the phone was doing, and we go from there.

## When you lock the phone

You're right that the sound stops. Browsers on Android can [cut the mic and the sound once the screen is off](https://lists.w3.org/Archives/Public/public-webrtc-logs/2020Mar/0129.html), and a web page can't reliably prevent it. Only a real phone app could.

**One small improvement:** when you unlock, the app makes sure the sound and mic are running again. While the phone is locked, the character still asks if you're there, and hangs up after about 35 seconds of silence, as now.

---

# 2. Abhishek's avatar

**Did it update?** It should have, if you tapped Save. The new avatar is stored on your phone straight away, and the next call sends it to the agent. I checked that the middle-aged man gives Rajesh's voice. The call was silent because of the phone problem above, not because of the change.

**Why was he an old man?** You never mentioned his age, so the app picked one of the three men at random.

**Fix:** the AI makes its best guess at the age from everything you said. A boss is probably middle-aged, and a grandfather is older. With no clue at all, the app uses middle-aged. What you say always wins.

---

# 3. How calls end

## What happens today

| Call | You said | They said |
|---|---|---|
| Meera | "Okay, thanks." | "Thanks, take care." Call over |
| Rajesh | "Okay, yeah, thanks a lot Rajesh." | "Thanks, bye." Call over |

You hadn't said bye to either of them. With Rajesh, the call was over 3 seconds after you stopped talking.

1. **They hang up on "thanks".** The prompt says to wrap up "when the conversation feels done". It never says to check that you're done too.
2. **The sound is cut too early.** The app goes silent the moment the agent has *sent* the last word, but your phone plays it slightly later. The end of "bye" can be lost. The creation call already waits 0.4 seconds for this. Normal calls don't.

## The fix

**A. New instructions in the prompt.** The character still decides when to end. There is no fixed number of turns.

```text
ENDING THE CALL
- A call ends when you're both done, not when the main thing is settled. "Thanks" or "okay" on its
  own isn't a goodbye.
- If you feel it's done but they haven't said bye, tell them you're about to go, in your own way, and
  stop there. Let them answer. If they have more to say, stay.
- Once they've said bye, or made it clear they're done, say a clear goodbye and use the `end_call`
  tool in the same reply. If something was agreed, you can mention it in a few words.
- Never hang up just because there is a pause, and never mention the tool.
- If they abuse you, you can hang up at once, but say that you're hanging up.
```

It replaces the two lines about wrapping up and hanging up. An ending could then sound like this:

> **You:** Okay, thanks.
> **Meera:** Sure. I've got a meeting now, so I'll let you go. Anything else?
> **You:** No, that's it.
> **Meera:** Okay, I'll send you those dates. Bye, take care.

**B. A short pause after their goodbye.** The line stays open for 1.5 seconds, so the last word is heard in full. If you start talking, the call goes on. If you only say "bye" back, it ends. You can change this in `agent/config.yaml`.

**What stays:** the check-ins when you go quiet, and the End button.

---

# 4. The creation call: less text, smaller

Your friend's lines in the Abhishek call:

| Line | Words | Size |
|---|---|---|
| So, who do you want to talk about? | 8 | 52 px |
| What's Abhishek like as a boss? | 6 | 52 px |
| That sounds frustrating. What does he usually say when he's micromanaging? | 11 | 40 px |
| Even when the update's already in the doc, he still wants it on WhatsApp. Anything else I should know about Abhishek? | 21 | 40 px |

The last one repeats what you had just said, and then asks a question.

**Shorter lines.** The prompt will ask for one short sentence at a time, usually under 10 words: a reaction or a question, not both. It also says never to repeat what you just told them. That last line becomes "Anything else about Abhishek?"

**Smaller text**

| Line length | Now | v6 |
|---|---|---|
| Up to 28 characters | 64 px | 40 px |
| 29 to 70 | 52 px | 32 px |
| Longer, such as the goodbye | 40 px | 28 px |

The start screen uses the same sizes, so "Tell us about them on a quick call." goes from 52 to 32 px. The words on screen still match the voice exactly. Your wireframe has 52 px on the "Anything else" board, so this would replace it.

---

# 5. No more blank screen

Writing the description took 7 and 10 seconds in your two earlier creation calls. The goodbye covers about 6 seconds of that. For the rest, you see grey boxes and a grey button with only a phone icon.

**The fix keeps the same character screen,** as you asked in v4. It just fills in step by step:

| Step | Picture | Text | Buttons |
|---|---|---|---|
| 1. Right after the goodbye | The six avatars, changing at random like on "Call ended" | "Writing down what you told us…" | Hidden |
| 2. As soon as the AI has them | Settles on their avatar | Their name appears | Hidden |
| 3. While it writes | Their avatar | The description appears sentence by sentence | Hidden |
| 4. Done | Their avatar | The full description | "Call Abhishek" and "Save for later" |

Today the app waits for the whole answer, including the hidden sheet you never see. In v6 the AI writes the name, avatar and description first, and the app shows them as they come. The debrief already works this way. It is still one AI request, so it costs about the same.

**Not known yet:** how long step 1 lasts. The AI thinks before it writes, so it could still be a few seconds.

If it fails, you still get "We couldn't create them this time." with Try again.

---

# 6. The creation goodbye

| | Line |
|---|---|
| Now | "Thanks, that's all I need. Next you'll see what I wrote down, and you can change anything. Bye!" |
| **v6** | **"Okay, I've got a good picture of them. Next, you'll see what I wrote. If I got something wrong, just fix it. Bye!"** |

It says what happens next. The character screen gets no extra text, and editing works as it does now.

---

# What changes in the code

| File | Change |
|---|---|
| `agent/config.yaml` | The ending rules, shorter lines for the friend, the new goodbye, the age guess, and the 1.5-second pause |
| `agent/main.py`, `rtc_utils.py` | Keep the line open after the goodbye. Record what the phone reports about the sound |
| `agent/creator.py` | Sends the name, avatar and description as they are written. Middle-aged when the age is unknown |
| `agent/session.py`, `store.py` | Save the voice, the avatar and the phone's sound report |
| `web/lib/voice.ts`, `useCallSession.ts` | Open the mic once and keep it, report on the sound, restart it after the phone is unlocked, and no early cut |
| `useCreateSession.ts`, `CreateCharacterScreens.tsx`, `globals.css` | The mic opened once, text sizes, and the step-by-step character screen |
| `web/copy.json` | The new on-screen lines |
| `scripts/call_logs_viewer.html` | Shows the voice, the avatar and calls with no sound |

The tests, spec and diagrams are updated in the same pass.

# Testing

- **Free, by me:** agent tests with made-up AI answers, and every changed screen in a browser with fake calls.
- **By you, on the live app:** make about five short calls with your Bluetooth earphones, two minutes apart, create one new character, and let one call end by itself. I can't reproduce your phone's sound problem on a computer.
- **No paid tests.** The Sarvam test I suggested isn't needed any more.

Both apps need a new deployment, and I'll ask before doing it.

# Also noticed, not in this plan

**A wrong language switch.** You said "Yeah" to Rajesh. Speech recognition wrote it as "या", so he answered in Hindi: "हाँ, बोलो।" He went back to English on the next line.

---

# As built

- **You went straight to the code change,** so the two-call check in part 1 was skipped. The log now records how long the app was idle before each call, so real calls will show whether that matters.
- **The phone reports three times:** 4 seconds in, 12 seconds in, and at the end. Every step before that is noted too, such as the ringing and the voice arriving.
- **Words said over a goodbye count.** LiveKit normally drops them. Now the character gets them and decides whether the call goes on.
- **After a "bye" back,** the character hangs up without a second goodbye.
- **If they come back during the goodbye after a long silence,** the call goes on as well.

---

# Decisions

1. **Voices:** no change. The recordings have sound.
2. **Locked phone:** we live with it, apart from restarting the sound when you unlock.
3. **Creation goodbye:** the new line is approved.
4. **No editing hint.** The line about the pencil is dropped, and nothing replaces it.
5. **No "Tap to hear" button.** It only helps when the browser blocks the sound, which probably isn't what happened here. Unlocking the voice player is dropped for the same reason.

You didn't mention the smaller text sizes in [part 4](#4-the-creation-call-less-text-smaller), so I'll go with them unless you say otherwise.
