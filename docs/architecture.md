# Poiesis — System Architecture

> **Version:** v0.1.0 (Phase 4 Complete — Voice Pipeline Hardened)  
> **Stack:** Python 3.12 · asyncio · SQLite · Silero VAD · Deepgram · Cloudflare Workers AI  
> **Platform:** Linux x86_64 · Local-First

---

## 1. High-Level System Map

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          USER INTERFACE LAYER                           │
│                                                                         │
│   ┌──────────────────────┐          ┌──────────────────────────┐        │
│   │   Voice Mode (mic)   │          │   Text Mode (--text)     │        │
│   │   poiesis            │          │   poiesis --text         │        │
│   └──────────┬───────────┘          └────────────┬─────────────┘        │
│              │                                   │                      │
└──────────────┼───────────────────────────────────┼──────────────────────┘
               │                                   │
               ▼                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        PoiesisApp (Composition Root)                    │
│                        src/poiesis/app.py                               │
│                                                                         │
│   startup order: Logging → SQLite → LLM → TTS → VoicePipeline          │
│   shutdown order: Voice → Database → EventBus                           │
└───────────┬──────────────────────────────────────────┬──────────────────┘
            │                                          │
            ▼                                          ▼
┌───────────────────────┐              ┌───────────────────────────────────┐
│    VOICE PIPELINE     │              │          CORE INFRASTRUCTURE      │
│   (Phase 4 ✅)        │              │                                   │
│                       │              │  EventBus         CancellationToken│
│  Mic → VAD → STT →   │              │  ToolRegistry     ExecutionContext  │
│  LLM → TTS → Speaker  │              │  AgentRegistry    CredentialStore  │
│                       │              │  StructuredLog    Database(SQLite) │
└───────────────────────┘              └───────────────────────────────────┘
```

---

## 2. Startup & Shutdown Sequence

```
poiesis (CLI)
    │
    ▼
main.py → asyncio.run(run_app())
    │
    ▼
PoiesisApp.start()
    ├── 1. setup_logging()          [structlog, colored console, JSON-mode]
    ├── 2. run_migrations(db_path)  [SQLite DDL idempotent]
    ├── 3. db.connect()             [WAL mode, foreign_keys ON]
    ├── 4. get_llm_client()         [Cloudflare or Local via LLMFactory]
    ├── 5. get_tts_provider()       [Deepgram or Edge via TTSFactory]
    └── 6. VoicePipeline.start()    [Capture → VAD → STT → Playback]
            ├── AudioCapture.start()
            ├── AudioPlayback.start()
            └── DeepgramStreamingSTT.connect()
                    ├── _receive_loop() [asyncio.Task]
                    └── _keepalive_loop() [asyncio.Task — pings every 8s]

PoiesisApp.shutdown() [reverse order]
    ├── VoicePipeline.stop()
    │       ├── cancel _turn_task
    │       ├── cancel _pipeline_task
    │       ├── AudioCapture.stop()
    │       ├── AudioPlayback.close()
    │       └── DeepgramStreamingSTT.disconnect()
    ├── db.disconnect()
    └── event_bus.clear()
```

---

## 3. Voice Pipeline (End-to-End)

```
OS Microphone (sounddevice InputStream)
      │
      │  16 kHz, 16-bit Mono PCM, 512-sample frames (~32 ms each)
      │  PortAudio C callback → call_soon_threadsafe → asyncio.Queue
      ▼
AudioCapture.stream()  [async generator]
      │
      ▼
VoicePipeline._audio_loop()  [asyncio.Task]
      │
      │  Each 512-sample frame
      ▼
SileroVAD.process_chunk()
      │  ONNX inference (CPUExecutionProvider, 1 thread)
      │  Input: (1, 576) float32 (64 context + 512 audio frame) ← FIX (v5 requirement)
      │  Output: speech_probability ∈ [0.0, 1.0]
      │  Threshold: 0.5   Silence gap: 600 ms (18 frames)
      │
      │  state machine:
      ├── silent  → emit SpeechStarted event + prepend 320ms pre-roll buffer
      ├── speaking → forward frames to STT
      └── speaking → silent (600ms) → emit SpeechEnded + send Finalize to STT + reset VAD state ← FIX
      │
      ▼
DeepgramStreamingSTT  [persistent WebSocket]
      │
      │  wss://api.deepgram.com/v1/listen
      │  encoding=linear16, sample_rate=16000, channels=1
      │  model=nova-2, smart_format=true, interim_results=true, endpointing=300
      │
      │  Background tasks:
      │  ├── _receive_loop()   — parse transcripts, emit TranscriptPartial / TranscriptFinal
      │  └── _keepalive_loop() — send {"type":"KeepAlive"} every 8s ← FIX (prevents 12s timeout)
      │
      │  Reconnection: _is_reconnecting lock prevents stampede ← FIX
      │
      ▼ TranscriptFinal event
