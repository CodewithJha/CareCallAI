# PRD — Real-Time Multilingual Voice AI Agent for Clinical Appointment Booking

**Document owner:** Engineering
**Status:** Draft v1
**Last updated:** 2026-05-07
**Source brief:** [VoiceAgent_Assignment.pdf](VoiceAgent_Assignment.pdf)
**Budget constraint:** Strictly **$0** — only free tiers and OSS

---

## 1. Executive Summary

Build a production-grade real-time voice AI agent that books and manages clinical appointments end-to-end across **English, Hindi, and Tamil**, with no human in the loop. The agent must handle inbound calls, run outbound reminder/follow-up campaigns, remember patients across sessions, and respond with a measured **end-of-speech → first audio < 450 ms**.

This is judged as a *systems* problem: pipeline architecture, latency engineering, memory design, and clean separation of concerns matter as much as the demo working.

---

## 2. Goals & Non-Goals

### 2.1 Goals (in scope)
- Real-time bidirectional voice (telephony + browser fallback) with sub-450 ms first-audio latency.
- Genuine LLM **tool-calling agent** (no hardcoded scripted flows) for booking, rescheduling, cancelling, conflict resolution.
- **Trilingual** detection + sustained conversation: `en-IN`, `hi-IN`, `ta-IN`. Language preference persisted per patient.
- **Two-tier memory**: in-session state + cross-session patient history (semantic + structured).
- **Outbound campaign mode**: scheduled jobs initiate calls for reminders / follow-ups, agent adapts dynamically to patient response.
- Visible, demonstrable **reasoning traces** (per-turn LLM thoughts + tool calls + I/O).
- Per-stage **latency telemetry** (VAD, STT, LLM TTFT, TTS first-byte, network).
- Clean repo, README, architecture diagram, ≤3 min Loom walkthrough.

### 2.2 Non-Goals (explicitly out of scope)
- HIPAA / DPDP compliance hardening (mentioned as future work).
- Native mobile app (web + phone is sufficient).
- Real EHR integration (we ship a stub `appointments` schema).
- Voice cloning / custom-trained voices (free generic voices are fine).
- Production-grade authentication beyond a basic phone-number lookup.

### 2.3 Bonus targets (the brief explicitly rewards these)
- Mid-response **barge-in / interrupt handling**.
- **Redis-backed memory with TTL**.
- **Horizontal scalability** design + cloud deployment notes.
- **Background job queues** for campaigns.

---

## 3. Success Metrics

| Metric | Target | How measured |
| --- | --- | --- |
| End-of-speech → first audio out (P50) | **≤ 350 ms** | Per-turn timestamps logged into Postgres |
| End-of-speech → first audio out (P95) | **≤ 450 ms** | Same |
| Booking task success rate (happy path) | ≥ 95% across 50 scripted dialogues | Test harness |
| Language-switch handling | 100% on the 9 mid-call switch tests | Test harness |
| Conflict-resolution correctness | 100% on the 12 conflict scenarios | Test harness |
| Barge-in cut-off latency | ≤ 200 ms from user speech start to TTS halt | Logs |
| Tool-call success rate (no malformed args) | ≥ 98% | Validation layer counts |

---

## 4. Personas & Top User Stories

**Persona A — Returning patient (Hindi-preferring):** Calls to reschedule a cardiology appt. Expects the agent to greet in Hindi without being asked.

**Persona B — New patient (English):** Books a first dermatology appointment, mid-call changes mind on the date.

**Persona C — Tamil-speaking elder:** Receives an outbound reminder call, asks to cancel and rebook for next week.

**Top user stories:**
1. *As a patient*, I can call a number, speak naturally in my language, and walk away with a confirmed appointment without typing anything.
2. *As a patient*, I can interrupt the agent mid-sentence and it will stop and listen.
3. *As a patient*, I receive a reminder call the day before my appointment and can confirm/reschedule on that same call.
4. *As an admin*, I can open a dashboard, see live calls, and inspect the agent's reasoning trace per turn.
5. *As a patient*, when I call back days later, the agent already knows my name, language, and history.

---

## 5. Functional Requirements

