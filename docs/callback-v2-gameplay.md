# Callback v2: how characters and gameplay work

28 December 2026. This responds to the "Callback v2 – Implementation & Evaluation Spec". It covers the principles behind characters and gameplay, not code or hosting. Exact on-screen copy lives in the wireframes, which don't show these changes yet.

## The idea in short

Callback is **character first**. Each person stands for one *kind* of hard conversation, and players bring their own situation and goal. Nobody has to read a story or fill in anything before a call.

The spec already does this for Rajesh, who is open to any problem with your boss. Meera and Papa are still tied to one topic each. The main change is to open them up in the same way.

## What we keep from the spec

1. **No locked secrets.** A fixed backstory, such as Papa's failed printing press, doesn't fit every situation a player might bring. Each character instead has a stance they show and a worry underneath it.
2. **Rajesh (boss) replaces Mr. Murthy (landlord).** A deposit dispute only works if both sides already know the numbers. Pushing back on a boss needs no setup.
3. **Characters accept the player's facts and challenge only the ask.** If something is unexpected, they ask one short question before reacting.
4. **The polite brush-off is the trap.** A promise to try sounds like a yes but fixes nothing, so it counts as amber.
5. **Off-topic calls get a human reaction.** Ask Meera about your rent and she is briefly confused, then steers back once.
6. **Natural speech.** No catchphrases or exaggerated accents.

## What we propose to change

### 1. Open up all three characters

| | Meera, HR | Rajesh, your boss | Papa |
|---|---|---|---|
| **Kind of conversation** | Get a yes from someone who follows policy | Say no to someone with power over you | Get family to back your decision |
| **Players might bring** | Raise, promotion, leave | Weekend calls, deadlines, workload | New job, new city, marriage |
| **Worry underneath** | Looking naive in front of her boss | Work slipping without warning, and him having to explain it to his own boss | Seeing you struggle with nothing to fall back on |
| **What moves them** | Proof she can take to her boss | Clear trade-offs, and staying firm | Feeling heard first, then a plan |
| **What shuts them down** | Comparing yourself to coworkers, sudden threats to quit | Blame, or refusing with no alternative | Being told he won't understand |
| **Polite brush-off** | Warmly puts it off to a later review | Promises to try | Asks you to wait a while |

Two rules follow from this:

- **Describe the person, not a topic.** Wherever the app introduces a character, it says what they are like. Naming a topic would make players think it's the only one allowed.
- **Open with an open question.** The character asks what's on your mind and doesn't guess why you called.

### 2. Make each person need a different approach

If naming the worry, giving a plan and pinning it down wins every call, they are one character with three faces. The "What moves them" row should decide the call.

### 3. Give each character a few life facts

Players will ask Papa whether he ever took a risk himself. Without set facts, the answer changes on every call. The facts add colour and are never the key to winning.

### 4. Make green harder to reach

The spec allows a green result after three real turns, which is too easy. A character should push back at least once and try their brush-off at least once before they can agree.

### 5. Characters only agree to what they can really give

The spec says Meera can't approve an exception alone, but one of its sample results has her saying yes to a raise. Her best result is a firm commitment to take your case to her boss, with your number and a date.

### 6. Cover calls with no ask

If the player talks but never asks for anything, the result is amber and says so.

## How a call plays out

1. The character picks up and asks what's on your mind.
2. You explain. They accept your facts and ask one real question.
3. They push back in their own way.
4. They offer their polite brush-off.
5. You notice it and pin them down, or you let it go.

| Result | When |
|---|---|
| **Green** | They agreed to something specific |
| **Amber** | A vague promise, only part of what you wanted, or no ask at all |
| **Red** | They refused, or you gave up what you wanted |

Calls under a minute are always amber, as in the spec.

## Creating your own character

This comes after the three characters work well. Players describe the person and how they behave. The AI fills in the rest of the same sheet: worry, what moves them, what shuts them down, brush-off and life facts. Players create characters, not scenarios.

**Still to decide:** whether this is part of the first release.

## How we'll check it

Call each character about three different topics, such as Meera about a raise, leave and a promotion. Every call should feel like the same person and end in a sensible result. If only one topic works, we go back to a fixed topic for that character.
