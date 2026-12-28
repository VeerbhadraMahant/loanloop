# LoanLoop

**A secure voice service desk for bank borrowers, in 11 Indian language modes.**

[![CI](https://github.com/VeerbhadraMahant/loanloop/actions/workflows/ci.yml/badge.svg)](https://github.com/VeerbhadraMahant/loanloop/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Next.js 16](https://img.shields.io/badge/next.js-16-000000?logo=nextdotjs&logoColor=white)

A borrower calls, speaks in their own language, and gets the request finished on the same call: an EMI date changed, a payment traced, a statement sent. The agent never asks for a password or OTP, never reads out a full account number, and takes bank figures from the database instead of guessing them.

[Live site](https://loanloop.vercel.app) · [Getting started](#getting-started) · [Architecture](#architecture) · [Scale](#designed-for-100000-requests-per-second) · [Security](#security-model) · [Contributing](CONTRIBUTING.md)

> **All data is synthetic.** "Sahyadri Finance Bank" is a fictional lender. There is no real bank, customer or account behind this project, and it does not send real SMS or move money.

LoanLoop was built for the Gnani Great Indian AI Internship Challenge.

## Contents

- [Why it exists](#why-it-exists)
- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Security model](#security-model)
- [Results](#results)
- [Designed for 100,000 requests per second](#designed-for-100000-requests-per-second)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Testing](#testing)
- [Deployment](#deployment)
- [Project structure](#project-structure)
- [Limitations](#limitations)
- [Contributing](#contributing)
- [License](#license)

## Why it exists

Lenders have automated the calls they make to borrowers. The calls borrowers make back are still hard to serve well: people wait on hold, explain themselves twice, cannot recall their own account details, and are rightly told never to share secrets on the phone.

- The RBI Ombudsman received 13.34 lakh complaints in FY 2024-25, up 13.55% on the year before. Loans and advances were the largest category, at 29.25% ([RBI annual report](https://m.rbi.org.in/Scripts/PublicationsView.aspx?id=23441)).
- Speech recognition alone is not safe enough for account numbers and amounts. On VoiceCodeBench, the best system recovered every critical value in only 68.7% of recordings ([paper](https://arxiv.org/abs/2608.28916)). LoanLoop reads values back before it acts on them.
- From 1 January 2027, RBI directions require lenders to document the time and number of recovery calls and keep the record for six months ([RBI directions for small finance banks](https://www.rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx?Id=13666)). LoanLoop writes an audit row for every action.

## What it does

| Area | What a caller can do |
|---|---|
| **Account details** | Look up a branch, check an IFSC, hear masked details, and have full details sent to the registered mobile |
| **Loan servicing** | Ask for the EMI and due date, find out why it went up, report a payment already made, change the EMI date |
| **Requests** | Get a foreclosure quote, ask to close a loan, order a statement or interest certificate, update a nominee or address |
| **Savings and dues** | Hear the balance, recent transactions and overdue amount |
| **Collections** | Record a promise to pay or a reason for not paying, with an outbound call flow for overdue loans |
| **General questions** | Get answers from a bank FAQ of 80 topics |
| **Human help** | Report hardship or ask for a person, who receives a structured summary of the call |

What makes it different:

- **Several requests, one verification.** The caller verifies once and keeps going.
- **Numbers come from the database.** The gateway writes the answer to every bank lookup. If the LLM rewords one and adds a number the gateway did not give, the gateway's own sentence is spoken instead.
- **Sensitive details go out of band.** The full account number goes to the registered phone, not to the caller or the LLM.
- **Language can change mid-call.** English, Hindi, Hinglish and Marathi are the core modes. Bengali, Gujarati, Kannada, Malayalam, Punjabi, Tamil and Telugu are in beta.

The web app has four panels: **Customer** (mock bank app and voice calls), **Bank** (conversations, handovers, collections, requests, security), **Engineer** (metrics, and a voice lab that works in local dev mode only) and **Admin** (everything the staff can see).

## Architecture

```mermaid
flowchart LR
  C["Browser<br/>Next.js web app"] <-->|"audio or text"| V["Voice service<br/>FastAPI :8100"]
  V <-->|speech to text| STT["Gnani Prisma"]
  V <-->|tool calls| LLM["Sarvam LLM"]
  V <-->|text to speech| TTS["Gnani Timbre"]
  V -->|"29 actions"| G["Secure bank gateway<br/>FastAPI :8000"]
  G --> PG[("Postgres<br/>bank data, audit log")]
  G --> R[("Redis<br/>sessions, limits, events")]
  G -->|"SMS and approvals"| C
  G -->|"live events, redacted"| O["Staff panels"]
```

What happens in a turn:

1. The voice service transcribes the caller's audio and checks it for spoken secrets **before** the LLM sees it. A detected secret stops there.
2. The LLM picks an action. It has no other way to reach bank data.
3. The gateway authenticates the request, scans it for secrets again, checks the caller's tier, runs the action and writes the audit row.
4. The gateway returns a ready-made sentence with masked values for the agent to speak.
5. SMS messages go out in the background, and staff panels update live.

| Layer | Built with |
|---|---|
| Gateway | Python, FastAPI, SQLAlchemy 2 (async), Pydantic 2 |
| Voice service | FastAPI, Gnani Prisma (STT) and Timbre (streaming TTS), Sarvam `sarvam-105b-conversations` |
| Web | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Data | Postgres 16, Redis 7 |
| Tests and tools | pytest, Node test runner, Locust, GitHub Actions |

The LLM is replaceable. Set `LLM_PROVIDER` to `ollama` to use a local model (`qwen3:8b` by default) or to `gemini`.

## Security model

Access rises in tiers. The gateway enforces them in code, so a confused or manipulated LLM cannot skip one.

| Tier | The caller has | They can reach |
|---|---|---|
| **0** | Done nothing yet | Branch and IFSC lookup, FAQ, password-reset guidance |
| **1** | Signed in to the bank app, or given the registered mobile plus date of birth or the last 4 digits of the loan number | Masked details, EMI, balance, details by SMS, hardship help |
| **2** | Also approved a prompt in the bank app | Payments, foreclosure quote and every account change |
| **Never** | | Passwords, PINs, OTPs, CVVs and card numbers are not asked for or accepted |

Outbound collection calls verify by date of birth only. On those calls, hearing the dues and recording a promise or refusal to pay need tier 1; on inbound calls they need tier 2.

| Rule | How it is enforced |
|---|---|
| Secrets are never kept | [`scrub.py`](gateway/app/security/scrub.py) scans every input with keywords, patterns and a Luhn check. Only the event is logged, never the value. |
| Output is masked | One module, [`mask.py`](gateway/app/security/mask.py), formats every identifier. |
| Full details go only to the registered phone | The SMS destination comes from the database, never from the caller. |
| Account and loan numbers are encrypted at rest | Fernet encryption with a key from the environment. |
| Guessing is limited | Three failed verifications per call, and per customer per hour. |
| Changes need a read-back | For payment, account and promise-to-pay changes, the caller confirms the value first. Each confirmation works once. |
| Staff see only what their role allows | The gateway checks the role on each staff route. Pages are blocked by default. |
| Logs are redacted | The gateway filters emails, mobiles, card numbers and long numbers out of its application and access logs. |

Found a hole? Please follow [SECURITY.md](SECURITY.md). The sign-in design is in [docs/AUTH-CONTRACT.md](docs/AUTH-CONTRACT.md).

## Results

| What was measured | Result |
|---|---|
| Gateway latency under load | p50 14 ms, p95 33 ms, p99 49 ms |
| Load | 1,000 simulated concurrent calls, about 86 requests per second for 4 minutes, 0 errors in about 18,900 requests, measured after ramp-up |
| Scripted calls, core languages on local `qwen3:8b` | 93 of 100 passed, including all 20 safety cases |
| Typed turn on Sarvam, median and p95 | 0.40 s and 0.52 s |
| Best sustained rate from one 4-worker gateway | 433 requests per second at p95 35 ms, 0 errors |
| First audio from streaming TTS | 120 to 226 ms, against 1.1 to 1.4 s for the full file |

How to read these numbers:

- They were measured in November 2026 on one laptop (i7-13650HX) that also ran the load generator, Postgres and Redis. The load test covers the gateway only, not speech or the LLM.
- The scripted calls were typed, so they do not measure speech recognition.
- The scripted calls were scored on the local model. There is no saved full run on Sarvam, which is now the usual LLM.

Raw data is in [tools/out/loadtest.json](tools/out/loadtest.json) and the [worker sweep](tools/out/scale/SWEEP.md), and more measurements are in [NOTES.md](NOTES.md).

## Designed for 100,000 requests per second

The gateway keeps no call state in its own memory, so any replica can serve any request and the design adds capacity by adding replicas. This is the target architecture for 100,000 requests per second. At the pace of our simulated callers, that is about 1.16 million calls at once.

```mermaid
flowchart LR
  C["Callers"] --> V["Voice workers<br/>scale on active calls"]
  V <--> AI["AI routing layer<br/>Gnani speech, Sarvam LLM"]
  V --> LB["Load balancer"]
  LB --> G["Gateway<br/>495 replicas, 3 zones"]
  G --> R[("Redis Cluster<br/>12 primaries")]
  G --> PB["PgBouncer"] --> P[("Postgres<br/>16 shards, replicas")]
  G --> K[["Event log"]]
  K --> A["Audit writers"]
  K --> S["SMS and push"]
  K --> D["Live dashboards"]
```

| | Measured today | Design target |
|---|---|---|
| Throughput | 433 requests per second | 100,000 requests per second |
| Gateway p95 | 35 ms | Under 50 ms |
| Gateway | 1 replica, 4 workers | 495 replicas, 1,980 workers |
| Load per replica | 433 requests per second | 202, or 303 with a zone lost |
| Redis | 1 node | 12 primaries, 12 replicas |
| Postgres | 1 node | 16 shards, each with a standby |
| Audit, SMS and live events | Handled by the gateway | Moved to an event log |

- **Sized from measurement.** The replica count comes from the measured rate of one gateway, with enough spare to lose a whole zone.
- **Slow work leaves the request.** The caller waits for the session, the bank data and one durable audit write. SMS and live updates happen afterwards.
- **Security does not bend.** Tiers, masking and guess limits apply on every replica. Under overload, new calls queue and no check is skipped.

The right-hand column is a design and has not been load-tested. [docs/SCALING.md](docs/SCALING.md) has the full sizing, request path, failover plan, what is already in the code and the test stages to get there.

## Getting started

### You need

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), or Docker with Compose
- [uv](https://docs.astral.sh/uv/), which also manages Python
- [Node.js](https://nodejs.org/) 22
- A [Sarvam](https://www.sarvam.ai/) API key for the LLM
- A [Gnani](https://docs.gnani.ai/) speech API key for voice. Without one, you can still type to the agent.

### 1. Get the code and create the settings files

```bash
git clone https://github.com/VeerbhadraMahant/loanloop.git
cd loanloop
cp .env.example gateway/.env
cp web/.env.example web/.env.local
```

### 2. Fill in `gateway/.env`

Generate an encryption key:

```bash
cd gateway
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
cd ..
```

Then set these four values:

```ini
ENCRYPTION_KEY=<the key you just generated>
LLM_PROVIDER=sarvam
SARVAM_API_KEY=<your Sarvam key>
GNANI_SPEECH_API_KEY=<your Gnani key, or leave empty to type only>
```

### 3. Install the web packages

```bash
cd web
npm ci
cd ..
```

### 4. Start everything

**Windows (PowerShell)**

```powershell
.\start.ps1 -Seed
```

This starts Postgres, Redis, the gateway, the voice service and the web app, and loads the demo data. Use `-Seed` the first time, or to reset the data. Stop with `.\stop.ps1`.

**macOS and Linux**

```bash
docker compose up -d
cd gateway
uv run python ../tools/seed_data.py   # if Postgres is still starting, wait a few seconds and retry
```

Then run each service in its own terminal:

```bash
# Terminal 1, from gateway/
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2, from gateway/
VOICE_DEV=1 uv run uvicorn voice.app:app --host 127.0.0.1 --port 8100 --app-dir ..

# Terminal 3, from web/
NEXT_PUBLIC_DEV=1 npm run dev
```

`VOICE_DEV` and `NEXT_PUBLIC_DEV` turn on the voice lab. Never set them on a public server.

> Seeding drops and recreates every table in the configured database.

### 5. Try it

Open <http://localhost:3000> and choose a panel. No sign-in is needed. The Customer panel opens as Priya, a synthetic borrower.

Start a call from the Customer panel, then speak or type:

| Say | What you should see |
|---|---|
| "What is the IFSC of the Kothrud branch?" | An answer with no verification |
| "What is my EMI?" | The amount and due date. Priya is signed in to the bank app, so the call starts at tier 1. |
| "Why did my EMI go up?" | An approval prompt in the bank app. Approve it, then say "done" to hear the reason. |
| "My password is sunshine42" | A warning, and nothing stored |

The Customer panel always opens as Priya. She and the other seeded customers are described in [docs/personas.md](docs/personas.md).

## Configuration

The full list, with comments, is in [.env.example](.env.example) and [web/.env.example](web/.env.example). These matter most:

| Variable | Used by | Purpose |
|---|---|---|
| `ENCRYPTION_KEY` | Gateway | Encrypts account and loan numbers. The gateway will not start without it, and losing it makes stored numbers unreadable. |
| `GATEWAY_SHARED_SECRET` | Gateway, voice | Lets the voice service call the gateway |
| `DASHBOARD_TOKEN` | Gateway, voice | Read-only dashboard access for scripts, and starting outbound calls. Both services need the same value. |
| `PHONE_TOKEN` | Gateway | Lets scripts use the mock phone API |
| `GNANI_SPEECH_API_KEY` | Voice | Speech to text and text to speech |
| `LLM_PROVIDER` | Voice | `sarvam`, `ollama` or `gemini`. The code default is `ollama`; `start.ps1` and `render.yaml` set `sarvam`. |
| `SARVAM_API_KEY` | Voice | Needed when the provider is `sarvam` |
| `DEMO_OPEN_PANELS` | Gateway | `true` by default: anyone can open the demo panels. With `false` the panels cannot be opened, because the web app has no sign-in page. |

The defaults in `.env.example` are for local use. The gateway refuses to start with them once `PUBLIC_GATEWAY_URL` is a public address.

## Testing

The tests fake Gnani and the LLM, so they need no API keys and cost nothing. The gateway suite needs Postgres and Redis running (`docker compose up -d`).

```bash
cd gateway
uv run pytest -q                    # gateway
uv run pytest ../voice/tests -q     # voice service
uv run pytest ../tools -q           # tools

cd ../web
npm run lint
npx tsc --noEmit
node --test tests/unit/*.test.mjs
```

Against a running copy, you can also simulate whole calls, attack the sign-in and load-test the gateway:

| Tool | What it does |
|---|---|
| [tools/simulate_call.py](tools/simulate_call.py) | Plays a full customer call and an attacker call against the gateway |
| [tools/auth_attack_test.py](tools/auth_attack_test.py) | Tries wrong roles, tampered cookies and call hijacking |
| [tools/eval_agent.py](tools/eval_agent.py) | Scores the agent on scripted calls (uses the LLM) |
| [tools/loadtest/](tools/loadtest/README.md) | Runs 1,000 simulated concurrent calls with Locust |

## Deployment

The web app deploys to Vercel. The gateway, voice service, Postgres and Redis deploy to Render from [render.yaml](render.yaml). Follow [docs/DEPLOY.md](docs/DEPLOY.md) for the steps.

The hosted demo runs on free plans. It can take about a minute to wake up, and it may be offline at times. Running it locally is the reliable way to try it.

## Project structure

```text
loanloop/
├── gateway/     Secure bank gateway: actions, tiers, masking, audit, database, tests
├── voice/       Voice agent: speech, LLM tool loop, language handling, tests
├── web/         Next.js app: landing page, customer app, bank and engineer panels
├── agent/       System prompt, action definitions and speech key terms
├── i18n/        Language registry and translations
├── tools/       Seeding, call simulator, evaluations, load test
├── deploy/      Dockerfiles and start script
├── docs/        Deployment, sign-in design, personas, QA checklist
├── start.ps1    Starts everything on Windows
└── stop.ps1     Stops it
```

| Document | Read it for |
|---|---|
| [docs/DEPLOY.md](docs/DEPLOY.md) | Deploying to Vercel and Render |
| [docs/SCALING.md](docs/SCALING.md) | The design for 100,000 requests per second |
| [docs/AUTH-CONTRACT.md](docs/AUTH-CONTRACT.md) | Sessions, roles and sign-in routes |
| [docs/api-dashboard.md](docs/api-dashboard.md) | The dashboard and phone APIs |
| [docs/personas.md](docs/personas.md) | The seeded demo customers |
| [docs/qa-checklist.md](docs/qa-checklist.md) | A manual test of every feature |
| [i18n/README.md](i18n/README.md) | How translations work |
| [NOTES.md](NOTES.md) | Decisions and measurements, in date order |

## Limitations

- **It is a demo bank.** There is no real SMS, core banking connection or credit decision.
- **It runs in a browser.** There is no phone line.
- **Speech reaches a provider first.** Gnani transcribes the audio before LoanLoop can scan it. After that, a detected secret goes no further.
- **Secret detection uses keywords and patterns.** Unusual phrasing can get past it. A secret word said inside a question, with no number, is treated as a question and reaches the LLM.
- **The LLM can choose the wrong action.** The tiers and gateway-written figures limit the harm, but not every wrong turn.
- **Seven languages are in beta.** No native speaker has reviewed their wording yet.
- **Speech accuracy is not measured.** The benchmark tools exist, but the full run has not been done.
- **The voice service is not built for scale yet.** Calls live in memory, with a limit of 50 per process. [docs/SCALING.md](docs/SCALING.md) covers what changes.

## Contributing

Contributions are welcome, especially from native speakers of the beta languages. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

Built by [Veerbhadra Mahant](https://github.com/VeerbhadraMahant) and [Ved Dhapodkar](https://github.com/Ved-221).

## License

LoanLoop is released under the [MIT License](LICENSE).

The visual effects in `web/components/reactbits/` come from [React Bits](https://reactbits.dev) and keep their own license, [MIT with the Commons Clause](web/components/reactbits/LICENSE.md). You may use them as part of an application, but not sell or redistribute them on their own.
