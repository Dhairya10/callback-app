# Callback

**Practise the calls you keep putting off.**

Callback is a voice app for practising hard conversations in Hindi, Hinglish or English. You call Meera (HR), Papa or Rajesh (your boss), or create someone you know. After the call you see how it went and what they were thinking.

It runs on **LiveKit** (calls), **Sarvam AI** (`saaras:v4` speech to text, `bulbul:v4-flash` voices, transliteration) and **OpenAI** (`gpt-6.2-sol` for the character and their thoughts, `gpt-6.3-astra` for the result, the debrief and created characters).

The full design is in [the v2 spec](docs/Callback%20v2%20%E2%80%94%20Implementation%20%26%20Evaluation%20Spec.md).

---

## What's where

```text
sarvam-app/
├── agent/                 # Python voice agent, results and debrief, private server on :8082
│   ├── life_facts.yaml    # Personal details of Meera, Papa and Rajesh. Edit freely
│   ├── settings.yaml      # Voices, models, timings
│   └── scenarios/         # The rest of each built-in character
├── web/                   # Next.js app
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

Restart the voice agent after any change.

| To change | Edit |
|---|---|
| Life facts | [`agent/life_facts.yaml`](agent/life_facts.yaml) |
| Voices, one per person and one per avatar | `voices` in [`agent/settings.yaml`](agent/settings.yaml) |
| Models, silence timings, how long to wait for someone to finish (`turns`), the 20-minute nudge to wrap up | [`agent/settings.yaml`](agent/settings.yaml) |
| What moves each character, and what they can agree to | [`agent/scenarios/`](agent/scenarios/) |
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

## 5. Deploy to Fly.io (Singapore)

### Voice agent (`sarvam-agent`, private, with a 1 GB volume)

```bash
cd agent
fly launch --no-deploy --copy-config
fly volumes create sessions_data --region sin --size 1
fly secrets set \
  LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... \
  SARVAM_API_KEY=... OPENAI_API_KEY=... POSTHOG_API_KEY=... \
  SHEET_SECRET="$(openssl rand -base64 32)"
fly deploy
```

- Set `SHEET_SECRET` once and don't change it. It locks each created character's hidden side, so a new value makes saved characters unreadable.
- Don't set `DEV_TRACE` in production.
- The agent has no public address. The web app reaches `:8082` over Fly's private network.

### Web app (`callback-web`, public)

```bash
cd web
fly launch --no-deploy --copy-config
fly secrets set LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...
fly deploy
```

PostHog and hiding "Someone else?" are set at build time, so pass them to the deploy: `fly deploy --build-arg NEXT_PUBLIC_POSTHOG_KEY=... --build-arg NEXT_PUBLIC_ENABLE_CUSTOM_CHARACTERS=0`.

### Read production calls locally

```bash
fly ssh sftp get /data/sessions ./agent/logs/prod_sessions -a sarvam-agent
uv run --project agent python tools/inspector.py --dir ./agent/logs/prod_sessions
```
