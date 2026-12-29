# Callback

**Practise the calls you keep putting off.**

Callback is a voice app for rehearsing hard conversations in Hindi, English or Hinglish. Call HR, your father or your boss, or create someone from your own life. After the call, you find out how it went and what they were thinking.

**Try it: [call-back.fly.dev](https://call-back.fly.dev).** It works best on your phone, with no install or sign-up.

<p>
  <img src="docs/images/home.png" width="260" align="top" alt="Home screen: call Meera from HR, Papa, or Rajesh your boss, or create someone else">
  &nbsp;&nbsp;
  <img src="docs/images/debrief.png" width="260" align="top" alt="After a call: three things the caller said to Papa, and the thoughts he had about each one">
</p>

## How it works

1. **Call** someone and talk about anything.
2. **See the result:** green, amber or red, with a one-line summary.
3. **Read their thoughts** on up to three things you said.
4. **Try again** with a trick that could help.

## Project architecture

![Your phone's browser connects through LiveKit to a Python voice agent. During the call, Sarvam Saaras turns speech into text, GPT writes the reply and Sarvam Bulbul speaks it. The debrief after the call uses GPT and Sarvam-105B](docs/diagrams/architecture.png)

## Getting started

You need Python 3.11 or 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22+, and keys for [LiveKit Cloud](https://cloud.livekit.io), [Sarvam AI](https://dashboard.sarvam.ai) and [OpenAI](https://platform.openai.com).

**1. Install**

```bash
git clone https://github.com/Dhairya10/callback-app.git
cd callback-app
uv sync --project agent
npm --prefix web install
```

**2. Add your keys**

```bash
cp agent/.env.example agent/.env
cp web/.env.example web/.env.local
```

- `agent/.env`: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `SARVAM_API_KEY` and `OPENAI_API_KEY`. Leave `SHEET_SECRET` empty.
- `web/.env.local`: the same three LiveKit values.

**3. Run**

```bash
# Terminal 1: voice agent
uv run --project agent python -m agent.main dev

# Terminal 2: website
npm --prefix web run dev
```

Open [localhost:3000](http://localhost:3000).

**On your phone:** phone browsers only allow the mic on `https`, so run `cloudflared tunnel --url http://localhost:3000` and open the link it prints. Anyone with that link can make calls on your keys, so stop it when you're done.

## Customise it

| File | What you can change |
|---|---|
| [`agent/config.yaml`](agent/config.yaml) | Characters, voices, prompts, models and timings. Restart the voice agent afterwards |
| [`web/copy.json`](web/copy.json) | Every word on the screens. Reload the page afterwards |

## Tests

```bash
uv run --project agent pytest -c agent/pyproject.toml tests -q
npm --prefix web run typecheck
```

They run offline and use no API credits.

## Deployment

Callback runs as two apps on Fly.io. See the [deployment guide](docs/deployment.md).

## Project structure

```text
agent/    Voice agent, prompts and debrief (Python)
web/      Website (Next.js)
tests/    Offline tests for the voice agent
tools/    Local call inspector for development
docs/     Design, diagrams and deployment guide
```