VoicePipeline._on_transcript_final()
      │
      │  TTFA marker expires if >5s since SpeechEnded (noise guard) ← FIX
      │
      ▼
message_handler(user_text, ExecutionContext)  [baton passed from PoiesisApp]
      │
      │  → [Phase 5: PolicyEngine.evaluate_request() will intercept here]
      │
      ▼
LLM.stream([Message], context)  [AsyncIterator[str]]
      │
      │  Cloudflare: POST /accounts/{id}/ai/run/{model}  Server-Sent Events
      │  Local:      POST http://localhost:11434/api/chat  OpenAI-compatible
      │
      ▼
token_collector()  [asyncio.Task — parallel to sentence_consumer]
      │
      │  Accumulate tokens into sentence_buffer
      │  Split on [.!?\n] → complete sentence
      │  Filter: skip if no alphanumeric chars (prevents empty TTS calls)
      │
      ▼  via asyncio.Queue[Optional[str]]
sentence_consumer()
      │
      ▼
TTS.stream_synthesize(sentence, context)
      │
      │  Deepgram:
      │  ├── POST https://api.deepgram.com/v1/speak?model=...&encoding=linear16&sample_rate=16000
      │  ├── RIFF/WAV 44-byte header stripped ← FIX (prevented clicks/pops)
      │  └── Yields raw int16 PCM chunks (1024 bytes = 512 samples = 32ms)
      │
      │  Edge TTS:
      │  ├── edge_tts.Communicate(text, voice).stream()
      │  ├── Collect MP3 chunks → miniaudio.decode() → 16kHz Mono int16 PCM
      │  └── Yields PCM in 1024-byte chunks
      │
      ▼
AudioPlayback.write(audio_chunk)
      │
      │  thread_queue.Queue.put_nowait()  ← FIX (thread-safe: asyncio → PortAudio C thread)
      │
      ▼
AudioPlayback._playback_callback()  [PortAudio C OS thread — NOT asyncio]
      │
      │  Drain thread_queue.Queue → bytearray buffer
      │  Fill outdata frames (zero-pad if buffer underrun)
      │  _stop_requested → fill with zeros immediately (<32ms barge-in)
      │
      ▼
OS Speaker (sounddevice OutputStream, 16kHz, 16-bit Mono)
```

---

## 4. Barge-In Interruption Flow

```
User starts speaking while assistant is playing audio
      │
      ▼
SileroVAD detects SpeechStarted → EventBus.publish(SpeechStarted)
      │
      ▼
VoicePipeline._on_speech_started()
      │
      │  is_assistant_active =
      │      playback.is_playing_audio       ← checks thread_queue + bytearray buffer
      │   OR _is_speaking_tts
      │   OR active_context not yet cancelled
      │
      ├── playback.stop()                    ← sets _stop_requested=True, clears buffer (<32ms)
      ├── _is_speaking_tts = False
      ├── active_context.cancellation_token.cancel()  ← propagates to LLM stream + TTS
      ├── _turn_task.cancel()                ← kills asyncio task for current generation
      └── EventBus.publish(BargeIn())

New TranscriptFinal arrives:
      │
      ▼
_on_transcript_final()
      ├── playback.reset()  ← clears _stop_requested for new turn
      └── asyncio.create_task(_process_turn(text, new_context))
```

---

## 5. LLM Provider System

```
BaseLLMClient (ABC)
├── generate(messages, tools) → LLMResponse
├── stream(messages) → AsyncIterator[str]
└── generate_structured(messages, schema) → BaseModel

LLMFactory (singleton)
├── LLMProvider.CLOUDFLARE → CloudflareLLMClient
│       ├── httpx AsyncClient → POST Cloudflare Workers AI REST API
│       ├── SSE streaming (server-sent events)
│       ├── Retry: max 3, exponential backoff
│       ├── CancelledError / GeneratorExit handled ← FIX (no athrow() crash)
│       └── Tool call parsing from Cloudflare response format
│
└── LLMProvider.LOCAL → LocalLLMClient
        ├── httpx AsyncClient → POST http://localhost:11434/api/chat
        ├── OpenAI-compatible request/response format
        ├── Falls back gracefully if Ollama not running
        └── CancelledError / GeneratorExit handled ← FIX
```

---

## 6. TTS Provider System

```
BaseTTSProvider (ABC)
├── synthesize(text) → bytes
└── stream_synthesize(text, voice_id, context) → AsyncIterator[bytes]

