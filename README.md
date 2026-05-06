# Real-Time Multilingual Voice AI Agent — Clinical Booking

Engineering assignment implementation: **English / Hindi / Tamil** voice agent for booking, rescheduling, and cancelling clinical appointments, with **Twilio** telephony, **Redis** session cache, **Postgres** persistence, optional **Upstash Vector** semantic memory, **Groq** Whisper + Llama 3.3, **Edge-TTS**, and a **Next.js** operator dashboard.

**Latency target (PRD):** end-of-speech → first audio **P95 ≤ 450 ms** — measure via Pipecat metrics / per-turn logs (see below).

## Architecture

- **Inbound / outbound:** Twilio Programmable Voice + `<Connect><Stream>` → WebSocket → Pipecat pipeline.
- **Pipeline:** `Silero VAD` + **Smart Turn** (`LocalSmartTurnAnalyzerV3` via `UserTurnStrategies`) → **Groq Whisper** (`whisper-large-v3-turbo`) → **Groq Llama 3.3 70B** (tools) → **Edge-TTS** (Neural `en-IN` / `hi-IN` / `ta-IN`).
- **Memory:** Redis session (`sess:*`, **30 min TTL**), Postgres patients / appointments / call logs / reasoning traces, optional vector recall (`recall_context` tool) when `GEMINI_API_KEY` + Upstash Vector are set.
- **Campaigns:** APScheduler **1-minute** tick → Twilio `calls.create` → same Media Stream URL with `campaign_id` + Twilio `<Parameter>` payload.

High-level diagram source: [`docs/architecture.mmd`](docs/architecture.mmd). Export to PNG for submissions:

```bash
# Optional: npx @mermaid-js/mermaid-cli -i docs/architecture.mmd -o docs/architecture.png
```

## Quickstart

### 1. Dependencies

- **Python 3.11+**
- **Node 20+** (for dashboard)
- **Docker** (Postgres + Redis locally)
- **`ffmpeg`** on PATH (required by **pydub** decoding Edge-TTS mp3 → PCM)
- API keys in `.env` (copy from [`.env.example`](.env.example)): **GROQ_API_KEY** (required), Twilio, Gemini + Upstash optional.

### 2. Bootstrap

```bash
cp .env.example .env
# Fill GROQ_API_KEY, TWILIO_*, DATABASE_URL, REDIS_URL, PUBLIC_URL (https ngrok host when testing phones)

make bootstrap
docker compose up -d

cd backend && ../.venv/bin/python ../scripts/seed_doctors.py
```

### 3. Run API

```bash
make run
# or: cd backend && ../.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Expose HTTPS for Twilio webhooks:

```bash
ngrok http 8000
# Set PUBLIC_URL=https://xxxx.ngrok-free.app in .env and restart uvicorn
```

Configure Twilio phone **Voice webhook** → `POST {PUBLIC_URL}/twilio/inbound-voice`.

### 4. Dashboard (local)

```bash
cd frontend && npm install && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Deploy frontend to **Vercel Hobby**: set `NEXT_PUBLIC_API_URL` to your public API URL.

## Memory design

| Layer | Technology | Contents |
| --- | --- | --- |
| Session | Redis (`REDIS_URL`) | Key `sess:{call_sid}`, TTL 30 min — rolling updates from `SessionStore.merge` |
| Structured | Postgres | `patients`, `appointments`, `doctor_slots`, `campaigns`, `call_logs`, `turns` |
| Semantic | Upstash Vector + Gemini `text-embedding-004` | Post-call summaries as vectors; `recall_context` tool |

## Latency breakdown (budget)

| Stage | Budget |
| --- | ---: |
| Smart turn / VAD | ~80 ms |
| Groq Whisper turbo | ~120 ms |
| Groq LLM TTFT | ~100 ms |
| Edge-TTS first chunks | ~90 ms |
| Network / framing | ~40 ms |
| **Total** | **~430 ms** |

Enable Pipecat **metrics** (`PipelineParams(enable_metrics=True)`) and inspect logs / future `Turn` rows for empirical P50/P95.

## Tradeoffs & limitations

- **Twilio trial:** verified callee numbers only, **10-minute** cap, trial announcement — fine for demos ([PRD §18](PRD.md)).
- **Edge-TTS:** unofficial Microsoft Edge endpoint; **ffmpeg** required locally.
- **Supabase / managed DB free tier:** projects may **pause** after inactivity — ping `/api/health` on a cron if needed.
- **Horizontal scale:** stateless workers + Redis + Postgres; Twilio Media Streams are **per-call** WebSockets — load-balance by connections (document in diagram).

## Testing

```bash
make test
scripts/benchmark_latency.py --ci-gate-ms 450 120 130 ... 440
```

## Project layout

- [`backend/app`](backend/app) — FastAPI, Pipecat pipeline, booking, tools, campaigns
- [`frontend`](frontend) — Next.js App Router dashboard
- [`scripts`](scripts) — seed + latency helper
- [`PRD.md`](PRD.md) — full product requirements

## Bonus features (assignment)

- **Barge-in:** Pipecat `InterruptionFrame` path + Smart Turn stop strategies.
- **Redis + TTL:** session store (`SessionStore`, 30 min).
- **Horizontal scalability:** described above + stateless pipeline workers.
- **Background jobs:** APScheduler campaign dispatcher (`campaigns/scheduler.py`).

## Loom (submission)

Record ≤3 minutes: live call (or ngrok + browser test), architecture slide from `docs/architecture.mmd`, and README latency section.

---

**Security:** dashboard is **open by design** for the demo — do not expose publicly without auth.
