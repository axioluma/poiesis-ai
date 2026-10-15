# Backend System Architecture: Poiesis / Aither

## 1. Executive Summary

The **Poiesis / Aither Backend** is an autonomous, local-first conversational voice intelligence engine. Built in Python 3.11+, it handles real-time audio perception, low-latency intent routing, dual-agent cognitive deliberation, episodic/semantic memory retrieval, safety policy enforcement, and asynchronous tool scheduling without relying on external frontend interfaces or intermediate integration APIs.

---

## 2. Backend Architecture Diagram

```mermaid
flowchart TD
    subgraph VoiceEngine ["1. Acoustic & Voice Pipeline"]
        Mic["Microphone (AudioCapture)"] --> VAD["Silero VAD (ONNX v5)"]
        VAD --> STTRouter["STT Router\n(Deepgram / SenseVoice / Moonshine)"]
        TTS["TTS Engine\n(Deepgram Aura / Edge-TTS / Kokoro)"] --> Speaker["AudioPlayback\n(Thread-Safe Barge-in Queue)"]
    end

    subgraph EventSystem ["2. Runtime Core & Event Bus"]
        EventBus["Async EventBus\n(Typed Event Dispatcher)"]
        CompositionRoot["PoiesisApp\n(Composition Root & Lifecycle)"]
    end

    subgraph TurnRouter ["3. Turn Orchestration & Fast Path"]
        Classifier["Laya Fast Classifier & Interrupt Detector\n(<50ms Latency Decision)"]
    end

    subgraph DualAgent ["4. Dual-Agent Cognitive Core"]
        Manager["Manager Agent\n(Dialogue Lead, Persona & Reasoning)"]
        Organizer["Organizer Agent\n(Deterministic Planner & Tool Dispatcher)"]
    end

    subgraph ExecutionPlane ["5. Execution, Policy & Tool Runtime"]
        Policy["Policy Engine & Confirmation Manager\n(Risk Tiering & Approvals)"]
        ToolRegistry["Tool Registry\n(Tasks, Routines, Calendar, Email, Reminders, Volume)"]
    end

    subgraph PersistencePlane ["6. Memory & Persistence Subsystem"]
        MemoryService["Memory Service & Context Firewall\n(Token Budget & Deduplication)"]
        SQLite["SQLite (aiosqlite)\n(Conversations, Tasks, Routines, Config)"]
        Chroma["ChromaDB Vector Store\n(Semantic Facts & Episodic Memory)"]
    end

    subgraph BackgroundServices ["7. Background Automation & Customization"]
        Scheduler["Poiesis Scheduler\n(APScheduler Cron/Intervals)"]
        SkinManager["Skin & Persona Manager\n(Dynamic Voice & Prompt Injection)"]
    end

    %% Pipeline & Core Interconnections
    Mic -.-> VAD
    VAD --> STTRouter
    STTRouter --> EventBus
    EventBus <--> TurnRouter
    TurnRouter -->|Barge-in / Cancel| Speaker
    TurnRouter -->|Complex Turns| Manager
    
    %% Agent & Execution Flow
    Manager <--> Organizer
    Organizer --> Policy
    Policy --> ToolRegistry
    
    %% Memory & State Flow
    Manager <--> MemoryService
    Organizer <--> MemoryService
    MemoryService <--> SQLite
    MemoryService <--> Chroma
    
    %% Output & Audio Return
    Manager --> TTS
    TTS --> Speaker
    
    %% Scheduling & Skins
    Scheduler -.-> EventBus
    SkinManager -.-> Manager
    CompositionRoot --- EventBus
```

---

## 3. Subsystem Breakdown

### 3.1. Acoustic & Voice Processing Engine (`src/poiesis/voice`)
Responsible for physical audio streaming, frame-level voice detection, speech-to-text, and audio rendering.
- **Audio Capture (`audio.py`):** Captures 16 kHz, 16-bit mono linear PCM in 512-sample (32 ms) frames using PortAudio (`sounddevice`). Employs a bounded circular queue to eliminate latency drift.
- **Voice Activity Detection (`vad/silero.py`):** Runs Silero VAD v5 ONNX with RNN hidden-state continuity. Features an energy heuristic fallback (RMS) and a 320 ms pre-speech circular buffer to preserve beginning phonemes.
- **STT Router (`stt/router.py`):** Supports unified switching between cloud streaming (Deepgram Nova WebSocket) and local models (SenseVoice, Moonshine, Whisper, Cactus). Emits `TranscriptPartial` and `TranscriptFinal` events.
- **Audio Playback & Barge-in (`audio.py`):** Dedicated playback thread consuming an asyncio queue. Instantly clears the buffer and halts output when user speech interruption (barge-in) is detected.
- **TTS Synthesis Engine (`tts/`):** Streamed audio output via Deepgram Aura, Microsoft Edge TTS, or Kokoro ONNX, chunked along sentence boundaries to minimize Time-to-First-Audio (TTFA).

