# Callback v7 update plan: clean speech, livelier characters, and Sarvam-105B in the debrief

29 Dec 2026 · Status: **built and checked for free. Not deployed, and not tried on the real AI or real calls yet.** Based on your six connected calls and one new character made on v6 today.

## Summary

| # | What you saw | What I found | Fix |
|---|---|---|---|
| 1 | Characters say "ellipsis" out loud | 5 replies had dots in them and 1 had a long dash. Nothing told the AI not to write them, and nothing removes them | Tell the AI not to, and clean every reply before it is spoken |
| 2 | Characters sit idle | Our own prompt holds them back: it says a reaction is "usually the whole reply" and to ask only when they must | Rewrite that part, and let them pick the conversation back up after a pause |
| 3 | Add Sarvam's LLM | One of today's debriefs came back without its moments, so there is a real job for it | Add Sarvam-105B as the secondary debrief model |

---

# 1. Speaking only words

## What happened

| Call | What the AI wrote |
|---|---|
| Amma | "हूँ**...** बोलो बेटा।" |
| Amma | "अच्छा, brand side**...** अब समझी।" |
| Amma | "हूँ**...** रोज़ की चिक-चिक से थक जाती होगी, बेटा।" |
| Papa | "अच्छा**…** ये तो मुझे पता ही नहीं था, बेटा।" |
| Papa | "शादी**…** अच्छा। ज़रा सोचने दो, बेटा।" |
| Papa | "बस मन वहीं अटका है, बेटा**—**अगर उससे भी ज़्यादा वक्त लगा तो?" |

