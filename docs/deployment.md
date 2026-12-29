# Deploy Callback to Fly.io

Callback runs as two Fly apps in Singapore (`sin`):

| App | Folder | What it does | Public? |
|---|---|---|---|
| `sarvam-agent` | [`agent/`](../agent/) | Holds the voice calls, writes results, stores call files | No |
| `call-back` | [`web/`](../web/) | The website | Yes, at `https://call-back.fly.dev` |

- LiveKit Cloud connects the two during a call. The agent connects out to LiveKit, so it needs no public address.
- The website also talks to the agent directly, over Fly's private network, at `http://sarvam-agent.internal:8082`. **Both apps must be in the same Fly organization** for that to work.
- **Deploy the agent first**, then the website.

Run every command from the project's root folder.

---

## 1. Before you start

- **Fly account with a card added.** Without a card, Fly stops each machine after 5 minutes, which would cut off calls.
- **OpenAI credits.** Without them characters can't reply.
- **`agent/.env` and `web/.env.local` filled in**, as for running locally. The steps below copy the keys from there, so you never paste one into a command.
- **Uncommitted changes count.** Fly deploys the files in your folder, not your last commit.

Install the Fly tool and log in:

```bash
brew install flyctl
fly auth login
```

## 2. The agent's machine

[`agent/fly.toml`](../agent/fly.toml) is set up for **2 to 3 calls at once**, so there's nothing to change before the first deploy:

```toml
swap_size_mb = 512           # spare room on disk for short spikes in memory

[[vm]]
  size = "shared-cpu-1x"
  memory = "1gb"
```

**Memory.** Measured on a Mac in production mode, so expect somewhat different numbers on Fly:

| Calls at once | Memory used |
|---|---|
| 0 | about 350 MB |
| 1 | about 570 MB |
| 2 | about 790 MB |
| 3 | about 1,000 MB, so this is where the swap may be needed |

