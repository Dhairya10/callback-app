# How a call becomes a debrief

![How a call becomes a debrief](./diagrams/app-flow.png)

## The steps

The prompts and models are in [`agent/config.yaml`](../agent/config.yaml).

| Step | What goes in | What comes out | Tool | Prompt |
|---|---|---|---|---|
| Say hello | Who they are | Their opening line | OpenAI `gpt-6.2-sol` | `character`, `greeting` |
| Speech to text | Your voice | Your words | Sarvam `saaras:v4` | none |
| Have you finished? | Your voice | Reply now, or wait a little | LiveKit | none |
| Reply | Who they are, and the call so far | What they say | OpenAI `gpt-6.2-sol` | `character` |
| Text to speech | What they say | Their voice | Sarvam `bulbul:v4-flash` | none |
| Private thought | Your line, their reply, and the last few turns | Three short thoughts, a mood, and worked, missed or hurt | OpenAI `gpt-6.2-sol` | `thoughts` |
| Result | The whole call | Green, amber or red, and a headline | OpenAI `gpt-6.3-astra` | `result`, `rewrite_headline` |
| Debrief | The whole call and the saved thoughts | 1 to 3 moments, and a trick to try | OpenAI `gpt-6.3-astra` | `debrief` |

## Good to know

- **The private thought never changes what they say.** It runs in the background, only for the face, the result and the debrief.
- **A call ends** when you tap End, they say goodbye, nobody speaks for about 35 seconds, or the connection is lost.
- **Your quotes in the debrief are your own words**, not rewritten by AI. Hindi is only changed to English letters, by Sarvam.
- **If too little was said to judge**, you see "Meera was just getting started." and there is no debrief.
- **A green result has no trick.**
- **The headline is always the AI's own.** If it's too long or breaks another rule, the AI writes it again once. A plain backup, like "Meera said yes.", shows only if that fails too or OpenAI can't be reached.
- **People you create** work the same way. Before that, a friend asks you about them on a voice call, and `gpt-6.3-astra` writes their description and their hidden side.