### 3.2. Turn Orchestrator & Fast Path (`src/poiesis/classifier`)
Bypasses the full LLM loop for latency-critical interactions.
- **Laya Classifier Adapter:** Evaluates interim and final transcripts against structured intent classes in under 50 ms.
- **Fast Interrupt Detector:** Detects conversational cancellations, stop commands, and barge-in intents instantly.
- **Cadence & Acknowledgment Routing:** Selects between instant acoustic tokens (*"Mm-hmm"*, *"Got it"*) and full cognitive passes.

### 3.3. Dual-Agent Cognitive Core (`src/poiesis/manager` & `src/poiesis/agents`)
Separates conversational dialogue from deterministic tool operations:
- **Manager Agent (`manager.py`):**
  - Maintains multi-turn conversation context, persona voice, and communicative intent.
  - Generates streaming conversational output.
  - Delegates concrete actions and structured requirements to the Organizer.
- **Organizer Agent (`agents/organizer/agent.py`):**
  - Specialized execution agent that reasons over tools, arguments, and schemas.
  - Translates natural language directives into structured function calls.
  - Returns deterministic results and execution status back to the Manager.

### 3.4. Memory Subsystem & Context Firewall (`src/poiesis/memory`)
Provides multi-tiered persistence and strict token management:
- **Relational Storage (`database/`):** Async SQLite (`aiosqlite`) storing chat sessions, structured tasks, routines, and user preferences.
- **Semantic Vector Storage (`memory/vector/chroma.py`):** ChromaDB embedding store for semantic fact extraction and long-term user context.
- **Context Firewall & Budget Manager (`memory/context_firewall.py`, `budget.py`):** Sanitizes prompts, prevents context window overflow, and deduplicates retrieved memories.

### 3.5. Safety Policy & Confirmation Manager (`src/poiesis/policy`)
Enforces authorization and risk governance on agent actions:
- **Policy Engine (`policy_engine.py`):** Evaluates tool invocations against safety tiers (Read-Only, Safe Modification, High Risk / Destructive).
- **Confirmation Manager (`confirmation_manager.py`):** Pauses execution and dispatches confirmation events for high-risk operations (e.g., sending emails, deleting records).

### 3.6. Tool Registry & Execution Plane (`src/poiesis/tools`)
Modular, type-safe execution primitives:
- **System Tools:** OS volume control, device settings, process helpers.
- **Personal Productivity Tools:** Task tracking, routines, calendar management, reminders, and email workflows.

### 3.7. Scheduler & Background Workers (`src/poiesis/scheduler`)
- **Poiesis Scheduler:** Built on `APScheduler` for cron-based and interval-based scheduling.
- **Proactive Event Generation:** Fires reminders and routines through the internal `EventBus` to initiate proactive voice turns.

### 3.8. Skin & Persona Engine (`src/poiesis/skins`)
- Dynamically loads persona configuration (prompt modifiers, voice IDs, speaking styles, behavioral guidelines) from YAML skins without code modification.

---

## 4. Backend Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    participant AudioIn as AudioCapture & Silero VAD
    participant STT as STT Router
    participant Classifier as Laya Fast Classifier
    participant EventBus as Core EventBus
    participant Manager as Manager Agent
    participant Organizer as Organizer Agent
    participant Policy as Policy & Tools
    participant AudioOut as TTS & AudioPlayback

    AudioIn->>STT: Chunks stream on speech boundary
    STT->>Classifier: Partial & Final Transcripts
    alt User Interruption (Barge-in)
        Classifier->>AudioOut: Flush playback queue & stop speaker
    else Normal Turn
        Classifier->>EventBus: Dispatch UserUtterance Event
        EventBus->>Manager: Ingest utterance & retrieve context
        Manager->>Organizer: Delegate actionable tasks (if any)
        Organizer->>Policy: Validate tool policy & execute
        Policy-->>Organizer: Execution result
        Organizer-->>Manager: Summarized result
        Manager->>AudioOut: Stream response chunks to TTS
        AudioOut->>AudioOut: Render PCM to speaker
    end
```

---

## 5. Architectural Quality Attributes

1. **Sub-Second Latency:** Fast-path classifiers and sentence-chunked streaming TTS minimize Time-to-First-Audio (TTFA).
2. **Local-First & Offline Resilience:** Fully operable without external internet access when using local ONNX VAD, local STT, Ollama, and local TTS.
3. **Decoupled Architecture:** Clean separation of concerns between voice I/O, event routing, reasoning (Manager), execution (Organizer), and data persistence.
4. **Deterministic Tool Execution:** Policy-guided safety barriers eliminate accidental or destructive command execution.
