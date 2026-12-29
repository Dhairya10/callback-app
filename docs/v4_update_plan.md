# Callback v4 update plan: screens, a clear goodbye, and two files to edit

29 Dec 2026 · Status: **built, waiting for your test.** Your answers are in [Decisions](#decisions).

## Results

| Checked | Result |
|---|---|
| Prompts after the move to one file | The same as before for every character and gender setting |
| Agent tests | All 96 pass, with the AI replies faked |
| Every screen, at four phone sizes | No errors. Home fits without scrolling down to 660 px high, and scrolls by 17 px at 640. Calls were faked |
| Home, tricks and the start screen in Chrome | Match the board |
| Trick videos | All four hold the last frame and replay after 2 seconds |
| The goodbye, on a real call | Said in full (about 6 seconds), then the call ends straight away. End cuts it short |

**Not tested yet:** the OpenAI account ran out of credits, so there was no full creation call and no call with a character. That also means the time the description takes is still an estimate: about 6 seconds, with grey lines meanwhile.

## Summary

| # | Change | In short |
|---|---|---|
| 1 | Creation call ending | The friend says goodbye and tells you what comes next. The call ends and the character screen opens straight away |
| 2 | Home | Each row reads picture, name, green button. "Someone else?" stays fixed at the bottom, and more fits on a short phone |
| 3 | Character screens | Text is centered while you talk. The name and buttons stay put, and only the description scrolls |
| 4 | Debrief | All thoughts are the same size, and "Not quite like Neha?" becomes a quiet link with its own flow |
| 5 | Trick videos | A 2-second pause before each replay, set in the config file |
| 6 | One config file | Prompts, life facts, characters, voices and settings all move to `agent/config.yaml` |
| 7 | One copy file | Every word and button label on the screens moves to `web/copy.json` |

---

# 1. The creation call ends clearly

## What happens today

This is the end of your last creation call (Abhishek, 29 Dec, 8:13 AM):

| Time | What happened |
|---|---|
| 78.0 s | You: "I think that is pretty much it." |
| 78.6 s | Friend: "Okay, here's what I've got." |
| 78.6 to 91.3 s | Silence. The screen still shows a live call, with the bars and the red End button |
| 91.3 s | The description opens |

There are two causes:
1. **The line promises speech.** "Here's what I've got" sounds like the friend is about to read something out.
2. **The screen never says the call is over.** When the friend wraps up, the agent doesn't tell the app until the description is ready. Writing it takes about 10 seconds.

## The fix

**A. A new last line**, spoken and shown on screen:

> "Thanks, that's all I need. Next you'll see what I wrote down, and you can change anything. Bye!"

It is a fixed line, so everyone hears the same clear instruction. It will be in the config file, so you can reword it. It is longer than the friend's other lines, so it is set at 40 px instead of 52 to fit a short phone.

**B. The character screen opens straight away.** As soon as the last line has been spoken, the agent tells the app the call is over, and the app opens the same character screen you already have. There is no extra screen in between.

The text takes a few more seconds to write, so for that moment the screen shows grey lines where the name and description go, and the buttons are dimmed. Then the real text appears in the same place.

**How the ending changes for each case**

| The call ends because | Last line spoken? | Then |
|---|---|---|
| The friend has enough, or reaches 6 questions | Yes | Character screen |
| You go quiet | Yes | Same |
| You tap End, or the connection drops | No | Same |
| You said nothing about anyone | No | Home, as today |
| The text can't be written | Depends on the above | "We couldn't create them this time." with Try again, as today |

**How long the grey lines show.** Writing starts while the last line is being spoken, so the longer goodbye hides about half of it. In your Abhishek call that would have left roughly 6 seconds.

---

# 2. Screen updates from the wireframes

I compared the updated board with the app. These are the differences.

## Home

| Part | Today | New |
|---|---|---|
| "Someone else?" | Scrolls with the people | **Always visible**, fixed 14 px above the tricks bar. Only the people scroll |
| Panels, no created characters | At least 172 px each | Share the space, at least 120 px each. All three fit without scrolling down to a 660 px high screen |
| Panels, with created characters | 180 px | 150 px |
| Order in a row | Text on the left, picture on the right | **Picture, name and line, green button**, like a contact list |
| Picture | Fills the panel's height | On the left, at most 146 px high |
| Name and line | 32 px and 17 px, at the top | 29 px and 16 px, centered in the row's height |
| Green call button | Under the text | On the right, 14 px from the edge, centered in the row's height |
| Three dots | Dark square in the corner | No square, lined up above the green button |
| Names over 13 characters | 26 px | 22 px |

## While you talk to the friend

The big text sits near the top left today. It will be **centered both ways** in the space above the bars, for one line or four. The start screen gets the same layout.

## The description, after creating and from the three dots

| Part | Today | New |
|---|---|---|
| Picture | Always 236 px | 28% of the screen height, 236 px at most |
| Name | Scrolls away with the text | Stays under the picture |
| Description | 24 px text | 22 px, and the only part that scrolls. Always opens at the top |
| Long text | No sign there's more | A 56 px fade at the bottom, gone once you reach the end |

## Editing

| Part | Today | New |
|---|---|---|
| Picture | Always 212 px | Shrinks to 120 px on short screens |
| Text box | Fixed height, so the page scrolls | Takes the height that's left and scrolls inside. Text is 22 px instead of 24 |
| Cancel, Save, faces, Delete | Delete can fall off short screens | Always in view. Delete still hides while the keyboard is open |

## Debrief

| Part | Today | New |
|---|---|---|
| The three thoughts | Grow from 18 to 21 to 26 px | All 20 px. The first two are the same light grey, and the last keeps the color of its mark |
| "Not quite like Neha?" | A large blue strip, "Add more about her" | One underlined link **under** the two buttons, with no icon |
| Blue strip | Shared by the trick and Neha's link | Only for "Next time, try" |

**The new flow behind the link**

| Step | What opens | Ways out |
|---|---|---|
| 1. Tap "Not quite like Neha?" | The normal editing screen. Today it opens the description first | **Cancel:** back to the thoughts, at the same spot |
| 2. Save | Neha's description with the new text | **Back:** the thoughts. **Pencil:** edit again |
| 3. Call Neha | The countdown, then a call that uses the change | |

Three details behind this:
- **Old thoughts stay as they were.** If you change Neha's name or avatar, the debrief of the last call keeps the old ones.
- **Calling right after Save.** Her hidden side takes a few seconds to update, and the phone keeps ringing until it has. Today it gives up after 10 seconds and uses the old one. I'd raise that to 25, so a problem can't leave it ringing forever.
- **Deleting her** from here goes Home, as it does today.

## Where I'd differ from the board

The board still has a few older notes. I'd follow the right-hand column unless you say otherwise.

| The board says | I'd build |
|---|---|
| Last line: "Okay, here's what I've got." (notes and sample talks) | The new last line in part 1 |
| First line: "So, who is it?" | "So, who do you want to talk about?", as you asked earlier |
| Trick videos loop | They pause first, as in part 3 below |
| Trick videos fill the box and get cropped | The full video, as you asked last time |

---

# 3. A pause before trick videos replay

- When a video ends, it **holds its last frame for 2 seconds**, then plays again from the start.
- It works the same for all four tricks and for the single trick opened from a debrief.
- Swiping to another trick, or leaving, cancels the pause. The next video starts at once.
- The setting is `tricks.replay_delay_seconds` in the config file. `0` means no pause.

---

# 4. One config file

## The choice: YAML

The file will be `agent/config.yaml`. Prompts are long, and YAML lets you write them as normal paragraphs with comments beside them. In JSON, each prompt would be one long line full of `\n`, with no comments.

## What moves in

| Now | What it holds |
|---|---|
| `agent/settings.yaml` | Voices, models, timings |
| `agent/life_facts.yaml` | Life facts |
| `agent/scenarios/` (3 files) | Meera's, Papa's and Rajesh's hidden sheets |
| `agent/config.py` | The character prompt, the Hindi verb rules, the greeting |
| `agent/main.py` | Silence check-ins, the 20-minute nudge |
| `agent/creator.py` | The friend's prompt and fixed lines, and the prompts that write and update created characters |
| `agent/thought.py`, `evaluation.py`, `debrief.py` | The prompts for thoughts, the result and the debrief |
| New | The replay pause for trick videos |

The five old YAML files are deleted, so there is only one place to look.

## How it will look

The parts you'd change most come first.

```yaml
# ============ 1. PEOPLE ============
characters:
  meera:
    name: Meera
    voice: simran_enhi_customer
    personality: >-
      Always nice, never says yes. Warm, polite and careful with words...
    sample_lines:
      - "Ah, okay. Tell me."
    what_moves_them: >-
      Proof you can take to your boss...
    life_facts:
      - "Eight years in HR."
  papa: ...
  rajesh: ...

avatar_voices:            # created characters
  woman_young: simran_enhi_customer

# ============ 2. FIXED LINES ============
lines:
  creator_opening: "So, who do you want to talk about?"
  creator_closing: "Thanks, that's all I need. Next you'll see..."

# ============ 3. PROMPTS ============
prompts:
  character: |            # sent once, at the start of every call
    You are {name}, {relation}. {caller} is calling you on the phone.
    ...
  creator_friend: |
  write_character: |
  update_character: |
  thoughts: |
  result: |
  debrief: |

# ============ 4. SETTINGS ============
tricks:
  replay_delay_seconds: 2
models: ...
timings: ...
```

## Rules that keep it safe to edit

- **Words in `{curly brackets}` are filled in by the app.** A comment above each prompt lists the ones it can use.
- **The app checks the file when it starts.** If a voice is missing or a bracket is misspelled, the agent stops and says what to fix, so it can't fail in the middle of a call.
- **The answer format stays in code.** Five of the prompts must return data in an exact shape for the app to read. You edit the instructions, and the app adds the shape.
- **To apply a change,** restart the voice agent. Once deployed, run `fly deploy` from `agent/`.

## What stays out of it

| Not in the file | Why |
|---|---|
| API keys and `SHEET_SECRET` | They must never be committed. They stay in `.env` |
| Words on the screens, such as buttons and trick titles | They have their own file. See part 5 |
| `scripts/config.yaml` | It belongs to the old model tests, not the app |

**How the web app gets the pause.** The web app and the agent are deployed separately, so the web app can't read this file. It asks the agent for this one number when it opens, and use 2 seconds if the agent doesn't answer. It never receives prompts or hidden sheets, because those give away how to win a call.

**Moving the prompts must not change the conversations.** Before I delete the old files, I'll compare every prompt built the old way and the new way, for each character and each gender setting. Apart from the creation wording in part 1, they must match exactly.

---

# 5. One copy file

Every word on the screens moves to `web/copy.json`: headings, button labels, error messages, the names and lines of the three people on Home, and the trick titles and descriptions.

```json
{
  "home": {
    "title": "Who do you want to call?",
    "someoneElse": "Someone else?"
  },
  "debrief": {
    "title": "What {name} was thinking",
    "notQuiteLike": "Not quite like {name}?"
  }
}
```

- It holds words only: no colors, sizes or settings.
- `{name}` and other words in curly brackets are filled in by the app, so keep them.
- It is JSON because the web app can read that as it is. It is short lines, so JSON's lack of comments doesn't hurt here.
- **Which file for what:** anything a person **says or thinks** is in `agent/config.yaml`. Anything **printed on a screen** is in `web/copy.json`. One exception: the headline after a call is written by the AI, so its backup lines ("Papa said no.") are in the config file.

---

# Build order

| Step | What | How I'll check it |
|---|---|---|
| 1 | Config file | Old and new prompts match. All agent tests pass. A broken file gives a clear error |
| 2 | Copy file | No words left in the screens' code. Typecheck and build pass |
| 3 | Creation call ending | Tests for each way a call can end, plus a real creation call with a computer-generated voice |
| 4 | Trick pause | A full replay on each video, and swiping during the pause |
| 5 | Home, character screens, debrief | In the browser at 390 px wide and 844, 730 and 660 px high |
| 6 | "Not quite like" flow | Every way out in the table above, including the phone's Back button |
| 7 | Spec, README and diagrams | Updated in the same pass |

The config file goes first because the other steps add settings to it.

**Browser check:** last time, the Claude extension in your Chrome blocked local pages. To let me check step 5 there, allow `localhost` in the extension's site permissions.

# Decisions

| Question | Your answer |
|---|---|
| The new last line | Fine as it is. It's in the config file, to change later |
| A "writing" screen | No. The same character screen opens straight away |
| Words on the screens | In their own file, used only for copy and button labels |
| The green button on Home | Follow the updated board: right side, centered in the row |
