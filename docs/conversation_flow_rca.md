# Why the calls feel robotic: root cause and fix plan

28 Dec 2026 · Status: **approved and built.** The causes below describe the app before the fix, so some line links have moved. [What we built and measured](#what-we-built-and-measured) is at the end.

## Summary

The characters sound robotic mainly because **we tell them to negotiate from a checklist, and hurry them through it**. Before every reply, a hidden note lists the negotiation steps they haven't done yet. From your second turn it says "Push back now", even if you haven't said why you called.

Three other things make it worse:

- They have almost no guidance on how people talk on the phone, so every reply is a full, finished paragraph that ends in a question.
- The app sometimes takes a short pause as the end of your turn and starts replying to half a sentence.
- One English word from you can switch a Hindi call to English.

A better model or a "sound more natural" line in the prompt won't fix this while the checklist stays. The main fix is to **drop the script**: the caller sets the pace, the character reacts like a person, and the scoring stays out of the character's head.

## What we decided

| Topic | Decision |
|---|---|
| Saying yes | The character decides. No code check and no required steps. |
| Private note | Removed. Nothing is sent before each reply. |
| Brush-off | No longer required. Characters do it only when it feels natural. |
| Greeting | Nothing hardcoded. The character decides how to pick up. |
| Language | Start in English, then follow the language the caller is really using. |
| Small talk | Open-ended. The caller decides, with no set number of exchanges. |
| Voices | Not part of the problem. The content is. |

## What I looked at

- Today's three v2 calls (Meera, Papa and your created boss, Abhishek) and the call where you created him.
- The 12 v1 calls from 27 December, to see which problems are old.
- The prompt, the hidden notes and the timing for each reply.

**Limits:** v2 has only three calls and 8 replies, so its numbers are small. The logs hold text and timings but no audio, so I can't judge the voices. The causes below come from matching the logs to the instructions behind them. They haven't been proven by re-running the calls with a fix.

## What went wrong in your calls

### Meera, 40 seconds

| | What was said | What her hidden note said |
|---|---|---|
| You | "Hey hi Meera, how are you?" | |
| Meera | "I'm good, thanks for asking. **What can I help you with today?**" | "You haven't pushed back yet; you haven't tried your brush-off yet" |
| You | "Sir mainly wanted to discuss." *(short pause)* | |
| Meera, written but never played | "I'm glad you called. **I can't commit to anything upfront**, but what did you want to discuss?" | **"Push back now"** |
| You | "The increment for this year." | |
| Meera | "I'm glad you brought it up. The standard increment is 5%, and with the budget we have, it may make more sense to revisit anything above that next quarter. What results from this year would you want us to consider?" | **"Push back now"** |

She refused before she knew what you wanted. Then, in one 40-word reply, she did four things: welcomed you, objected, brushed you off, and asked for the one thing that wins her over. You ended the call without answering.

### Papa, 67 seconds

You said you were thinking of moving to Bangalore. He never asked why, or how you felt about it. He went straight to rent, the deposit and what happens if the job fails. One reply later he was asking about the offer, worrying about probation, telling you not to go and postponing it for 2–3 months, all in 40 words.

You said "Okay." He switched to English, in the English voice: "So, shall we leave the move for now and talk again in 2–3 months?" That sounds like a meeting being closed, not a father.

### Abhishek, the boss you created

You described him as moody, aggressive and very dramatic. He said: "Yes, I can hear you now. Tell me, what's going on?" It was a short call, but nothing of him came through.

## The numbers

| | v1 (12 calls) | v2 (3 calls) |
|---|---|---|
| Typical character reply (median) | 28 words | 13 words |
| Typical turn from you (median) | 9 words | 6.5 words |
| Replies with a question in them | 93 of 151 | **7 of 8** |
| Longest reply | 55 words | 40 words |

v2 looks shorter overall only because its calls were mostly greetings and goodbyes. Once you named a topic, the next replies were 40 words (Meera) and 24 and 40 words (Papa). So **the long replies are an old problem**. The rush through the steps is worse in v2, because of the checklist.

## Root causes

In order of how much I think each one matters.

### 1. The scoring checklist became the script

**This is the main cause.** We set three conditions for a yes: the character has pushed back, has tried a brush-off, and has been moved by something you said. Before every reply we send it whichever ones are missing, so it tries to tick them off.

- The note lists what's missing ([session.py:123](../agent/session.py#L123)).
- "Push back now" depends only on it being your second turn or later, not on whether you've raised anything ([main.py:111](../agent/main.py#L111)).
- The next note says "Try your polite brush-off soon" ([main.py:113](../agent/main.py#L113)).
- The same note says whether a yes is allowed yet. That's only an instruction too: nothing in the code ever stopped a character from saying yes.
- The main prompt repeats the checklist as five numbered steps, with the brush-off "within your first few replies" ([config.py:372](../agent/config.py#L372)).

This came from the v2 spec (§3.2), which asked for an early brush-off so that a good player isn't kept waiting. In practice it squeezed the whole negotiation into one or two replies.

### 2. Nothing in the call allows small talk

- All three opening lines ask for the agenda: "what's on your mind?", "कुछ ज़रूरी बात करनी थी?", "What did you want to talk about?"
- The prompt then says they have "already picked up and asked what they want", so "how are you?" is treated as a delay.
- Each character's first reaction is defined as a work question. Papa's is "the most practical question first, such as money".

People usually greet, settle in, react, and then ask. None of that is described anywhere.

### 3. The length rule invites full paragraphs

The only rule on length is "One to three short, natural spoken sentences" ([config.py:405](../agent/config.py#L405)). v1 had almost the same line. The model often uses all three, and each sentence gets its own job.

Nothing says that a reply can be just "Hmm" or "अच्छा?", that one reply should make one point, or that a short message should get a short answer. Of about 850 words in the prompt, about 160 cover how to speak, and most of those are about language, script and number format.

### 4. The characters are described, but never shown

Meera has instructions like "warm, polite and careful with words", but no examples of her talking. The model fills the gap with a polite customer-service style.

It also copies the few phrases it does get:

| In our instructions | What was said |
|---|---|
| "You sound pleased they came to you" | "I'm glad you brought it up." |
| "So, next quarter then?" (prompt example) | "So, shall we leave the move for now…?" |
| "Got it. Anything else about…" (creator friend) | "Got it" in 4 of the friend's 5 replies |

Created characters have it worse. Their hidden sheet has no "how they talk" field at all, so "very dramatic" survives only as a line in the description.

### 5. They give away how to win

The character is told exactly what moves them ([config.py:355](../agent/config.py#L355)), but not to keep it to themselves. So Meera asked, "What results from this year would you want us to consider?" That sounds like a form, and it spoils the game, because finding that out is the skill being practised.

### 6. They start replying to half a sentence

The app treats about 0.6 seconds of quiet as the end of your turn: 350 ms in speech recognition ([settings.yaml:34](../agent/settings.yaml#L34)) plus 250 ms after it ([main.py:461](../agent/main.py#L461)). People often pause longer than that while thinking.

It happened in 2 of the 8 turns, both times as you were getting to your point. You were lucky: you carried on before the wrong reply was played. With a longer pause, the character would have talked over you.

### 7. One English word changes the language

The language is chosen from your latest message alone ([main.py:124](../agent/main.py#L124)). "Okay." has no Hindi in it, so Papa was told to answer in English, and the voice changed too.

### 8. The friend who helps you create a character reads a form

It asked "Anything else about Abhishek?" **twice in a row**, after you'd already said "No, I think that's it." When one question is left, the code always asks for that line, even if it has just been said ([creator.py:469](../agent/creator.py#L469)). This is a plain bug.

### Not causes

- **The voices.** You confirmed the problem is what they say.
- **Response speed.** Once the app decided you'd finished, replies started in about 0.9 to 1.5 seconds. That's worth improving later, but it doesn't explain the content.

## The fix

The rule behind all of it: **the character runs the conversation. Code only handles what a person on the phone can't.**

| The character decides | Code handles |
|---|---|
| How to greet, and how long to chat | A silent mic, or nobody speaking |
| When to object, dodge, go quiet or go cold | A lost connection |
| Whether you've changed their mind | One nudge to wrap up, only if a call reaches 20 minutes |
| How much to say, in which language, and when to say bye | |

### A. Remove the script and the private note (causes 1, 2 and 5)

- Delete the five numbered steps. No stages or turn counts replace them.
- **Delete the private note before each reply**, and the code that works out whether a yes is allowed. Even a softer "don't agree yet" would remind them of a negotiation while you're still asking how they are.
- Say once, in the character's main instructions, what it takes to change their mind and how they react to being hurt. They can see the whole conversation, so they can judge it themselves.
- What would change their mind stays private. If you ask them directly, they can answer, because asking is a skill we want to reward.

**What stays:** the background check after each reply still runs for the live face, the thoughts, the result and the debrief. It no longer steers what the character says. The result still matches the call, because it's judged from what was actually said.

**The risk:** a character might give in too easily. We'd see that in the test calls with callers who only plead or repeat themselves. If it happens, the first fix is that character's instructions, not a new rule in code.

### B. Let them greet in their own way (cause 2)

The character makes up its own greeting for each call, knowing only who is calling. It's written while the phone is still ringing, so you may hear slightly more ringing but no silence after pickup. If it isn't ready within 3 seconds, they just say "Hello?".

### C. Make replies sound spoken (cause 3)

Replace "one to three sentences" with guidance on how people talk on the phone. No word limit is enforced in code, because cutting someone off mid-sentence would sound worse.

### D. Show how each person talks (cause 4)

Each character gets a few sample lines in their YAML file, which you can edit. Created characters get a "how they talk" field and sample lines too, written from what the player said. Characters that are already saved, like Abhishek, need to be created again to get these.

**Risk:** the model may repeat the samples word for word, as it does with our examples now. They'll be marked as style only, and the checks below look for copied lines.

### E. Start in English, then follow the caller (cause 7)

- The character judges the language from the whole conversation. A stray "okay" or "sure" isn't a switch.
- The voice follows the main language of each reply. Today a single Hindi word at the start switches the whole reply to the Hindi voice, so "अच्छा, tell me" would come out wrong.

### F. Let people finish (cause 6)

Use LiveKit's built-in detector, which listens for whether you sound finished instead of only counting silence. It's already part of our installed version, and LiveKit's docs list Hindi. It runs on LiveKit's cloud, with a smaller local version as backup, so we need to check whether it adds cost, and test it on Hinglish. If it does badly, the fallback is to wait about 1 second, which makes every reply slower.

### G. Fix the friend who helps create a character (cause 8)

Never ask the last question twice, stop feeding it "Got it", and follow up on what the player says. "Dramatic how?" is better than the next question on a list.

## The exact wording, for your review

This is what the characters would be told. Edit anything that doesn't sound right.

### 1. The greeting

> Your phone is ringing, and it's {caller}. Pick up the way you would. Just a hello, in a few words, in English. Don't guess why they called, and don't offer to help. Leave the rest to them.

### 2. On the call (replaces the five steps)

> This is an ordinary phone call between two people who know each other. There is no order to follow.
>
> - Follow the caller. If they want to chat, chat. If they come straight to the point, go with them.
> - You don't know why they called. Until they tell you, don't guess, don't object and don't bring up problems.
> - When they tell you, take it in first. You might be surprised, curious, worried or quiet.
> - If something bothers you, say it when it comes up. One thing at a time, and let them answer.
> - If you don't want to deal with something, you can dodge it the way you usually do. You don't have to.
> - What would change your mind is private. Don't bring it up yourself. If they ask you directly, you can be honest.

The line about believing what the caller says about their own life stays as it is.

### 3. How you speak (replaces the length rule)

> - Talk the way people talk on the phone, not the way they write. Most replies are a few words or one simple sentence. "Hmm." or "अच्छा?" can be a whole reply.
> - Say one thing, then let them talk. You don't need to end with a question.
> - Match the caller. If they say little, say little.
> - Say more only when you really would, like when you're telling a story or you're upset.
> - Don't sound like customer service. Never say things like "What can I help you with today?" or "I'm glad you brought it up."
> - Start in simple Indian English. If the caller speaks Hindi or a mix, switch with them and stay there. A single "okay" or "sure" doesn't mean they've switched. *(Changed on 29 Dec: "stay there" kept them in Hindi after the caller went back to English. See the [v3 plan](v3_update_plan.md).)*

### 4. Changing your mind (replaces the private note)

> - You have your own view, and you don't change it just because someone asks nicely or keeps asking. You change it when something they say really gets through to you.
> - Whether that has happened is your call. If you're not convinced, stay unconvinced.
> - Agree only to something specific that you can really give. If you say yes, mean it, and say exactly what you're agreeing to.
> - The first time they do what shuts you down, go cold and let it show. You warm up if they own it, or say something that really gets through. If they do it again, it's a no.
> - Wrap up when the conversation feels done, or when you're going round in circles.

The most they can really agree to is already in each character's sheet, and stays there.

### 5. First reactions and sample lines

The current sheets script the first reaction, such as "ask the most practical question first". These would replace that. Hindi is shown here in English letters, but will be stored in Hindi script so the voice reads it properly.

| | First reaction | Sample lines (style only) |
|---|---|---|
| **Meera** | You listen and stay friendly. You're in no hurry to give your view. | "Ah, okay. Tell me." · "Hmm. That's a tough one." · "See, it's not only my call." · "Good, good. Just one of those weeks." · "Let me see, na." |
| **Papa** | It worries you, and that shows before you say why. | "Achanak? Kya hua?" · "Hmm. Sun raha hoon." · "Khaana khaya?" · "I'm not saying no, beta. I'm only asking." · "Dekhte hain. Itni jaldi kya hai?" |
| **Rajesh** | You agree quickly in general, only half listening. | "Haan, tell me, tell me." · "Wait, which Saturday?" · "Arre, this week is mad for everyone." · "No no, I get it." · "We'll figure it out, na." |

## How the same calls should feel

These show the feel I'm aiming for. They aren't scripts, and two calls should never go the same way.

**Meera, with a caller who chats first**

> **Meera:** Hi Dhairya! How are you?
> **You:** Hey, I'm good. How are you?
> **Meera:** Good, good. Appraisal season, so you can imagine.
> **You:** Ha, yeah. Actually, that's why I called. My increment.
> **Meera:** Ah. Okay, tell me.
> **You:** I think 5% is too low for the year I've had.
> **Meera:** Hmm. 5% is what everyone's getting, though.

**Papa, with a caller who gets straight to it and speaks Hindi**

> **Papa:** Hello? Dhairya?
> **You:** Papa, main Bangalore shift hone ka soch raha hoon.
> **Papa:** Bangalore? Achanak?
> **You:** Haan, ek job dekhi hai wahan.
> **Papa:** Achha. Kaisi job?
> **You:** Package theek hai.
> **Papa:** Package toh theek hai beta. Rahoge kahan?

The objections still come, but one at a time, and after they've listened.

## How we'll know it worked

First, replay the opening turns from today's calls with the old and new wording, side by side. Then extend `scripts/eval_v2_characters.py`, which currently checks who wins but not how the character sounds. It should also try a chatty caller, a blunt one, one who gives one-word answers, and one who changes language mid-call.

**These numbers are only for measuring. The characters never see them.**

| Check | Latest calls | What we want |
|---|---|---|
| Typical reply once a topic is raised | 24 words | About 12 or fewer |
| Replies with a question | 7 of 8 | Clearly fewer |
| Objecting before knowing why you called | Yes (Meera's unplayed reply) | Never |
| Objection and brush-off in the same reply | 2 of 3 calls | Rare |
| Language changed by a one-word reply | Yes (Papa) | Never |
| Lines copied from our instructions | Yes | Never |
| Same greeting on every call | Yes, hardcoded | It varies |
| Winning still takes skill | Not measured | Callers who only plead or repeat themselves don't get a yes |

The last row matters most, because nothing in code holds back a yes any more. After these checks, the real test is you calling each of them.

## What we built and measured

Everything in fixes A to G is in. Your own lines from the logged calls were replayed with the old and new wording:

| Check | Old wording | New wording |
|---|---|---|
| Typical reply | 19 words | 9 words |
| Longest reply | 46 words | 16 words |
| Replies with a question | 13 of 14 | 7 of 14 |
| "Okay." switched Papa to English | Yes | No |
| Same greeting every time | Yes | No, 5 or 6 different ones in 6 tries |

**Does winning still take skill?** In 5 simulated calls where the caller only pleaded, nobody got a yes. All 4 with a skilled caller did. Rajesh first gave part of the ask to a pleader, so his first reaction now says that agreeing quickly is "a reflex, not a real yes". These are small samples: `scripts/eval_v2_characters.py` runs the full set.

**Changed while building:**
- **Greetings:** asked for one hello, the model wrote "Hello, Dhairya." nearly every time. It now writes five and code picks one.
- **"I hear you"** kept coming back, so it joined the lines they are told not to say.
- **Papa's fixed lines** (silence check-ins and his usual way of dodging) are in English now, to match starting in English.
- **Waiting for people to finish:** we use our own cut-off, because LiveKit's own one for Hindi made most finished Hinglish lines wait too. It is `finished_score` in [settings.yaml](../agent/settings.yaml). The first 7,500 checks a month are free. The local backup is off, because it needs over 300 MB and the server has 512 MB. If LiveKit can't answer, the app waits 0.6 seconds, as before.

**Still to judge by ear:** real calls with your own voice, especially the pauses and Hinglish.
