# Product Requirements Document (PRD) — Poiesis Version 1.1

**Product:** Poiesis (Desktop Privacy-First Voice Agent)  
**Version:** 1.1 — Speed, Accuracy, Multi-Provider Architecture & Naturalness  
**Date:** 2026-10-06  
**Status:** Approved for Implementation  
**Baseline:** Poiesis v1.0 (Git Tag `v1.0-hardware-verified`, Commit `b1321e4`)  
**Target Release:** v1.1.0  

---

## 1. Executive Summary & Vision

Poiesis v1.0 established the working core: dual-agent architecture (Kairo/Kooki), real-time physical audio capture/playback, neural Silero VAD, Deepgram STT, Cloudflare LLM, Edge TTS, SQLite state, and a 98-case test harness. 

However, real-world hardware verification revealed three operational bottlenecks:
1. **Physical Latency Bottleneck (3,625 ms observed TTFA):** Driven by remote cloud inference roundtrips (Cloudflare TTFT: 3,235 ms), remote TTS buffering (1,621 ms), and wide STT silence endpointing (1,200 ms).
2. **Schema & Argument Extraction Friction (79.3% accuracy, 28/98 failures):** Generative models understand user intents but output natural argument keys (`start_at` vs `start_time`, `to` vs `recipient`), causing validation rejections.
3. **Conversational "Coldness":** Lack of instantaneous auditory acknowledgment during complex tool processing, rigid turn-taking without push-to-talk, and background noise sensitivity.

**Poiesis v1.1** transforms Poiesis from a working prototype into a responsive, highly accurate, and natural desktop voice assistant. It focuses on five pillars:
- **Accuracy & Robust Tool Schemas:** Pydantic semantic argument aliasing and system prompt boundary enforcement to raise intent accuracy to $>95\%$.
- **"Laya" Fast-Path Decision Layer:** A sub-50ms open-source System-1 intent and route classification engine upstream of generative agents.
- **Multi-Provider Ecosystem & Local Fast-Path:** Pluggable local LLMs (Ollama / llama.cpp) and low-latency TTS providers (Deepgram Aura / Piper) to drive physical TTFA $<600\text{ ms}$.
- **Latency Optimization Engine:** 400ms STT turn endpointing, speculative execution on interim transcripts, and parallelized worker-pool TTS chunking.
- **Conversational Naturalness:** Contextual conversational fillers (*"Checking your calendar..."*), low-latency earcons/chimes ($<150\text{ ms}$), SSML prosody micro-pauses, and OS Push-to-Talk (PTT).

---

## 2. Key Performance Indicators & Target Metrics

| Metric | v1.0 Baseline | v1.1 Target | Measurement Method |
|---|---|---|---|
| **End-to-End Physical TTFA** | 3,625 ms | **$< 600$ ms** (Local) / **$< 900$ ms** (Cloud) | `scripts/test_voice_loop.py` timing ladder |
| **LLM Time-To-First-Token (TTFT)** | 3,235 ms (Cloudflare) | **$< 180$ ms** (Local Ollama) / **$< 500$ ms** (Cloud) | LLM streaming first token counter |
| **TTS Time-To-First-Audio (TTFAudio)** | 1,621 ms (Edge TTS) | **$< 150$ ms** (Aura / Piper) | Playback ring-buffer write timestamp |
| **STT Turn Endpoint Delay** | 1,200 ms | **$\le 400$ ms** | VAD offset / Deepgram `speech_final` window |
| **Intent Benchmark Score** | 79.34% (70/98) | **$\ge 95.0\%$ (93+/98)** | 98-case `tests/harness` benchmark suite |
| **Tool Argument Matching Rate** | 68.2% | **$\ge 96.0\%$** | Parameter validation tolerance scorer |
| **Perceived Tool Latency (Earcon)** | None (Dead air) | **$< 150$ ms** | Instant chime playback on tool trigger |

---

