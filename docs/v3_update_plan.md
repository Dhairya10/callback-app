# Callback v3 update plan: voices and a tighter conversation

29 Dec 2026 · Status: **built, waiting for your test calls.** The rest of this doc is the plan as approved.

# What was built

| Part | What changed | Result |
|---|---|---|
| Language | Characters answer in the language you're using right now | 0 of 165 English lines answered in Hindi; all 21 Hindi lines answered in Hindi |
| Interview feel | They react and make one point, and ask only when they need the answer. Created characters' traits become things they say or do | Abhishek's replies with a question: 5 of 42 as you had him, 3 and 9 of 42 for two rebuilt versions. It was 10 of 14 on your call |
| Reply length | One point at a time | Median 14 to 17 words for Abhishek, 8 to 12 for the others. The odd reply still passes 30 |
| Faster replies | The reply starts being written during the wait, and speech recognition sends your words sooner (0.25 s of silence, was 0.35) | About 0.2 seconds sooner in live test calls. **Less than the 0.4 I estimated** |
| Logs | When you start and stop speaking, sound with no words, mic, page and connection changes. Never what you said | Checked in live test calls, except "no words" and the browser's own notes |
| Screen stays on | During calls and while creating a character | Not tried on a real phone |
| Voices | Your picks | Rajesh, Papa, Meera and the creator friend used in live test calls |

**Winning is still earned:** callers who only pleaded got a no from Meera, Papa and Rajesh. Skilled callers got two greens and an amber.

**How it was tested:** your own lines from both calls replayed 3 times each, 6 simulated calls, and 10 live calls with a computer-generated voice. Your real voice is still untested.

**Your picks**

| Character | Voice |
|---|---|
| Rajesh, middle-aged man | `rahul_hi_conversational` |
| Papa | `ratan_hi_customer_expressive` |
| Meera, young woman, the friend who helps create a character | `simran_enhi_customer` |
| Young man | `sunny_enhi_customer` |
| Older man | `ratan_hi_latenight_warm` |
| Middle-aged woman | `sanchita_enhi_companion` |
| Older woman | `shalini_enhi_companion` |

**Left for later, as you asked:** hearing you during their hello, letting one word interrupt, "Sorry, didn't catch that", and the list of expected names.

# The plan

## Summary

1. **The language bug was Rajesh, and our own instruction caused it.** It tells characters to switch to Hindi with you "and stay there". One Hindi aside from you locked him into Hindi for the rest of the call. A one-line change fixed it in every replay.
2. **Rajesh's voice is probably wrong for him.** The clips of `dev_en_conversational` measure at a typical woman's pitch, and it is an English voice that was speaking Hindi. The placeholder for older men has the same pitch problem.
3. **Created characters interview you.** Abhishek asked a question in each of his first 10 replies. New wording roughly halves this in tests, but doesn't solve it yet.
4. **Your first words can get lost.** Before you said "can you hear me now?" to Rajesh, the app had heard a sound but got no words from it.
5. **Replies start later than they need to.** A setting we turned off for the old rules can go back on.

## What I looked at

You wrote "after 7:30 PM tomorrow". I took that as last night, 28 December. There are two calls:

| Call | Time | Length | Result |
|---|---|---|---|
| Rajesh | 8:56 PM | 2 min 38 s | Green, "Rajesh will DM you when demo dates move." |
| Abhishek (created) | 9:00 PM | 3 min 22 s | Amber, "Abhishek will update you today." |

I also replayed your exact lines from both calls through the current wording and the proposed wording, 4 times each. The logs have text and timings but no audio, so I can't hear what you heard.

# Part 1: Conversation

## 1. Language: Rajesh kept answering in Hindi

**What happened**

| You | Rajesh |
|---|---|
| Hey hi Rajesh, how are you? | Hey, I'm good. Bit rushed today. How are you? |
| हवा। Test कर रहा हूं मैं app को। *(sounds like an aside to someone near you)* | अच्छा, app test कर रहे हो। |
| Yeah, so I was just talking about that. We have a release tomorrow… | हाँ, client ने कल का demo confirm कर दिया… |
| *6 more turns, all in English* | *All in Hindi, to the end of the call* |