TTSFactory (singleton, selected by TTS_PROVIDER env var)
├── TTSProvider.DEEPGRAM → DeepgramTTSProvider
│       ├── httpx streaming POST → linear16 encoding
│       ├── WAV header (RIFF) stripped from first chunk ← FIX
│       ├── Alphanumeric guard (skip empty/punctuation-only chunks)
│       └── Cancellation-token aware mid-stream
│
└── TTSProvider.EDGE → EdgeTTSProvider
        ├── edge_tts.Communicate WebSocket stream → MP3 chunks
        ├── miniaudio.decode() → 16kHz Mono int16 PCM
        ├── Alphanumeric guard (skip non-speakable tokens)
        └── Cancellation-token aware mid-stream
```

---

## 7. Database Layer

```
SQLite  (data/poiesis.db)
    WAL mode ON · foreign_keys ON · synchronous = NORMAL

Tables:
├── tasks           (id, title, description, status, priority, due_at, ...)
├── routines        (id, title, recurrence_rule RRULE, next_run_at, is_active, ...)
├── calendar_events (id, title, start_at, end_at, location, is_all_day, ...)
├── reminders       (id, title, remind_at, is_recurring, recurrence_rule, is_done)
├── conversations   (id, session_id, role, content, tool_calls JSON, created_at)
├── memories        (id, category, content, chroma_id, created_at, updated_at)
├── scheduler_jobs  (id, job_type, entity_id, trigger_at, is_recurring, status)
├── user_config     (key, value, updated_at)
└── skins           (id, name, agent_type, voice_id, personality_description, is_active)

Database class (aiosqlite)
├── connect()       — enforces PRAGMAs on every connection
├── transaction()   — async context manager, auto-rollback on exception
├── execute()       — single query + commit
├── fetch_one()     — returns Optional[dict]
└── fetch_all()     — returns list[dict]

Migrations (src/poiesis/database/migrations.py)
└── Idempotent SQL scripts — safe to re-run on every startup
```

---

## 8. Core Infrastructure

```
EventBus  (src/poiesis/core/event_bus.py)
├── Async pub/sub: publish(Event) → all subscribers notified
├── Fault-tolerant: subscriber failure does not block other subscribers
├── Supports both sync and async handlers
└── Events defined in core/events.py:
    Voice:   SpeechStarted, SpeechEnded, BargeIn
             TranscriptPartial, TranscriptFinal
             TTSStarted, TTSFinished
    Agent:   AgentChanged
    Tool:    ToolStarted, ToolFinished
    Policy:  ConfirmationRequired, ConfirmationReceived
    Sched:   SchedulerTriggered

ExecutionContext  (src/poiesis/core/context.py)
├── request_id      — UUID per turn (tracing)
├── session_id      — UUID per session
├── current_agent   — "manager" | "organizer"
├── current_skin    — "kairo" | "kooki"
├── privacy_mode    — privacy | balanced | intelligence
├── permission_state — granted | pending_confirmation | denied
└── cancellation_token (CancellationToken)
        ├── cancel()          — propagates to all streams
        ├── is_cancelled      — checked at every yield point
        ├── raise_if_cancelled()
        └── add_callback()    — for cleanup hooks

CredentialStore  (src/poiesis/core/credentials.py)
├── EnvCredentialStore   — reads from os.environ / .env
└── KeyringCredentialStore — reads from OS system keyring (future)

ToolRegistry  (src/poiesis/core/tool_registry.py)
└── Registers tools per agent, returns ToolSchema list for LLM prompting

AgentRegistry  (src/poiesis/core/agent_registry.py)
└── Registers BaseAgent instances by name for routing
```

---

## 9. Configuration System

```
Settings (pydantic-settings BaseSettings)
    Loaded from: .env file + environment variables

