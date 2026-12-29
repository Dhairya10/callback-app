# Callback

**Practise the calls you keep putting off.**

Callback is a voice app for practising hard conversations in Hindi, Hinglish or English. You call Meera (HR), Papa or Rajesh (your boss), or create someone you know. After the call you see how it went and what they were thinking.

It runs on **LiveKit** (calls), **Sarvam AI** (`saaras:v4` speech to text, `bulbul:v4-flash` voices, transliteration, and `sarvam-105b` as the secondary debrief model) and **OpenAI** (`gpt-6.2-sol` for the character, `gpt-6.3-astra` for the result, the debrief and created characters).

The full design is in [the v2 spec](docs/Callback%20v2%20%E2%80%94%20Implementation%20%26%20Evaluation%20Spec.md).

---

## What's where

```text
sarvam-app/
├── agent/                 # Python voice agent, results and debrief, private server on :8082
│   └── config.yaml        # Characters, life facts, voices, prompts, models, timings
├── web/                   # Next.js app
│   └── copy.json          # Every word and button label on the screens
├── tools/                 # Local call inspector (http://127.0.0.1:8090)
├── tests/                 # Offline tests, no API calls
└── docs/                  # Spec and diagrams
```

---

## 1. Set up

You need **Python 3.11 or 3.12** with [**uv**](https://docs.astral.sh/uv/), **Node.js 22+**, and keys for LiveKit Cloud, Sarvam AI and OpenAI. PostHog is optional.

```bash
uv sync --project agent
npm --prefix web install

cp agent/.env.example agent/.env
cp web/.env.example web/.env.local
```

- **`agent/.env`**: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `SARVAM_API_KEY`, `OPENAI_API_KEY`. Leave `SHEET_SECRET` empty locally.
- **`web/.env.local`**: the same three LiveKit values. The defaults are fine for the rest.

---

## 2. Run locally

```bash
# Terminal 1: voice agent
uv run --project agent python -m agent.main dev

# Terminal 2: web app, then open http://localhost:3000
npm --prefix web run dev

# Terminal 3 (optional): watch each call live at http://127.0.0.1:8090
uv run --project agent python tools/inspector.py
```

The inspector needs `DEV_TRACE=1` in `agent/.env`. It is for development only.

### Test on your phone

Phone browsers only allow the mic on `https`, so open the app through a Cloudflare tunnel. With terminals 1 and 2 running:

```bash
brew install cloudflared   # once
cloudflared tunnel --url http://localhost:3000
```

Open the `trycloudflare.com` link it prints on your phone.

- The link changes every time you restart the tunnel, and created characters are saved per link.
- Anyone with the link can make calls on your API keys, so stop the tunnel with `Ctrl+C` when you're done.

---

## 3. Change things without code

There are two files:

- **[`agent/config.yaml`](agent/config.yaml)**: anything a person says or thinks, plus settings. Restart the voice agent after a change. A typo stops it from starting and tells you what to fix.
- **[`web/copy.json`](web/copy.json)**: anything printed on a screen. Reload the page after a change, or rebuild if the app is deployed.

Keep the words in curly brackets, like `{name}`. The app fills them in.

| To change | Edit |
|---|---|
| Meera, Papa and Rajesh: life facts, voice, what moves them, what they can agree to | Section 1 of `agent/config.yaml` |
| Voices for the six avatars and the friend who helps create a character | Section 1 of `agent/config.yaml` |
| Lines that are always said word for word, like the friend's goodbye | Section 2 of `agent/config.yaml` |
| Prompts | Section 3 of `agent/config.yaml` |
| Models, silence timings, how long to wait for someone to finish (`turns`), the pause before a trick video replays (`tricks`) | Section 4 of `agent/config.yaml` |
| Headings, buttons, error messages, trick titles | `web/copy.json` |
| Ringtone | Replace [`web/public/audio/ringtone.mp3`](web/public/audio/ringtone.mp3) |

To hide "Someone else?", set `NEXT_PUBLIC_ENABLE_CUSTOM_CHARACTERS=0` in `web/.env.local` and rebuild the web app.

---

## 4. Test

```bash
uv run --project agent pytest -c agent/pyproject.toml tests -q
npm --prefix web run typecheck
npm --prefix web run build
```

---

## 5. Deploy to Fly.io

See [docs/deployment.md](docs/deployment.md) for the full guide: setting up both apps, testing them, updating, costs and common problems.