Abhishek did the same. After "अभी काम कर रहा है?" ("Is it working now?") he answered your next two English lines in Hindi.

**Root cause.** This line in [config.py](../agent/config.py), which I added in the last update:

> If the caller speaks Hindi or a mix, switch with them **and stay there**.

I wrote it to stop a stray "okay" from switching Papa to English. It worked, but it also blocked the way back. Our tests never had a caller who returned to English, so they missed it. Speech recognition isn't to blame: it wrote your English lines down in English.

**Fix.** Replace it with:

> Start in simple Indian English. After that, use whatever language the caller is using right now. If they move to Hindi or a mix, go with them. When they come back to English, come back too. A single "okay", or one Hindi word in an English sentence, isn't a move.

**Tested on your lines** (4 runs each, counting only the turns after the first Hindi line):

| | Current wording | New wording |
|---|---|---|
| Rajesh: English line answered in Hindi | 20 of 28 | **0 of 28** |
| Abhishek: English line answered in Hindi | 8 of 8 | **0 of 8** |
| Papa: full English line answered in Hindi | 8 of 8 | **0 of 8** |
| Papa: stays in Hindi after a lone "Okay." | 4 of 4 | 4 of 4 |
| Any character: Hindi line answered in Hindi | 16 of 16 | 16 of 16 |

The silence check-ins need the same change, because they say "the language of the call".

## 2. It feels like an interview

**What happened.** Abhishek's first 10 replies all had a question. Four used "exactly" and four used "Wait". Many repeated your words back first:

- "Okay, you only found out today. When did you put in for leave?"
- "Last week? Wait, was it approved or is it still pending?"

You described him as moody, aggressive and dramatic. What came out was a form being filled in.

**Root cause**
- The instruction is too soft: "You don't need to end with a question."
- Nothing tells them not to repeat your words back.
- "Micromanages a lot" turned into asking for details, and nothing pulled the other way.

**Correction to my earlier advice.** I told you to create Abhishek again. I rebuilt him from your original answers with today's code, and he got **worse**: 44 of 56 replies had a question.

**Fix**
1. Add to every character's instructions:
   > Don't repeat back what they just told you. They know what they said. When they answer you, react to the answer first: how you feel about it, what you think, what you'll do. Don't jump to your next question. People who are upset, busy or bossy mostly say things, they don't ask things. A call must never feel like an interview.
2. Change how created characters are written, so each trait becomes something they **say or do**. A micromanager says "Send me the deck, I'll check it myself", not "Which part exactly?"
3. Leave out catchphrases as sample lines. The rebuilt Abhishek had "Wait, wait, wait." and then kept opening replies with "Hold on."

**Tested so far (only step 1)**

| Replies with a question | Current wording | New wording |
|---|---|---|
| Abhishek, closest copy of last night's | 32 of 56 | 17 of 56 |
| Abhishek, rebuilt with today's code | 44 of 56 | 24 of 56 |
| Rajesh | 9 of 40 | 8 of 40 |

This is better, not finished. It also didn't make Abhishek's replies shorter (14 to 19 words in every version), so length needs work too. I'd do steps 2 and 3, then repeat this test.

## 3. "Can you hear me now?"

You asked this in both of last night's calls, and in a third one earlier that evening.

| Call | What the log shows |
|---|---|
| Rajesh | The app heard some sound until about 10 seconds in, but got no words from it. Your first recorded words came at 34 seconds. |
| Abhishek, after his 8th reply | 23 seconds in which the app detected no speech at all. |

**Root cause: not certain, because we don't log enough.** I found two settings that can lose words:
- **While the character says hello, we ignore you.** LiveKit does this for up to 3 seconds to avoid echo. A quick "Hi!" over the hello is lost.
- **One-word answers over the character are held back.** They only count once you say more.

The 23-second gap looks different. If you were talking, your voice wasn't reaching us, which points to the mic, the headset or the browser.