### 5.1 Inbound voice agent
- F1.1 Accept inbound PSTN calls via Twilio; bridge to Pipecat over Twilio Media Streams (μ-law 8 kHz WS).
- F1.2 Detect language from the patient's first utterance; prefer stored preference if patient is recognised by phone number.
- F1.3 Engage in multi-turn conversation: greeting → intent classification → slot filling → confirmation → action → close.
- F1.4 Handle four core intents: **book**, **reschedule**, **cancel**, **inquire** (asking what's on their schedule).
- F1.5 Switch language mid-conversation if the patient does, without restarting state.
- F1.6 Gracefully recover from ASR errors, "huh?" moments, or LLM hallucinations (validation layer rejects malformed tool calls).

### 5.2 Outbound campaign mode
- F2.1 A scheduler reads a `campaigns` table; every minute it dispatches due jobs.
- F2.2 Each job triggers a Twilio outbound call; on answer Twilio hits our webhook, which streams to the agent with a campaign-specific system prompt and patient context preloaded.
- F2.3 Two campaign types ship: **24h reminder**, **post-visit follow-up**. Both are template-driven, language adapts to patient preference.
- F2.4 Outcome of each call (confirmed / rescheduled / cancelled / no-answer / declined) is written back to the campaign row.

### 5.3 Scheduling & conflict logic
- F3.1 `create_appointment` rejects: past slots, doctor-already-booked slots, patient's overlapping slots.
- F3.2 On rejection, the tool returns the **3 nearest alternative slots** so the agent can offer them.
- F3.3 `reschedule_appointment` is atomic (both writes succeed or neither).
- F3.4 Doctor availability is read from a `doctor_slots` table (pre-seeded with a 2-week schedule for 5 doctors / 4 specialties).

### 5.4 Memory
- F4.1 **Session memory** in Redis: keyed by `call_sid`, TTL 30 min, holds last N turns + slot-fill state + language.
- F4.2 **Patient memory** in Postgres: profile, preferred language, all past appointments.
- F4.3 **Semantic memory** in a vector store: post-call LLM summaries embedded; retrieved via top-k on every new call to inject context into the system prompt.

### 5.5 Admin dashboard (Next.js)
- F5.1 Live call list with status (active / ended), language, duration.
- F5.2 Per-call drill-down: transcript, reasoning trace, latency breakdown, tool calls.
- F5.3 Campaign UI: list, create, schedule.
- F5.4 Patient list / search.

---

## 6. Non-Functional Requirements

| # | NFR | Target |
| --- | --- | --- |
| N1 | First-audio latency (P95) | ≤ 450 ms |
| N2 | Concurrent calls supported in demo | ≥ 5 |
| N3 | Cold start | n/a (worker stays warm) |
| N4 | Reasoning traces persisted | 100% of turns |
| N5 | Reproducible setup | `make bootstrap && make run` works on a fresh machine with only env vars set |
| N6 | All credentials via env vars; nothing hardcoded | yes |
| N7 | Code passes `ruff` (Python) + `eslint` (TS) + `mypy --strict` on agent core |

---

## 7. Tech Stack — Strictly Free

> Validated against May 2026 free-tier docs. Items with caveats are flagged.

### 7.1 Voice pipeline & telephony
| Layer | Choice | Free terms / caveat |
| --- | --- | --- |
| Telephony | **Twilio Programmable Voice + Media Streams** | $15 trial credit, **only verified numbers**, **10-min max call**, 5 concurrent. Sufficient for demo. |
| Pipeline framework | **Pipecat** (OSS, Daily.co) | MIT-licensed; built-in Twilio `<Stream>` integration; built-in `LocalSmartTurnAnalyzerV3` for sub-200 ms turn detection. |
| VAD | **Silero VAD** (bundled with Pipecat) | OSS. |
| Browser fallback (dev demo) | **WebRTC** via Pipecat's small client | Free. |

### 7.2 STT (Speech-to-Text)
| Choice | Why | Free terms |
| --- | --- | --- |
| **Groq Whisper `whisper-large-v3-turbo`** (primary) | Fastest free Whisper anywhere (~100 ms for 5 s audio); native multilingual incl. Hindi & Tamil | 20 RPM / 2K RPD / 7.2K audio-sec/hr — fits a demo + recordings |
| **`faster-whisper` self-hosted** (fallback) | If we hit Groq limits | Free, runs CPU (slower) or GPU |

> ❌ **Sarvam Saarika** considered — *no longer truly free* in 2026 (₹100 signup credits only). Excluded.

### 7.3 LLM (Reasoning & Tool Calling)
| Choice | Why | Free terms |
| --- | --- | --- |
| **Groq `llama-3.3-70b-versatile`** (primary) | Strong tool calling, ~80 ms TTFT, multilingual | 30 RPM / 1K RPD / 12K TPM |
| **Cerebras `gpt-oss-120b`** (failover) | ~3000 tok/s, free tier, tool calling | ~30 RPM / 14.4K RPD |
| **Google Gemini 2.0 Flash** (failover #2) | Generous free tier, tool calling | 1.5K RPD |

We'll wrap these behind a small `LLMRouter` so primary / failover swap is one line.

### 7.4 TTS (Text-to-Speech)
| Choice | Why | Free terms |
| --- | --- | --- |
| **Edge-TTS** (`edge-tts` PyPI) | Truly free, no key, **streams chunks**, native voices for `en-IN-NeerjaNeural`, `hi-IN-SwaraNeural`, `ta-IN-PallaviNeural` | Unofficial wrapper to Microsoft Edge — risk-flagged but de-facto stable for years |
| **Piper TTS** (offline backup) | OSS, runs locally | Free; English coverage strongest |

### 7.5 State & data
| Layer | Choice | Free terms |
| --- | --- | --- |
| Session cache (TTL) | **Upstash Redis** | 256 MB, 500K commands/month, TTL native |
| Structured DB | **Supabase Postgres** | 500 MB DB, 500K Edge Function calls/month. ⚠️ **Free projects pause after 1 week inactivity** — we'll add a tiny cron ping to keep it warm during the eval window. |
| Vector store | **Upstash Vector** | 1 free DB, 10K daily ops — plenty for ~10K embeddings |
| Embeddings | **Google `text-embedding-004`** via Gemini free tier | Free tier covers our volume |

### 7.6 Background jobs
| Choice | Why |
| --- | --- |
| **APScheduler** (in-process) for the demo + **RQ** (Redis Queue) when we want a real worker | Both free, simple, both speak Redis |

### 7.7 Hosting (the trickiest free constraint)
| Component | Choice | Why |
| --- | --- | --- |
| Pipecat agent + FastAPI (needs **persistent WebSockets**) | **Local dev box exposed via `ngrok` (or `cloudflared`) for the demo recording**, plus a **Modal.com Starter** ($30/mo free credits, *true* WebSockets) deployment for the live URL we hand the evaluator | Render free *spins down* after 15 min idle; Railway free *kills* WS at 15 min; Fly.io is no longer reliably $0 in 2026. Modal Starter is the only $0-actually option for telephony WS. |
| Worker / scheduler | Same Modal app or a small Oracle Cloud Always-Free ARM VM | Oracle Always Free is genuinely free forever. |
| Next.js dashboard | **Vercel Hobby** | Free, perfect fit |
| Monitoring | Self-hosted in Postgres + log files (no Datadog etc.) | Free |

---

## 8. High-Level Architecture

```mermaid
flowchart LR
  patient[Patient phone] -->|PSTN| twilio[Twilio Voice]
  twilio -->|Media Streams WSS| pipecat
  subgraph pipecat[Pipecat pipeline - FastAPI]
    vad[Silero VAD + Smart Turn] --> stt[STT - Groq Whisper]
    stt --> agent[LLM Agent - Groq Llama 3.3 70B]
    agent --> tts[TTS - Edge-TTS streaming]
    tts -->|μ-law 8kHz frames| twilio
  end
  agent -->|tool calls| tools
  subgraph tools[Tool layer]
    book[BookingService]
    mem[MemoryService]
    lang[LanguageService]
  end
  book --> pg[(Supabase Postgres)]
  mem --> redis[(Upstash Redis - session)]
  mem --> pg
  mem --> vec[(Upstash Vector)]
  lang --> pg

  scheduler[APScheduler / RQ worker] -->|reads due jobs| pg
  scheduler -->|REST: outbound call| twilio

  dashboard[Next.js dashboard - Vercel] -->|REST + SSE| api[FastAPI admin API]
  api --> pg
  api --> redis
```

### Request flow on a single turn

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant T as Twilio
  participant P as Pipecat
  participant S as STT (Groq)
  participant L as LLM (Groq)
  participant Tx as Tool exec
  participant TTS as Edge-TTS

  U->>T: speech
  T->>P: μ-law frames (WSS)
  P->>P: VAD + Smart Turn detects end-of-speech
  Note over P: t0 = end-of-speech
  P->>S: audio buffer
  S-->>P: transcript (~100 ms)
  P->>L: prompt + tools + memory ctx
  L-->>P: tool_call OR text (TTFT ~80 ms)
  alt tool call
    P->>Tx: execute tool
    Tx-->>P: result
    P->>L: tool result, continue
    L-->>P: text
  end
  P->>TTS: text stream
  TTS-->>P: audio chunks (first ~80 ms)
  P-->>T: audio frames
  T-->>U: speech
  Note over P: t1 = first audio out. Goal: t1 - t0 ≤ 450 ms
```

---

## 9. Detailed Component Design

### 9.1 Voice pipeline (`agent/pipeline.py`)
- Use Pipecat's `PipelineRunner` with frames flowing: `TwilioFrameSerializer` → `SileroVADAnalyzer` → `LocalSmartTurnAnalyzerV3` → `STTService` → `LLMService` → `TTSService` → back to Twilio.
- Tools registered via Pipecat's function-calling adapter so Llama 3.3 can invoke them natively.
- Barge-in: enable `interruption_strategies=["min_words=2"]` so a single noise doesn't kill the bot, but real speech does.

### 9.2 Agent core (`agent/llm.py`)
- One system prompt per language (loaded from `prompts/{lang}.md`).
- Tool catalogue advertised to the LLM:
  - `detect_language(text) -> "en"|"hi"|"ta"`
  - `lookup_patient(phone) -> Patient | null`
  - `update_patient_language(patient_id, lang)`
  - `list_specialties() -> [...]`
  - `find_doctors(specialty, lang_pref?) -> [Doctor]`
  - `find_available_slots(doctor_id, from_dt, to_dt) -> [Slot]`
  - `create_appointment(patient_id, slot_id, reason) -> Appt | ConflictError`
  - `reschedule_appointment(appt_id, new_slot_id) -> Appt | ConflictError`
  - `cancel_appointment(appt_id, reason)`
  - `get_patient_appointments(patient_id, status?)`
  - `recall_context(patient_id, query) -> [memory_snippet]` *(semantic memory)*
- All tool I/O is Pydantic-validated; malformed args → controlled error returned to the LLM, never crashes.

### 9.3 Memory layer (`memory/`)
**Three planes:**

| Plane | Store | Key | Contents | Lifetime |
| --- | --- | --- | --- | --- |
| Session | Upstash Redis | `sess:{call_sid}` | last 10 turns, slot-fill JSON, language, patient_id | 30 min TTL |
| Structured | Supabase Postgres | `patients`, `appointments`, `doctors`, `doctor_slots`, `campaigns`, `call_logs`, `turns` | Full history | Permanent |
| Semantic | Upstash Vector | `pat:{patient_id}` namespace | Embedded chunks of post-call summaries | Permanent |

**On call start:**
1. Twilio webhook gives us the caller's `From` number.
2. `lookup_patient(phone)` → if found, hydrate session with `preferred_language`, last 3 appointments, top-3 vector recalls.
3. System prompt is composed: base persona + language + injected context.

**On call end:**
1. LLM is asked to summarise the call in 3 sentences.
2. Summary embedded → upserted into vector store under that patient's namespace.
3. `call_logs` row finalised with full transcript + reasoning trace.

### 9.4 Booking engine (`booking/service.py`)
- `create_appointment` runs inside a Postgres transaction:
  ```sql
  BEGIN;
  SELECT 1 FROM doctor_slots WHERE id = $1 AND status = 'open' FOR UPDATE;
  INSERT INTO appointments (...) RETURNING id;
  UPDATE doctor_slots SET status = 'booked' WHERE id = $1;
  COMMIT;
  ```
- Conflict types returned (LLM uses these to phrase a natural alternative):
  - `PAST_SLOT`
  - `SLOT_TAKEN`
  - `PATIENT_HAS_OVERLAP`
  - `DOCTOR_OFF_DUTY`
- `find_alternative_slots(slot_id, n=3)` returns the 3 nearest open slots for the same doctor.

### 9.5 Outbound campaign (`campaigns/`)
- `campaigns` table: `id`, `patient_id`, `kind` (`reminder_24h` | `followup`), `scheduled_for`, `status`, `payload_json`, `attempts`, `last_outcome`.
- APScheduler tick every 60 s: `SELECT ... WHERE status='pending' AND scheduled_for <= now() LIMIT 10`.
- For each: Twilio REST `calls.create(to=patient.phone, url=https://.../outbound-twiml?campaign_id=...)`.
- The `/outbound-twiml` endpoint renders TwiML that opens a Media Stream into Pipecat with `?campaign_id=…` so the agent loads the right system prompt.

### 9.6 Multilingual handling
- **Detection:** First user turn → cheap Groq call: "Return one of `en|hi|ta` only." (<50 ms). For returning patients we skip detection and use the stored preference.
- **Sustaining:** Language is part of session state. Every turn's STT is configured with `language=<lang>`; every TTS pick is `{en-IN-Neerja, hi-IN-Swara, ta-IN-Pallavi}`.
- **Mid-call switch:** A lightweight detector runs on every transcript; if the new language differs for 2 consecutive turns we switch and inform the LLM via a system message.
- **Cross-session persistence:** First confirmed language is `UPDATE`d on `patients.preferred_language`.

---

## 10. Data Model (Postgres / Supabase)

```sql
-- patients
id uuid pk, phone text unique, name text, preferred_language text check (in 'en','hi','ta'),
created_at, last_seen_at

-- doctors
id uuid pk, name text, specialty text, languages text[] -- e.g. {en,hi}

-- doctor_slots
id uuid pk, doctor_id fk, start_ts timestamptz, end_ts timestamptz,
status text check (in 'open','booked','blocked')

-- appointments
id uuid pk, patient_id fk, doctor_id fk, slot_id fk, reason text,
status text check (in 'confirmed','rescheduled','cancelled'),
created_at, source text -- 'inbound'|'outbound'|'manual'

-- campaigns
id uuid pk, patient_id fk, kind text, scheduled_for timestamptz,
status text, attempts int default 0, last_outcome text, payload jsonb

-- call_logs
id uuid pk, call_sid text unique, patient_id fk null, direction text,
language text, started_at, ended_at, transcript jsonb, summary text,
latency_p50_ms int, latency_p95_ms int

-- turns
id bigserial pk, call_log_id fk, idx int, role text, text text,
tool_calls jsonb, t_speech_end_ms bigint, t_first_audio_ms bigint,
stt_ms int, llm_ttft_ms int, tts_first_ms int
```

---

## 11. API Design (FastAPI)

### Telephony webhooks
- `POST /twilio/inbound-voice` → returns TwiML opening Media Stream
- `POST /twilio/outbound-voice` → same, with `?campaign_id=`
- `WS /twilio/stream` → the Media Stream socket Pipecat attaches to

### Admin / dashboard
- `GET /api/calls?active=true` — live calls
- `GET /api/calls/{id}` — transcript + traces + latency
- `GET /api/patients?q=` — search
- `POST /api/campaigns` — create
- `GET /api/campaigns?status=pending`
- `GET /api/health` — pings every dependency

### Internal
- `POST /api/internal/summarise` (called at call-end)

---

## 12. Latency Budget (target: ≤ 450 ms P95)

| Stage | Budget | Achieved with |
| --- | --- | --- |
| End-of-speech detection (Smart Turn) | 80 ms | Pipecat's `LocalSmartTurnAnalyzerV3` running locally |
| Audio frame send to STT | 10 ms | μ-law 20 ms frames, no buffering beyond turn |
| STT (Groq Whisper turbo, ~5 s of audio) | 120 ms | Single round-trip, parallel-decode |
| LLM TTFT (Groq Llama 3.3 70B) | 100 ms | Streaming, short prompt (≤2 KB), failover to Cerebras gpt-oss-120b if Groq is rate-limited |
| First TTS chunk (Edge-TTS streaming) | 90 ms | Streaming WebSocket to Edge endpoint |
| Network egress to Twilio | 30 ms | Same-region hosting (Modal `ap-south-1` if available, else `us-east`) |
| **Total** | **430 ms** | |

**Optimisations baked in:**
- Speculative TTS pre-warm: send a "filler" ("Sure, one moment…") immediately on tool-call detection so audio is flowing while the tool runs.
- Pre-connected long-lived HTTPS keep-alives to Groq / Edge-TTS.
- Cache the system prompt + tool schema as a Groq prompt prefix (the SDK supports this; saves ~30 ms TTFT).
- Aggressive interruption: if user starts speaking, abort current TTS, abort current LLM stream, abort current tool call.

---

## 13. Reasoning Trace & Observability

Every turn writes to `turns`:
- `text` (final transcript)
- `tool_calls` (LLM-emitted JSON, before validation)
- `tool_results`
- `latencies` (5 numbers above)
- The dashboard renders this as a step list — visible per the brief's mandate that "reasoning traces must be visible and demonstrable".

A simple Server-Sent Events stream (`GET /api/calls/{id}/stream`) pushes turns live to the dashboard during a call.

---

## 14. Project Structure

```
voiceagent/
├── README.md
├── PRD.md                          (this file)
├── docs/
│   └── architecture.png            (rendered from mermaid)
├── Makefile                         (bootstrap, dev, test, deploy)
├── docker-compose.yml               (postgres + redis for local)
├── .env.example
│
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py                 (FastAPI entry)
│   │   ├── config.py
│   │   ├── deps.py
│   │   ├── telephony/              (twilio webhooks, twiml)
│   │   ├── pipeline/               (Pipecat pipeline definition)
│   │   │   ├── pipeline.py
│   │   │   ├── stt_groq.py
│   │   │   ├── llm_router.py       (Groq → Cerebras → Gemini failover)
│   │   │   ├── tts_edge.py
│   │   │   └── turn.py
│   │   ├── agent/
│   │   │   ├── prompts/{en,hi,ta}.md
│   │   │   ├── tools.py            (registered LLM tools)
│   │   │   └── language.py
│   │   ├── memory/
│   │   │   ├── session.py          (Redis)
│   │   │   ├── patient.py          (Postgres)
│   │   │   └── semantic.py         (Upstash Vector)
│   │   ├── booking/
│   │   │   ├── service.py
│   │   │   └── conflicts.py
│   │   ├── campaigns/
│   │   │   ├── scheduler.py
│   │   │   └── runner.py
│   │   ├── observability/
│   │   │   ├── logger.py
│   │   │   └── traces.py
│   │   └── admin_api/
│   ├── migrations/
│   └── tests/
│
├── frontend/                        (Next.js 16 app router)
│   ├── package.json
│   ├── app/
│   │   ├── page.tsx                (live calls list)
│   │   ├── calls/[id]/page.tsx     (drill-down)
│   │   ├── patients/
│   │   └── campaigns/
│   └── lib/api.ts
│
└── scripts/
    ├── seed_doctors.py
    ├── seed_demo_patients.py
    └── benchmark_latency.py
```

---

## 15. Implementation Plan (12 working days)

| Day | Milestone | Definition of done |
| --- | --- | --- |
| **0** | Account + repo setup | Twilio trial, Groq, Cerebras, Gemini, Supabase, Upstash Redis + Vector, Vercel, Modal — all keys in `.env.example`. Repo initialised with the layout above. |
| **1** | Local skeleton | FastAPI + Pipecat boilerplate. WebRTC echo bot works on `localhost`. |
| **2** | Twilio bridge | Inbound number → Media Stream → echo bot answers. ngrok wired up. |
| **3** | STT + LLM + TTS happy path | English-only conversation works end-to-end. First latency log emitted. |
| **4** | Postgres schema + booking tools | `find_doctors`, `find_available_slots`, `create_appointment` invoked by the LLM successfully. |
| **5** | Reschedule / cancel + conflict logic | All 12 conflict scenarios pass unit tests. |
| **6** | Multilingual | Hindi + Tamil end-to-end; mid-call switch test passes. |
| **7** | Memory: session (Redis) + patient (PG) | Returning-patient scenario works; language preference persisted. |
| **8** | Semantic memory + summaries | Vector recall demonstrably injected into prompt; trace shows it. |
| **9** | Outbound campaigns | Scheduled reminder call fires, agent picks up campaign context, outcome logged. |
| **10** | Barge-in + latency tuning | P95 ≤ 450 ms on the benchmark script. Barge-in cuts off TTS within 200 ms. |
| **11** | Next.js dashboard | Live calls + drill-down + campaigns UI. Deployed to Vercel. |
| **12** | README + diagram + Loom + buffer | Submission-ready. |

---

## 16. Testing Strategy

### 16.1 Unit
- `booking/conflicts.py` — every conflict type, every alternative-slot ordering.
- `agent/language.py` — detection on a fixture of 60 utterances (20 per language, 10 code-mixed).
- `memory/*` — round-trip read/write, TTL expiry.

### 16.2 Integration (mock LLM)
- Replace LLM with a deterministic stub that emits scripted tool calls.
- Replay 30 dialogue fixtures; assert final `appointments` table state.

### 16.3 Latency benchmark
- `scripts/benchmark_latency.py` plays a recorded WAV (5 s of speech) into the pipeline 50 times and reports P50/P95/P99 of `t_first_audio - t_speech_end`.
- Run before every release; CI gate: P95 ≤ 450 ms.

### 16.4 End-to-end (real Twilio + real LLMs)
- 10-call suite covering: book / reschedule / cancel / conflict / language switch / barge-in / outbound reminder / outbound follow-up / unknown intent / hang-up mid-confirm.

### 16.5 Soak / concurrency
- Twilio trial caps at 5 concurrent calls; we'll verify with 5 simulated browser-WebRTC calls (no Twilio cap there) hitting the same server.

---

## 17. Deployment Strategy

- **Demo URL handed to evaluator:** `https://voiceagent-<hash>.modal.run` (Modal Starter, $30/mo free credits).
- **Twilio number:** trial number, configured to webhook `/twilio/inbound-voice`.
- **Dashboard:** `https://voiceagent.vercel.app`.
- **DB / Redis / Vector:** Upstash + Supabase (managed, free).
- **Loom recording done locally** with ngrok for guaranteed performance during the demo.
- **Horizontal scalability note in README:** Pipecat workers are stateless (state lives in Redis + PG); a load balancer in front of N Modal containers scales linearly. Twilio Media Streams are sticky per call so no extra session-affinity logic needed beyond LB defaults.

---

## 18. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Groq rate-limit hit during eval | Medium | High | LLMRouter auto-fails over to Cerebras then Gemini; STT fails over to local `faster-whisper`. |
| Twilio trial 10-min cap interrupts demo | High | Medium | Keep all demo calls < 8 min; pre-record the longer scenarios. |
| Edge-TTS endpoint changes / blocks | Low | High | Piper TTS local fallback wired in `tts_edge.py` behind a feature flag. |
| Supabase free project pauses overnight | Medium | Medium | Cron ping job (`/api/health` every 6 h) keeps it warm. |
| Latency drift on cross-region hops | Medium | Medium | Pin Modal region to `ap-south-1` if available; otherwise document the budget shift in the README. |
| Tamil ASR quality | Medium | Medium | Use `whisper-large-v3` (not turbo) for Tamil specifically — slightly slower but materially more accurate. Configurable per-language in STT layer. |

---

## 19. Deliverables Checklist (mirrors the brief)

- [ ] GitHub repo, runnable, clear structure
- [ ] Loom walkthrough ≤ 3 min: live demo + arch overview
- [ ] Architecture diagram (PNG/PDF) — exported from `docs/architecture.mmd`
- [ ] README covering: setup, architectural decisions, **memory design**, **latency breakdown**, tradeoffs, known limitations
- [ ] Demonstrable reasoning traces (admin dashboard + log files)
- [ ] Latency measurements logged + discussed
- [ ] All four bonus items addressed

---

## 20. Open Questions / Decisions to Confirm

**Resolved for implementation (2026-05-07):**

1. **Twilio number:** Use **Twilio trial** (US-format number acceptable). Document upgrading to a local IN number (~$1) as optional in README.
2. **Dashboard auth:** **Open / demo-only** — no auth gate; README warns not to expose publicly without adding auth.
3. **Tamil TTS:** Ship **Edge-TTS** (`ta-IN-PallaviNeural`). Optional future work: local Piper/XTTS if quality review fails.

*(Original discussion prompts retained below for audit trail.)*

1. Are we OK with a **Twilio trial number** (US-format) for the demo, or do we want to invest the $1 minimum for an Indian number? **→ Trial OK.**
2. Should the dashboard auth be open (demo-only) or behind a single hardcoded password? **→ Open demo; README disclaimer.**
3. Tamil voice quality on Edge-TTS — Plan B? **→ Edge-TTS first; Coqui/Piper as documented future work.**