The AI uses dots to show hesitation. Our prompt bans lists, stage directions and emojis, but not this. LiveKit removes only markdown and emojis, so the dots reach Sarvam as they are. Sarvam's docs don't say how the voice handles them. They do say it [doesn't support SSML](https://docs.sarvam.ai/api/getting-started/models/bulbul), the usual tags for controlling pauses.

## The fix

**A. A rule in the prompt.** It replaces "Only spoken words. No lists, no stage directions, no emojis."

```text
- Everything you write is read aloud by a voice, exactly as written. Use only words, numbers, full
  stops, commas, question marks and exclamation marks. Never write a row of dots, a dash between
  words, brackets, quote marks, asterisks, emojis, lists, or notes like "sighs" or "pauses".
- Show a feeling through the words you pick, like "Hmm." or "अरे!" or "Wait, what?"
```

The hello, the check-ins, the friend who helps create characters, and the sample lines written for new characters get the same rule.

**B. A clean-up step in the code,** because the AI can still slip. It runs on every reply before it reaches the voice:

| Written | Spoken |
|---|---|
| `हूँ... बोलो बेटा।` | `हूँ, बोलो बेटा।` |
| `शादी… अच्छा।` | `शादी, अच्छा।` |
| `बेटा—अगर` | `बेटा, अगर` |
| `I don't know...` | `I don't know.` |
| `(sighs) Okay.` | `Okay.` |

Hyphens inside words (चिक-चिक), decimals (3.5), % and ₹ stay as they are. The cleaned text is also what the character remembers, so it doesn't copy its own dots later in the call.

---

# 2. Livelier characters

## What happened

**You had to ask them to be interested, four times in three calls:**

| You said | They said | Then you had to ask |
|---|---|---|
| Papa, I love a boy and want to marry him | "I'd like to meet him first" | "Won't you ask me anything about him?" |
| Amma, I'm looking for a job on the brand side | "Okay, brand side... now I get it." | "Don't you want to ask me anything?" |
| Amma, I want to marry a boy | "Oh! Hmm, yes, kanna." | "Do you not have any questions?" |
| His name is Dhairya | "Oh, Dhairya! Hmm, yes, kanna." | "You are not asking me anything about him." |

*(The Hindi lines are translated here.)*

- Only 14 of their 72 replies had a question in them, and some of those came only after you asked for one.
- 12 of the 72 were a version of "बोलो" or "tell me", which hands the work back to you. Papa did it 6 times.
- After "now I get it", there were **8 seconds of silence** until you spoke.

## Why

These lines in our prompt cause it. I added them earlier, when characters talked too much and the calls felt like interviews. They went too far the other way.

| Line now | What it does |
|---|---|
| "React to it… That is usually the whole reply. Don't tag a question onto the end. Ask only when you can't go on without the answer." | Stops them being curious |
| "People who are upset, busy or bossy mostly say things. They don't ask things." | The same, for most characters |
| "If they say little, say little." | A short answer from you gets a short answer back, and the call stalls |
| For new characters: the first reaction is "never a question to ask" | Builds it into everyone you create |

Amma is partly in character, since you described her as lost and hard to reach. She can still drift off, but big news should bring her back.

## The fix

**A. A new part in the prompt.** It replaces the first three lines above.

```text
YOUR HALF OF THE CALL
- You are half of this conversation. You have your own opinions, worries and curiosity, so don't
  leave it all to the caller. They should never have to ask you to be interested.
- When they tell you something that matters, take it in, and then do what you really would: ask the
  one thing you most want to know, say what you honestly think, or say what worries you.
- If they give you a short answer, keep it going. Pick up something they said earlier, or tell them
  something small from your own day.
- "Tell me" or "बोलो" is fine when they say they have something to talk about. After that, bring
  something of your own.
- Mix it up. Sometimes you ask, sometimes you give your view, sometimes you tell. Ask one thing at a
  time, and never question after question. It's a chat, not an interview.
- Do all this in your own way. A busy person pushes for the point. A worried one asks about what
  scares them. A distracted one drifts off, and comes back when it matters.
```

**What stays:** short replies, one point at a time, no guessing why you called, and keeping what would change their mind private. So they shouldn't go back to long speeches or rush to the topic.

There is no fixed number of questions or turns. The AI decides.

The same news could then sound like this:

> **You:** I want to marry a boy.
> **Amma:** Marry? Wait, wait. Who is this boy, kanna?
> **You:** His name is Dhairya. He's Punjabi.
> **Amma:** Punjabi! So who's going to teach me to make chole? How did you two meet?

**B. They pick it back up after a pause.** Today, 10 seconds of silence gets "are you still there?". In v7, after **7 seconds** they carry on the conversation with a thought or a question about what you were discussing. If you stay quiet, the second check-in and the goodbye work as they do now.

- In today's calls, 3 of your 73 turns came after a pause that long, so it won't happen often.
- It suits the "hold the silence" trick, because people do tend to fill a silence. The debrief will be told how long you stayed quiet, so you still get credit for it.
- The time is one number in `agent/config.yaml`.

**C. New characters.** Their hidden side will also say what they'd be curious about. Amma and others you've already made get part A automatically.

---

# 3. Sarvam-105B in the debrief

## The models

| | Model | Job |
|---|---|---|
| Primary | OpenAI `gpt-6.3-astra` | Reads the call and writes the color, the headline, the moments and the trick |
| **Secondary (new)** | **Sarvam `sarvam-105b`** | Completes the debrief when any part of it is missing |

Both get the same prompt and the same transcript, and give the same kind of answer, so the screens don't change.

| After the primary has read the call | What Sarvam-105B does |
|---|---|
| Color, headline and moments are all there | Nothing |
| Color and headline are there, but no usable moments | Writes the moments and the trick, for that same color and headline |
| No color or headline within 12 seconds | Reads the whole call and writes everything |

If neither gives an answer, you see today's "couldn't read their mind" screen. This replaces the second try with the same model.

**It would have had work today.** Your 40-second call with Amma about lunch showed a headline, then "couldn't read their mind". The save finished within 3 seconds of the call ending, so it wasn't a timeout. Most likely the AI found no moment worth picking, but the log doesn't keep the reason. In v7 it will, and the prompt will ask for at least one moment in every call that gets a debrief.

## Setting it up

| | |
|---|---|
| New key or package | None. It uses the Sarvam key already on the server, and the OpenAI library we already have, because [Sarvam's API works with it](https://docs.sarvam.ai/api/getting-started/models/sarvam-105b) |
| Cost | Under ₹0.10 per debrief by my estimate, at ₹10 per million tokens in and ₹25 out. Sarvam calls this introductory pricing, **through the end of 2026**, so check the price after that |
| Limits | 60 requests a minute on pay as you go, far more than we need |

The settings go in `agent/config.yaml`. Swapping the two models means swapping the names, with no code change:

```yaml
  debrief:
    provider: openai
    model: gpt-6.3-astra
    effort: medium
    timeout_seconds: 12

  debrief_secondary:
    provider: sarvam
    model: sarvam-105b
    effort: low
    timeout_seconds: 20
```

Every saved call will record which model wrote which part, and `call_logs.py` will show it.

## Sarvam services in Callback

The app already uses three, so this makes **four**:

| Service | Model | What it does |
|---|---|---|
| Speech to text | `saaras:v4` | Turns your voice into words, in Hindi, English or a mix |
| Text to speech | `bulbul:v4-flash` | Every character's voice |
| Transliteration | Transliterate API | Shows Hindi in English letters on the screens |
| **Language model** | **`sarvam-105b`** | **Secondary model for the debrief** |

---

# What changes in the code

| File | Change |
|---|---|
| `agent/config.yaml` | The speech rule, "Your half of the call", the pause, the debrief prompt and the secondary model |
| `agent/config.py` | Reads and checks the new settings |
| `agent/rtc_utils.py`, `main.py`, `creator.py` | Clean every reply before it is spoken |
| `agent/llm_json.py` | Sends a request to OpenAI or Sarvam, depending on the setting |
| `agent/debrief.py` | Uses the secondary model as described above, and knows about silences a character filled |
| `agent/store.py`, `scripts/call_logs_viewer.html` | Save and show which model wrote the debrief, and why one failed |

No screen changes, so only the voice agent needs a new deployment. The tests, README, spec, `app_flow.md` and diagrams are updated in the same pass.

# Testing

- **Free, by me:** agent tests with made-up AI answers. They cover the clean-up, including dots that arrive in pieces, and every row in the Sarvam table above.
- **By you, on real calls:** tell Papa or Amma some big news and see if they ask about it, stay quiet once for about 8 seconds, and listen for any odd words.
- **No paid check of Sarvam-105B,** as you decided. The request is built from Sarvam's docs and tested against a made-up server, so its first real answer will come from a real call.

# Also noticed, not in this plan

- **Sound:** your phone reported playing the voice in all six connected calls and the creation call, even after breaks of 44 and 153 seconds. You confirmed you heard them all, so the v6 fix is holding up.
- **Repeated words:** while you described Amma, one sentence was written down about 20 times. The description came out fine. I don't know the cause yet.

# As built

- **Dots become a full stop when a new English sentence follows:** "Wait... What?" is spoken as "Wait. What?" Otherwise they become a comma, as planned.
- **Quote marks are removed too.** Papa's ‘कभी-कभी’ had them.
- **Sample lines of people you've already created** are cleaned when a call starts, so they can't teach the character to write dots.
- **No reply from anyone for about 32 seconds** now ends the call. It was 35, because the first step is 3 seconds shorter.
- **The website needed no changes.** It already waits long enough for a second model.

# Decisions

1. **Sarvam-105B stays secondary.** No experiments with the LLM for now.
2. **7 seconds** before a character picks the conversation back up.