**Fix**
1. Turn off the opening block, then check on a laptop speaker that the character doesn't hear itself.
2. Let one word be enough to interrupt.
3. If the app hears a voice but gets no words, the character says something like "Sorry, didn't catch that." LiveKit has an event for this.
4. Log when speech starts and stops, sound with no words, and mic changes, so the next case can be explained.

**Your answer (29 Dec):** you don't remember what led to it, and it isn't too frequent. You've also seen it when the phone locks, though not on this call. The conversation comes first and this is looked into in the background.

**Phone locking.** Nothing in the app keeps the screen on, so a phone can lock by itself during a call, because nobody touches it. Browsers can be asked to keep the screen on during a call, which would stop that. It wouldn't help if someone presses the lock button.

## 4. Slow and misheard replies

**The gap.** After you stop, the app waits at least 0.6 seconds. The reply then took a median of about 0.9 seconds to start. That makes roughly 1.5 seconds, which is long for a phone call.

**Fix.** Start writing the reply during the wait, not after it. We turned this off because the old rules had to run first, and those rules are gone. I estimate it saves up to 0.4 seconds a turn, for some extra AI calls that get thrown away. Sarvam's LiveKit guide also recommends it.

I'd leave the 0.6 seconds alone. Seven of your 24 turns came in pieces because you paused mid-thought, and the log shows no reply being spoken over you.

**Misheard words.** "Your plans" was probably "other plans", and "Conrad" and "variants" are clearly wrong too. We can give speech recognition a short list of names to expect, such as the character's and yours. That helps with names, not with ordinary words like these. Its automatic language mode might, but that has to be tested with your voice.

# Part 2: Voices

## What went wrong

| Voice now | Used for | Pitch of our clips | Listen |
|---|---|---|---|
| `dev_en_conversational` | Rajesh | **about 260 Hz** | [clip](../scripts/results/audio/voices/murthy__dev_en_conversational__opening.wav) |
| `ashok_hi_character` | Older man | **about 240 Hz** | [clip](../scripts/results/audio/voices/papa__ashok_hi_character__opening.wav) |
| `simran_enhi_customer` | Meera | about 235 Hz | [clip](../scripts/results/audio/voices/meera__simran_enhi_customer__opening.wav) |
| `ratan_hi_customer_expressive` | Papa | about 125 Hz | [clip](../scripts/results/audio/voices/papa__ratan_hi_customer_expressive__opening.wav) |
| `shubh_enhi_companion` | Middle-aged man | about 107 Hz | [clip](../scripts/results/audio/voices/papa__shubh_enhi_companion__opening.wav) |

Men usually speak at about 85 to 180 Hz and women at about 165 to 255 Hz. Two methods gave nearly the same numbers. Pitch isn't the whole story, so please play the first two clips and trust your ears.

## How I defined "relevant"

1. **Made for mixed English and Hindi.** Sarvam marks these `enhi` and recommends them for mixed text. There are only 13, from 6 people.
2. **Or a Hindi voice in a talking style**, such as companion, conversational or late night. Papa's voice is a Hindi one, and you're happy with it.
3. **Not** English-only voices, or ones made for ads, news, sports, kids, devotional or stories.
4. **Different people** for different characters where possible.

## All 13 English-Hindi voices

| Person | Voices | Now used for |
|---|---|---|
| Simran (woman) | `simran_enhi_customer`, `simran_enhi_companion`, `simran_enhi_banking_expressive` | Meera (`customer`) |
| Ishita (woman) | `ishita_enhi_companion`, `ishita_enhi_customer`, `ishita_enhi_customer_expressive` | The friend who helps create a character (`companion`) |
| Shalini (woman) | `shalini_enhi_customer`, `shalini_enhi_companion` | Young woman (`customer`) |
| Sanchita (woman) | `sanchita_enhi_companion` | Middle-aged woman |
| Shubh (man) | `shubh_enhi_companion`, `shubh_enhi_banking`, `shubh_enhi_ads` | Middle-aged man (`companion`) |
| Sunny (man) | `sunny_enhi_customer` | Young man |

No voice here is clearly an older man's, so those picks come from the Hindi list. All 116 Hindi and 62 English voices are in the [appendix](#appendix-every-hindi-and-english-voice). You can play any of them on [Sarvam's voices page](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/voices).