┌─────────────────────────────────────────────────────────────┐
│ Variable               │ Default              │ Options      │
├─────────────────────────────────────────────────────────────┤
│ LLM_PROVIDER           │ cloudflare           │ cloudflare,  │
│                        │                      │ local        │
│ LLM_MODEL              │ llama-3.1-8b-instruct│ any model    │
│ TTS_PROVIDER           │ deepgram             │ deepgram,    │
│                        │                      │ edge         │
│ PRIVACY_MODE           │ balanced             │ privacy,     │
│                        │                      │ balanced,    │
│                        │                      │ intelligence │
│ DEEPGRAM_API_KEY       │ —                    │ SecretStr    │
│ CLOUDFLARE_ACCOUNT_ID  │ —                    │ str          │
│ CLOUDFLARE_API_TOKEN   │ —                    │ SecretStr    │
│ LOCAL_LLM_URL          │ localhost:11434      │ URL          │
│ SQLITE_PATH            │ ./data/poiesis.db    │ Path         │
│ CHROMA_PATH            │ ./data/chroma        │ Path         │
│ CREDENTIAL_BACKEND     │ env                  │ env, keyring │
│ LOG_LEVEL              │ INFO                 │ DEBUG..ERROR │
│ USER_TIMEZONE          │ Asia/Kolkata         │ IANA tz      │
│ ACTIVE_MANAGER_SKIN    │ kairo                │ str          │
│ ACTIVE_ORGANIZER_SKIN  │ kooki                │ str          │
└─────────────────────────────────────────────────────────────┘
```

---

## 10. Interfaces

```
Voice Mode (default)
    poiesis
    └── PoiesisApp.start(enable_voice=True)
        → Continuous mic listening, VAD gating, full voice loop

Text / REPL Mode
    poiesis --text [--debug]
    └── PoiesisApp.start(enable_voice=False)
        → TextREPL.run()
            ├── stdin → process_turn(text)
            ├── handler = PoiesisApp.process_text
            ├── Standard mode: prints "Kairo > ..." response
            └── Debug mode: prints request_id, active agent, tool calls

No-Voice Mode
    poiesis --no-voice
    └── PoiesisApp.start(enable_voice=False)
        → No AudioCapture / Playback / STT (for environments without audio hw)
```

---

## 11. Observability & Logging

```
structlog  (src/poiesis/observability/logging.py)
├── Every log entry includes:
│   ├── timestamp (ISO 8601 UTC)
│   ├── level
│   ├── component  (e.g. "voice.vad", "voice.stt.deepgram", "llm.factory")
│   └── key=value structured fields
│
├── Sensitive key redaction (api_key, token, secret, password, authorization)
│
├── Development mode: colored human-readable console output
└── Production mode: single-line JSON (json_format=True)

TTFA Measurement (Time to First Audio)
├── SpeechEnded → _speech_end_time = perf_counter()
├── First audio chunk played → log "✨ TTFA: X ms"
├── Stale timer expiry: >5s with no transcript → reset (noise guard) ← FIX
└── Target: < 800 ms under normal conditions (PRD Section 34)
```

---

## 12. Thread Safety Model

```
Thread boundaries in Poiesis:

┌─────────────────────────┐        ┌────────────────────────────┐
│   asyncio event loop    │        │  PortAudio C OS Thread     │
│   (main thread)         │        │  (sounddevice callback)    │
├─────────────────────────┤        ├────────────────────────────┤
│ AudioCapture.write →    │        │ AudioCapture._audio_callback│
│   asyncio.Queue via     │◄──────►│   → call_soon_threadsafe() │
│   call_soon_threadsafe  │        │                            │
│                         │        │ AudioPlayback._playback_   │
│ AudioPlayback.write →   │◄──────►│   callback                 │
│   thread_queue.Queue    │        │   → thread_queue.Queue     │
│   .put_nowait()    ← FIX│        │     .get_nowait()   ← FIX  │
└─────────────────────────┘        └────────────────────────────┘

Rule: asyncio.Queue is ONLY used for AudioCapture (asyncio→asyncio).
      thread_queue.Queue is used for AudioPlayback (asyncio→C thread).
```

---

## 13. Hardware & Audio Specs

```
Microphone Input:
├── Sample Rate:   16,000 Hz (16 kHz)
├── Channels:      1 (Mono)
├── Bit Depth:     16-bit signed integer (int16)
├── Frame Size:    512 samples = 32 ms per chunk
└── Format:        Raw PCM bytes (numpy int16 → bytes)

Speaker Output:
├── Sample Rate:   16,000 Hz
├── Channels:      1 (Mono)
├── Bit Depth:     16-bit signed integer
├── Chunk Size:    512 samples = 32 ms
├── Buffer:        Contiguous bytearray (arbitrary incoming sizes handled)
└── Barge-in Stop: < 32 ms (single callback cycle)