## 3. Core Feature Pillars & Functional Requirements

### Pillar 1: Schema Resilience & Resolution of 28 LLM Evaluation Failures

#### Requirements:
- **FR-1.1 (Pydantic Semantic Argument Aliasing):**
  All 12 tool parameter models in [`src/poiesis/tools/`](file:///home/avinash/projects/Aither_Project/src/poiesis/tools/) must utilize Pydantic `Field(..., validation_alias=AliasChoices(...))` to accept natural language synonyms:
  - `create_event`: `start_time` accepts `['start_at', 'start_date', 'time', 'start']`.
  - `update_event`: `title_query` accepts `['title', 'event_name', 'name']`.
  - `draft_email` / `send_email`: `recipient` accepts `['to', 'email_to', 'target']`; `body` accepts `['content', 'message', 'text']`.
  - `create_reminder` / `update_reminder`: `delay_minutes` accepts `['delay', 'minutes', 'in_minutes']`.
  - `create_task`: `title` accepts `['task_name', 'name', 'description']`.
  - `update_routine`: `time` accepts natural strings (`"6 PM"`, `"18:00"`) and converts automatically to ISO 24-hr `HH:MM`.
- **FR-1.2 (System Prompt Role Enforcement):**
  Update Kairo (Manager) and Kooki (Organizer) system prompts with unambiguous operational boundaries:
  - *Rule 1:* Calendar events, reminders, tasks, and routines must ALWAYS route to Kooki (`organizer`). Routine setups must NEVER be stored as passive memory.
  - *Rule 2:* Statements stating task completion (*"I finished the database task"*) must invoke `complete_task`, never reply solely conversationally.
  - *Rule 3:* Personal user updates (*"Update my coffee to almond cappuccino"*) must invoke `update_memory`.
- **FR-1.3 (Email Search vs. Read Disambiguation):**
  Clarify schema descriptions: `read_email` requires an explicit alphanumeric `email_id`; `search_email` handles text queries (`sender`, `query`).

---

### Pillar 2: "Laya" System-1 Fast-Path Classification Engine

#### Requirements:
- **FR-2.1 (Sub-50ms Routing Gating):**
  Introduce **Laya** (`src/poiesis/classifier/laya.py`), a lightweight, embeddable local classifier executing upstream of the generative LLM.
- **FR-2.2 (Deterministic Intent Mapping):**
  Laya classifies incoming transcripts in $< 40\text{ ms}$ into primary domains:
  - `SYSTEM_CONTROL` (Volume, brightness, mute, battery, wifi) $\rightarrow$ Directly dispatches Level A tools without LLM tokens.
  - `ORGANIZER_MUTATION` (Tasks, calendar, reminders, routines) $\rightarrow$ Pre-routes to Kooki with specialized system schema.
  - `ORGANIZER_QUERY` (Schedule lookup, availability, task listing) $\rightarrow$ Pre-routes to Kooki read tools.
  - `MEMORY_OPERATION` (Store/search user facts) $\rightarrow$ Pre-routes to Memory service.
  - `GENERAL_CONVERSATION` $\rightarrow$ Routes to Kairo conversational mode.
- **FR-2.3 (Zero External Overhead):**
  Implemented using ONNX-runtime embeddings or fast similarity vectors (`all-MiniLM-L6-v2` / local embedding cache), consuming $< 50\text{ MB}$ RAM.

---

### Pillar 3: Multi-Provider Ecosystem & Local Fast-Path

#### Requirements:
- **FR-3.1 (Pluggable Local LLM Provider - Ollama / llama.cpp):**
  - Implement `OllamaLLMProvider` in [`src/poiesis/llm/providers/ollama.py`](file:///home/avinash/projects/Aither_Project/src/poiesis/llm/providers/ollama.py) supporting local models (`qwen2.5:3b-instruct`, `llama3.2:3b`).
  - Provide asynchronous token streaming over local HTTP API (`http://127.0.0.1:11434/api/generate`).
  - Target TTFT: $< 180\text{ ms}$ on local GPU/CPU.
- **FR-3.2 (Low-Latency Streaming TTS Providers):**
  - **Deepgram Aura TTS (`src/poiesis/voice/tts/deepgram_aura.py`):** Streaming linear PCM audio over WebSocket with TTFAudio $< 150\text{ ms}$.
  - **Piper TTS (`src/poiesis/voice/tts/piper.py`):** Embedded local neural TTS for offline execution ($< 80\text{ ms}$ TTFAudio).
  - **Edge TTS:** Retained as cloud default with streaming SSML clause micro-pauses.
- **FR-3.3 (Runtime Provider Switching):**
  Configuration via `.env`:
  ```bash
  LLM_PROVIDER=ollama          # options: cloudflare, ollama, local
  OLLAMA_MODEL=qwen2.5:3b-instruct
  TTS_PROVIDER=deepgram_aura   # options: edge, deepgram_aura, piper
  ```

---

### Pillar 4: Latency Reduction Engine ($< 600\text{ ms}$ Physical TTFA)

#### Requirements:
- **FR-4.1 (STT Endpoint Window Tuning):**
  - Lower trailing silence completion window from $1,200\text{ ms} \rightarrow 400\text{ ms}$.
  - Tune Deepgram listen query parameter: `endpointing=300`.
- **FR-4.2 (Speculative Execution on Interim Transcripts):**
  - When Deepgram streams a partial transcript with speech confidence $> 0.85$ and a clear command signature (e.g. *"Set volume to..."* or *"What is my schedule..."*), initiate LLM prompt preparation and speculative token streaming in background.
  - If the finalized transcript alters intent, cancel token generator gracefully via `asyncio.Task.cancel()`.
- **FR-4.3 (Parallel TTS Sentence Worker Pool):**
  - Decouple LLM sentence parsing from TTS playback using an async worker queue (`asyncio.Queue[str]`).
  - While sentence $N$ is being played through speakers, sentence $N+1$ synthesizes concurrently.

---

### Pillar 5: Conversational Naturalness & Interaction Polish

#### Requirements:
- **FR-5.1 (Contextual Spoken Fillers):**
  For tools with execution duration $> 500\text{ ms}$ (`search_email`, `find_availability`, web tools), immediately emit an audible micro-filler before tool completion:
  - **Kairo:** *"Let me check that..."*, *"One moment..."*
  - **Kooki:** *"Checking your calendar..."*, *"Looking up your tasks..."*
  - Earliest voice response occurs within $200\text{ ms}$ of user speech offset.
- **FR-5.2 (Tool Execution Earcons / Chimes):**
  Implement high-frequency subtle auditory tones ($440\text{Hz}$ / $880\text{Hz}$ soft sine tones, 40ms duration):
  - *Trigger Chime:* Plays within 50ms of tool invocation.
  - *Completion Chime:* Plays on successful tool return.
- **FR-5.3 (SSML Prosody & Micro-Pauses):**
  Inject `<break time='150ms'/>` at sentence boundaries and commas to avoid robotic rapid-fire speech.
- **FR-5.4 (Push-to-Talk Global Hotkey):**
  Add OS-level hotkey listener (e.g. `Super + Space` or `Ctrl + Shift + Space`) to manually open/close microphone listening without requiring continuous open-mic VAD.
- **FR-5.5 (Dynamic VAD Noise Calibration):**
  Sample ambient environment for 500ms on pipeline startup to set baseline RMS noise floor, preventing HVAC/fan chatter from triggering false barge-ins.

---

## 4. Architectural Data Flow in v1.1

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Mic as Microphone / PTT Hotkey
    participant VAD as Silero VAD (Noise Calibrated)
    participant STT as Deepgram Streaming STT
    participant Laya as Laya System-1 Classifier (<40ms)
    participant Agent as Manager / Organizer LLM (Local / Cloud)
    participant Tool as Tool Execution & Earcon Audio
    participant TTS as Fast TTS (Aura / Piper / Edge)
    participant Speaker as Audio Playback Ring Buffer

    User->>Mic: "Schedule design review tomorrow at 3 PM"
    Mic->>VAD: Audio PCM Chunks (256/512 samples)
    VAD->>STT: Stream Audio Frames
    STT-->>Laya: Partial / Final Transcript (Endpoint 400ms)
    Laya->>Laya: Fast Route Classify: ORGANIZER_MUTATION (35ms)
    Laya->>Tool: Play Start Earcon Chime (Sub-100ms)
    Laya->>Agent: Route to Kooki with Aliased Schema
    Agent->>Tool: Execute create_event(title="Design Review", start_time="15:00")
    Tool-->>Speaker: Play Success Earcon Chime
    Agent->>TTS: Stream Token Sentence: "I've scheduled design review..."
    TTS->>Speaker: Stream First Audio Frame (<150ms TTFAudio)
    Speaker->>User: Spoken Confirmation Heard (<600ms Total Physical TTFA)
```

---

## 5. Non-Functional Requirements (NFRs)

1. **Local Privacy Mode Guarantee:** When configured with `LLM_PROVIDER=ollama` and `TTS_PROVIDER=piper`, zero user voice audio or transcript text leaves `localhost`.
2. **Backward Compatibility:** All existing 342 unit and integration tests must remain 100% green without regressions.
3. **Memory Footprint:** The combined background daemon (including VAD, Laya classifier, and audio ring-buffers) must remain $< 300\text{ MB}$ RSS on Linux.
4. **Resilience to Network Jitter:** If cloud STT or LLM drops connection, pipeline automatically handles retry or gracefully speaks an error without crashing the daemon.

---

## 6. Implementation Plan & Release Milestones

### Sprint 1: Accuracy & Schema Normalization (Days 1–2)
- [ ] Implement Pydantic `AliasChoices` across all 12 tool models.
- [ ] Refine Kairo and Kooki system prompts for strict routing boundaries.
- [ ] Re-run 98-case test harness; verify benchmark score achieves $> 92\%$.

### Sprint 2: "Laya" Fast-Path Classifier (Days 3–4)
- [ ] Implement `src/poiesis/classifier/laya.py`.
- [ ] Add deterministic Level-A direct dispatch (Volume, Brightness, Mute).
- [ ] Benchmark classification latency ($< 50\text{ ms}$).

### Sprint 3: Multi-Provider & Local Fast-Path (Days 5–6)
- [ ] Build `OllamaLLMProvider` in `src/poiesis/llm/providers/ollama.py`.
- [ ] Build `DeepgramAuraTTS` and `PiperTTS` streaming providers.
- [ ] Add runtime provider switching in `.env` and `settings.py`.

### Sprint 4: Latency Engine & Speculative Execution (Days 7–8)
- [ ] Reduce STT endpointing window to 400ms.
- [ ] Implement sentence worker queue for parallel TTS synthesis.
- [ ] Implement speculative LLM initiation on high-confidence interim transcripts.

### Sprint 5: Conversational Naturalness & Verification (Days 9–10)
- [ ] Add contextual fillers (*"Checking..."*) for tools $> 500\text{ ms}$.
- [ ] Add sub-200ms audio earcon feedback.
- [ ] Add Push-to-Talk hotkey and VAD noise floor calibration.
- [ ] Run full physical voice loop benchmark on hardware; verify Physical TTFA $< 600\text{ ms}$.
- [ ] Tag and release `v1.1.0`.

---

## 7. Approval & Sign-Off

- **Lead Architect / Pair Programmer:** Antigravity AI  
- **Product Owner:** Avinash  
- **Approved Date:** 2026-10-06  
- **Release Target:** `Poiesis v1.1.0`
