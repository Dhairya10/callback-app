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
| Read the call, once, after it ends | Who they are, and every line that was said | Green, amber or red, a headline, 1 to 3 moments with their thoughts, and a trick to try | Primary: OpenAI `gpt-6.3-astra` | `debrief` |
| Complete the debrief, when any part of it is missing | The same, and the headline if you have already seen it | The missing parts | Secondary: Sarvam `sarvam-105b` | `debrief`, `debrief_finish` |

## Good to know

- **Nothing is judged during the call.** A call with 12 replies makes 14 OpenAI requests: the hello, the 12 replies, and one read at the end. Sarvam-105B is asked only when that read leaves something out.
- **The color and headline show first,** as soon as the AI has written them. The moments follow in the same answer. If you tap before they're ready, you see the waiting screen.
- **The changing faces while you wait are random.** They say nothing about how the call went. On the call itself, the portrait stays still.
- **A call ends** when you tap End, you have both said goodbye, nobody speaks for about half a minute, or the connection is lost.
- **Your quotes in the debrief are your own words**, not rewritten by AI. Hindi is only changed to English letters, by Sarvam.
- **If too little was said to judge**, you see "Meera was just getting started." and there is no debrief.
- **If you go quiet for 7 seconds,** they pick the conversation back up themselves.
- **Only words are spoken.** Dots, dashes and notes like "(sighs)" are removed from every reply before the voice gets it.
- **A green result has no trick.**
- **If neither debrief model gives an answer,** you see "We couldn't read Papa's mind this time." The app never guesses a result.
- **People you create** work the same way. Before that, a friend asks you about them on a voice call, and `gpt-6.3-astra` writes their description and their hidden side.