On Fly itself, the machine used about 490 MB with no calls (29 Dec 2026, including the system's own share). That's about 140 MB more than on the Mac, so expect the third call to use some swap.

**Processor.** One call used about 10% of a core on the Mac. Fly guarantees this machine 6.25% over time and lets it save up unused time for busy moments. That should cover a few calls after the machine has been idle for a while, but only a test on Fly will show it.

**When to go bigger:**

| If you see | Change in `agent/fly.toml`, then deploy the agent |
|---|---|
| "Out of memory" in the log, or the agent restarting during calls | `memory = "2gb"` |
| Voices stuttering, or a third call that nobody picks up | `size = "shared-cpu-2x"` with `memory = "2gb"` |

## 3. Create the two apps

```bash
fly apps create sarvam-agent -o alpha-471
fly apps create call-back -o alpha-471
```

`alpha-471` is the Alpha organization, which has the card. Both apps have to be in it. (`callback` itself belongs to someone else.)

App names are shared by everyone on Fly. If one is taken, pick another and change it in these places, and in the commands below:

| Renamed | Change |
|---|---|
| Agent | `app` in `agent/fly.toml`, **and** `AGENT_INTERNAL_URL` in `web/fly.toml` |
| Website | `app` in `web/fly.toml` |

## 4. Deploy the agent

**Create its storage.** Call files are kept here. Fly warns that one volume has no spare copy, which is fine for this app.

```bash
fly volumes create sessions_data --region sin --size 1 -a sarvam-agent
```

**Add the keys.** This copies only the ones production needs:

```bash
grep -E '^(LIVEKIT_URL|LIVEKIT_API_KEY|LIVEKIT_API_SECRET|SARVAM_API_KEY|OPENAI_API_KEY|POSTHOG_API_KEY)=.' agent/.env \
  | fly secrets import -a sarvam-agent
```

> Don't import the whole `.env`. It would also bring over your local folder path and `DEV_TRACE`, and call files would no longer be saved to the volume.

**Add the key that locks created characters.** Do this once, before anyone uses the app:

```bash
fly secrets set SHEET_SECRET="$(openssl rand -base64 32)" -a sarvam-agent
```

Don't change it later. A new value makes the characters people already created unreadable.

**Deploy:**

```bash
(cd agent && fly deploy)
```

**Check it:**

```bash
fly logs -a sarvam-agent
```

Look for these two lines, then press `Ctrl+C`:
- `registered worker`: it's connected to LiveKit and can take calls.
- `Private debrief reader listening on [::]:8082`: the website can reach it.

## 5. Deploy the website

**Add the keys.** It needs only the three LiveKit ones, from the same LiveKit project as the agent:

```bash
grep -E '^(LIVEKIT_URL|LIVEKIT_API_KEY|LIVEKIT_API_SECRET)=.' web/.env.local \
  | fly secrets import -a call-back
```

**Deploy:**

```bash
(cd web && fly deploy --ha=false)
```

**What `--ha=false` does.** HA means high availability. By default, Fly's first deploy of a public app starts **two** machines, so the site stays up if one fails. This flag starts one. You don't need two for a demo: you'd pay for both, and each would count the limit of 30 calls an hour separately. It matters only when Fly is creating machines, but it's safe to leave in every time. The agent doesn't need it, because Fly starts only one machine for an app with a volume.

**Optional settings.** These are built into the site, so they go in the deploy command, and you need to repeat them **on every deploy**:

| To | Add to `fly deploy` |
|---|---|
| Turn on PostHog | `--build-arg NEXT_PUBLIC_POSTHOG_KEY=your_key` |
| Hide "Someone else?" | `--build-arg NEXT_PUBLIC_ENABLE_CUSTOM_CHARACTERS=0` |

## 6. Stop your computer from answering real calls

Your local agent and the deployed one use the same LiveKit project and the same name, `callback-agent`. **If your local agent is running, LiveKit can send it a real user's call.**

Give the local one its own name, in both `agent/.env` and `web/.env.local`:

```bash
LIVEKIT_AGENT_NAME=callback-agent-dev
```

Restart both local programs afterwards. Leave the name in the two `fly.toml` files as it is.

## 7. Test it

1. **Can the website reach the agent?** This should print `{"ok": true}`:
   ```bash
   fly ssh console -a call-back -C "wget -qO- http://sarvam-agent.internal:8082/health"
   ```
2. Open `https://call-back.fly.dev` **on your phone** and allow the mic.
3. Call Meera, talk for a minute and hang up. You should see a result, then her thoughts.
4. Tap "Someone else?", describe a person, and check that their description appears.
5. Edit that description, save it and call them.
6. Make two or three calls at the same time from different phones, and check the memory:
   ```bash
   fly ssh console -a sarvam-agent -C "cat /proc/meminfo"
   ```
   If `MemAvailable` gets close to 0, or the voices stutter, go bigger as shown in step 2.

---

## Before the demo

- **Deploy at least a few hours ahead.** A new machine starts with almost no saved-up CPU allowance and builds it up while idle.
- **Don't deploy while people are calling.** It cuts off live calls.
- Check your OpenAI and Sarvam credits.
- Quit your local agent.

## Update it later

| You changed | Run |
|---|---|
| `agent/config.yaml` or anything in `agent/` | `scripts/deploy.sh agent` |
| `web/copy.json` or anything in `web/` | `scripts/deploy.sh web`, plus any optional settings |
| Both | `scripts/deploy.sh` |
| A key | `fly secrets set NAME=value -a <app>`, which restarts the app |

The script runs the free tests, warns you if somebody seems to be on a call, asks before it deploys, and checks that the new version is up.

**Without the script** (`scripts/` is ignored by git, so it's only on the computer it was written on), run the same steps yourself, agent first:

```bash
uv run --project agent pytest -c agent/pyproject.toml tests -q
(cd agent && fly deploy --ha=false)
(cd web && fly deploy --ha=false)
```

**Go back to an earlier version.** Find its image, then deploy that:

```bash
fly releases --image -a sarvam-agent
(cd agent && fly deploy --image registry.fly.io/sarvam-agent:deployment-...)
```

## Look at real calls

```bash
python3 scripts/call_logs.py
```

This downloads the calls you don't have yet and opens them all in your browser. Run it again whenever you want newer ones.

- Files are saved in `agent/logs/prod_sessions/`. They contain **what people said**, and nothing deletes them automatically, here or on the server. Git ignores the folder.
- A call shows up once it has ended. If its debrief was still being written, the next run fetches the finished version.
- **Open in LiveKit** takes you to that call in LiveKit's dashboard. There's audio only if **Agent observability** is on in your LiveKit project's settings, and LiveKit deletes it after 30 days.
- It doesn't use any OpenAI, Sarvam or LiveKit credits.
- `scripts/` is ignored by git too, so the script is only on the computer it was written on.
- `DEV_TRACE` is off in production, so you'll see the conversation and the result, but not each step behind them.

## If something goes wrong

Start with `fly logs -a sarvam-agent` or `fly logs -a call-back`.

| What you see | Likely cause |
|---|---|
| The call rings and nobody picks up | The agent isn't running (`fly status -a sarvam-agent`), the two apps use different LiveKit projects, or your local agent took the call |
| "Voice service is not configured on this server." | The website's LiveKit keys are missing. Redo that part of step 5 |
| They pick up, then never reply | OpenAI credits have run out. The log shows error 429 |
| `Please fix …config.yaml` in the agent's log | A mistake in that file. The log says what to change |
| Calls work, but editing a character fails | The website can't reach the agent. Run check 1 in step 7, and compare `AGENT_INTERNAL_URL` with the agent's name |
| The agent restarts during calls, or the log says "Out of memory" | The machine is too small. See "When to go bigger" in step 2 |
| Voices stutter when several people call | The CPU allowance has run out. See `CPU Quota Balance` in the app's Fly metrics, and "When to go bigger" in step 2 |
| Created characters stopped working for everyone | `SHEET_SECRET` changed. Set the old value again if you still have it |
| Someone's characters are gone | They're saved in that person's browser, per web address. Another phone, browser or address starts empty |

## What it costs

Fly's prices on 29 Dec 2026, for machines that run all month:

| | Per month |
|---|---|
| Agent, `shared-cpu-1x` with 1 GB | $8.50 |
| Website, `shared-cpu-1x` with 512 MB | about $5 |
| Storage, 1 GB | $0.15 |
| **Total** | **about $13**, or roughly $3 a week |

- The website's price is an estimate: Fly lists it at $3.69 in the US, and Singapore costs about 27% more for the agent's machine. See [Fly's pricing](https://fly.io/docs/about/pricing/) for exact numbers.
- The Free plan covers $5 a month. **If you go over, Fly bills the whole month from the first cent**, not just the part above $5.
- OpenAI, Sarvam and LiveKit are billed separately.

## Turn it off

To pause, stop the machines. The storage is still billed:

```bash
fly scale count 0 -a call-back
fly scale count 0 -a sarvam-agent
```

To start again, deploy the agent and then the website.

To remove everything for good, use the commands below. **This permanently deletes all saved calls**, so download them first if you want them:

```bash
fly apps destroy call-back
fly apps destroy sarvam-agent
```