## My top 10

Meera and Papa keep their voices. These 10 cover everyone else.

| # | Voice | For | Why |
|---|---|---|---|
| 1 | `shubh_enhi_companion` | **Rajesh** | English-Hindi, and the lowest pitch we measured. Sarvam: "low, lively and expressive". |
| 2 | `rahul_hi_conversational` | Middle-aged man | A different person from Rajesh. Sarvam called the older Rahul "deep and authoritative". |
| 3 | `sunny_enhi_customer` | Young man | English-Hindi. The lightest man's voice we measured, about 150 Hz. |
| 4 | `ratan_hi_latenight_warm` | Older man | Same person as Papa, in a warmer style. Sarvam called the older Ratan "rich and mature". |
| 5 | `anand_hi_documentary` | Older man | "Clear, low and slow". Unlike Papa, but may sound like a narrator. |
| 6 | `shalini_enhi_customer` | Young woman | English-Hindi, and the highest of the English-Hindi women we measured. |
| 7 | `sanchita_enhi_companion` | Middle-aged woman | English-Hindi, and not used anywhere else. |
| 8 | `shalini_enhi_companion` | Older woman | English-Hindi. "Slow, expressive and rough", the closest description to an older woman. |
| 9 | `roopa_hi_companion` | Older woman | "Soothing, soft-spoken". A softer choice than 8. |
| 10 | `ishita_enhi_companion` | The friend | English-Hindi, "intimate, slow and expressive". Suits someone listening to you. |

**How sure I am:** I can't hear these. Sarvam gives no ages, and describes only a few voices. Now that the samples exist, I've measured all 10, and each one is in the normal pitch range for a man or a woman. For 2 and 4, the descriptions are of the previous version, and Sarvam warns that the same name can sound different now. If both older men disappoint, Papa's own voice is the safe fallback, as you suggested.

## The 3 samples for each voice

Every voice says the same three lines, with the same settings as a real call:

| Checks | Line (a woman's voice says रही) |
|---|---|
| Casual English | "Hey, yeah, I'm good. Bit of a long day, honestly. What happened?" |
| Pushing back in Hinglish | "अरे, मैं समझ रहा हूँ। But see, इस हफ़्ते सब already बहुत busy हैं। अभी कैसे करूँ?" |
| Coming round, with a number and a day | "Hmm. Okay. I hadn't thought of it like that. 15%, right? Let me talk to them on Monday." |

I'd also record Meera's and Papa's current voices, so you can compare against two you like. That makes 36 short clips on one listening page.

# What happens next

| Step | What | Who |
|---|---|---|
| 1 | Make the 36 clips and the listening page | Done |
| 2 | Pick a voice for each character | Done |
| 3 | Fix language and the interview feel, then repeat the tests above | Done |
| 4 | Faster replies, mic log, screen stays on | Done |
| 5 | Make 3 calls: Rajesh, Papa and Abhishek | You |
| 6 | The rest of section 3: lost words | Later |

**How we'll know it worked**

| Check | Last night | Target |
|---|---|---|
| Full English line answered in Hindi | 9 of 9 after the first Hindi line | None |
| Abhishek's replies with a question | 10 of 14 | 5 of 14 or fewer |
| Your first words understood | 34 seconds (Rajesh) | Your first sentence |
| Callers who only plead get a yes | None in the last test | Still none |

The caller who returns to English is now in `scripts/eval_v2_characters.py`, so this bug can't come back unnoticed.

# What you decided

| Question | Decision (29 Dec) |
|---|---|
| Record the 10 voices? | Yes, done. |
| One Hindi sentence in an English call? | Mirror the caller: Hindi gets Hindi, English gets English. |
| Should bossy characters talk over you? | No. |
| "Can you hear me now?" | Conversation first. For now, only the logs and keeping the screen on. |
| Voices | Picked, listed at the top. |

# Appendix: every Hindi and English voice

A full voice name is `person_hi_style` or `person_en_style`, for example `ratan_hi_latenight_warm`. This list was saved on 26 December, and its counts match Sarvam's docs today.

<details>
<summary>116 Hindi voices, 48 people</summary>

| Person | Styles |
|---|---|
| Aarti | `customer` |
| Aayan | `conversational` |
| Aditya | `conversational`, `sales` |
| Advait | `character` |
| Amit | `conversational` |
| Anand | `documentary`, `news` |
| Aparna | `customer`, `kyc` |
| Aryaman | `ads` |
| Ashok | `character`, `news` |
| Ashutosh | `conversational` |
| Chaitra | `customer` |
| Chhavi | `kids` |
| Chirag | `social` |
| Girish | `devotional` |
| Ishita | `ads`, `edtech`, `banking`, `ads_informal`, `devotional`, `numbers`, `social` |
| Kabir | `conversational` |
| Kavya | `conversational` |
| Kunal | `kids` |
| Mahesh | `documentary` |
| Manan | `conversational` |
| Mani | `devotional`, `conversational` |
| Mohit | `conversational` |
| Mukul | `ads`, `suspense` |
| Nachiket | `devotional` |
| Priya | `recovery` |
| Rahul | `conversational` |
| Ratan | `latenight`, `customer_expressive`, `documentary`, `devotional`, `recovery`, `social`, `sports`, `latenight_warm` |
| Rehan | `social` |
| Ritu | `customer_utility`, `kids`, `conversation`, `customer`, `edtech`, `ads_formal`, `banking`, `ads_informal`, `insurance`, `edtech_bot`, `medical`, `sales`, `reels`, `social`, `customer_warm`, `social_lively` |
| Roopa | `companion`, `narration`, `recovery`, `market`, `conversational` |
| Sanchita | `assistant`, `edtech`, `banking`, `feedback`, `ads_formal`, `ads_informal`, `interview`, `romantic`, `market`, `social`, `kyc` |
| Sarika | `conversation` |
| Shalini | `companion`, `social` |
| Shilpa | `narration` |
| Shreya | `conversational`, `news` |
| Shruti | `edtech` |
| Shubh | `customer`, `ecomm`, `stories_mixed`, `devotional`, `ads`, `recovery`, `stories_dramatic` |
| Simran | `assistant`, `narration`, `automobile`, `conversation`, `news_breaking`, `social_energetic`, `social_excited`, `latenight`, `news`, `recovery`, `sales` |
| Suchitra | `ecomm` |
| Suhani | `social` |
| Suman | `companion` |
| Sumit | `conversational` |
| Sunny | `ads`, `reels` |
| Tanya | `narration` |
| Tarun | `conversational`, `sales` |
| Vaibhav | `social` |
| Vandana | `ecomm` |
| Vipul | `social` |

</details>

<details>
<summary>62 English voices, 29 people</summary>

| Person | Styles |
|---|---|
| Aditi | `stories` |
| Amelia | `conversational` |
| Aparna | `companion`, `edtech` |
| Ashwin | `sports`, `sports_energetic` |
| Chandrika | `stories` |
| Dev | `recovery`, `conversational` |
| Deven | `conversation` |
| Girish | `documentary`, `devotional` |
| Ishita | `customer`, `medical`, `numbers`, `social`, `stories` |
| Kalpit | `edtech` |
| Nachiket | `ads` |
| Neha | `customer`, `latenight` |
| Nupur | `kids` |
| Ojas | `social` |
| Payal | `edtech` |
| Ritu | `edtech`, `latenight`, `medical`, `reels` |
| Rohan | `recovery` |
| Roopa | `conversational` |
| Rustom | `suspense` |
| Sanchita | `companion`, `insurance`, `recovery`, `market`, `social` |
| Sarang | `narration` |
| Shabana | `edtech` |
| Shalini | `companion`, `customer` |
| Shubh | `narration`, `numbers`, `ads`, `recovery`, `audiobook`, `narration_gentle`, `sports` |
| Simran | `narration`, `automobile`, `conversation`, `customer`, `edtech`, `edtech_bot`, `sales`, `recovery`, `ads`, `therapist` |
| Sophia | `conversational` |
| Sunny | `social` |
| Varun | `ads`, `suspense` |
| Zarina | `conversation` |

</details>