Silero VAD Model:
├── File:         models/silero_vad.onnx  (2.3 MB)
├── Input Shape:  (1, 576) float32 (64 rolling context + 512 frame) ← FIX (v5 requirement)
├── RNN State:    (2, 1, 128) float32  — stateful across frames
├── Speech Thr:   0.5 probability
├── Silence Gap:  600 ms
└── Pre-roll:     320 ms (10 frames) buffered before detection onset
```

---

## 14. Key Design Decisions (ADR Index)

| ADR | Title | Decision |
|-----|-------|----------|
| [ADR-001](./DECISIONS/ADR-001-Required_sys_library.md) | Required system libraries | libportaudio2, onnxruntime, sounddevice |
| [ADR-002](./DECISIONS/ADR-002-async-stream-cancellation-and-audio-feedback.md) | Stream cancellation & audio feedback | CancellationToken, WAV header strip, bytearray buffer |
| [ADR-003](./DECISIONS/ADR-003-voice-pipeline-v1-scope-and-future-resilience.md) | Voice Pipeline V1 scope & resilience | Headphone-first echo strategy, KeepAlive, reconnect guard |

---

## 15. Phase Completion Status

| Phase | Name | Status |
|-------|------|--------|
| 1 | Project Foundation (config, logging, structure) | ✅ Complete |
| 2 | Database Layer (SQLite, migrations, models) | ✅ Complete |
| 3 | LLM & Provider Abstraction | ✅ Complete |
| 4 | Voice Layer (VAD, STT, TTS, pipeline, barge-in) | ✅ Complete + Hardened |
| 5 | Policy Layer | ✅ Complete |
| 6 | Memory Layer (ChromaDB, MemoryService) | ✅ Complete |
| 7 | Manager Agent (Kairo) | ✅ Complete |
| 8 | Organizer Agent (Kooki) + Tools | ✅ Complete |
| 9 | Scheduler | ✅ Complete |
| 10 | Skin System | ✅ Complete |
| 11 | GUI — Floating HUD (Tauri) | 🔜 Next |
| 12 | Observability & Testing (full suite) | ⏳ Pending |

---

## 16. File Structure

```
Aither_Project/
├── src/poiesis/
│   ├── main.py                    CLI entrypoint (argparse)
│   ├── app.py                     Composition Root (PoiesisApp)
│   ├── config.py                  Settings (pydantic-settings)
│   ├── core/
│   │   ├── agent.py               BaseAgent ABC
│   │   ├── agent_registry.py      AgentRegistry (name → agent)
│   │   ├── context.py             ExecutionContext + CancellationToken
│   │   ├── credentials.py         CredentialStore (env / keyring)
│   │   ├── event_bus.py           Async pub/sub EventBus
│   │   ├── events.py              All Event types (Voice, Tool, Policy, Sched)
│   │   ├── exceptions.py          PoiesisError hierarchy
│   │   ├── message.py             Message, Response, Role, ToolCall
│   │   ├── tool.py                BaseTool ABC + ToolResult
│   │   └── tool_registry.py       ToolRegistry (name → tool per agent)
│   ├── database/
│   │   ├── connection.py          Database (aiosqlite, WAL, transactions)
│   │   ├── migrations.py          Idempotent DDL runner
│   │   └── models.py              Pydantic models for all 9 tables
│   ├── llm/
│   │   ├── client.py              BaseLLMClient ABC
│   │   ├── factory.py             LLMFactory (singleton, cached)
│   │   └── providers/
│   │       ├── cloudflare.py      Cloudflare Workers AI (SSE, retry)
│   │       └── local.py           Local Ollama / OpenAI-compatible
│   ├── voice/
│   │   ├── audio.py               AudioCapture + AudioPlayback (thread-safe)
│   │   ├── pipeline.py            VoicePipeline (orchestrator)
│   │   ├── vad/silero.py          SileroVAD (ONNX, 512-sample guard)
│   │   ├── stt/deepgram.py        DeepgramStreamingSTT (keepalive, reconnect)
│   │   └── tts/
│   │       ├── base.py            BaseTTSProvider ABC
│   │       ├── deepgram.py        DeepgramTTSProvider (WAV-stripped)
│   │       ├── edge.py            EdgeTTSProvider (MP3 → PCM via miniaudio)
│   │       └── factory.py         TTSFactory (singleton)
│   ├── interfaces/
│   │   └── repl.py                TextREPL (--text mode)
│   └── observability/
│       └── logging.py             structlog setup + sensitive-key redaction
├── models/
│   └── silero_vad.onnx            Neural VAD model (2.3 MB, local)
├── docs/
│   ├── architecture.md            This document
│   ├── Poiesis_PRD_v1.0.md        Product Requirements
│   ├── Poiesis_V1_Tasks.md        Task breakdown
│   └── DECISIONS/
│       ├── ADR-001-Required_sys_library.md
│       ├── ADR-002-async-stream-cancellation-and-audio-feedback.md
│       └── ADR-003-voice-pipeline-v1-scope-and-future-resilience.md
├── tests/unit/                    85 tests passing
├── pyproject.toml                 uv + dependencies
└── .env                           Secrets (gitignored)
```
