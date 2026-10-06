# Poiesis V1.1 — Implementation Phases & Task Breakdown

> **Document type:** Engineering execution plan  
> **Derived from:** `PRD-v1.1-speed-accuracy-providers.md` + `Poiesis_V1.1_Architecture_Gaps_and_STT_Strategy.md`  
> **Branch:** `staging → v1.1`  
> **Author perspective:** Professional Python developer / AI agent engineering  
> **V1 baseline numbers:**  
> - Intent success: 79.34% (77/98 cases)  
> - TTFA (physical): 3625 ms  
> - 28 failures across 4 categories  

---

## Overview

V1.1 targets five improvements over the V1 baseline: **accuracy**, **Laya fast-path classification**, **multi-provider support**, **latency reduction**, and **naturalness**. This document breaks those down into 9 phases — 8 implementation + 1 final test phase — ordered from most foundational to most speculative. No phase should be started until the previous phase's acceptance criteria are verified.

```
Phase 1 → Accuracy & Schema Resilience      (fix 28 failures first)
Phase 2 → STT Measurement & Config          (establish baselines before changing STT)
Phase 3 → STT Provider Abstraction          (add Whisper, build abstraction)
Phase 4 → Laya Fast-Path Classifier         (rule-based → embeddings only if needed)
Phase 5 → Local LLM Provider               (Ollama → Qwen2.5-3B)
Phase 6 → TTS Provider Architecture        (Aura streaming, Piper local)
Phase 7 → Voice Interaction & Naturalness  (turn IDs, vocal backchannels, fillers, barge-in)
Phase 8 → Advanced Latency Tuning          (parallel queues, streaming, speculative)
Phase 9 → V1.1 Measurement & Verification  (THE test phase — real numbers)
```

---

## Phase 1 — Accuracy & Schema Resilience

**Goal:** Fix all 28 LLM evaluation failures before touching anything else.  
**Entry requirement:** 342 existing tests green on `staging`.  
**Exit criteria:** ≥ 93/98 intent success, ≥ 96% argument matching rate.

---

### Task 1.1 — Add `AliasChoices` to all 12 tool schemas

**What to do:**  
Open every tool schema in `src/poiesis/agents/organizer/tools/` and `src/poiesis/agents/manager/tools/`. For every argument that has multiple valid surface forms (e.g. `start_at` / `start_time`, `to` / `recipient`, `delay` / `delay_minutes`, `name` / `title`), add `AliasChoices` using Pydantic v2.

```python
from pydantic import Field, AliasChoices

class ScheduleEventArgs(BaseModel):
    start_time: str = Field(
        ...,
        validation_alias=AliasChoices("start_time", "start_at", "time", "at")
    )
    title: str = Field(
        ...,
        validation_alias=AliasChoices("title", "name", "event", "subject")
    )
```

Affected tools (from the 14 Cat-A failures):
- `schedule_event`: `start_time`, `title`, `duration`
- `send_email`: `recipient` / `to`, `subject` / `title`
- `set_reminder`: `delay_minutes` / `delay`, `message` / `content`
- `play_music`: `query` / `song` / `track`
- All other Organizer tools — audit every field.

**Why:**  
The LLM returns slightly different field names depending on how the user phrases the request. Without AliasChoices, Pydantic rejects the args silently and the tool call fails. 14 of 28 failures are purely this. It's a 30-minute fix with a massive impact.

**Implementation detail:**  
After adding aliases, run the schema serialisation unit tests (`tests/tools/`) to confirm that `model.model_validate({...})` still works for all existing field names. Add test cases for the alias variants.

---

### Task 1.2 — Add explicit routing rules to system prompts

**What to do:**  
Edit the system prompts for Kairo (Manager) and Kooki (Organizer). Add a hard routing section that tells the LLM exactly which intent category belongs to which agent.

In Kairo's system prompt, add:

```
## Routing Rules
- ALWAYS delegate to Kooki for: calendar, email, reminders, tasks, notes, alarms, routines, timers, music playback, messaging
- Handle ONLY in Kairo: direct user questions, clarifications, system-level responses, multi-step coordination
- NEVER handle calendar/email/reminder intents directly. ALWAYS call delegate_to_organizer()
```

In Kooki's system prompt, add:

```
## Tool Selection Rules
- When user says "read email" or asks what emails they have: use search_email (not read_email) unless a specific email ID is provided
- "I finished the task" / "mark it done" → ALWAYS call complete_task()
- Routines are handled here, not by Kairo
```

**Why:**  
6 Cat-B failures are routines going to Kairo instead of Kooki. 4 Cat-C failures are `read_email` being called for queries that should use `search_email`. 4 Cat-D failures are implicit action statements not triggering tool calls. These are all system prompt ambiguities — the LLM is making reasonable guesses given vague instructions.

**Implementation detail:**  
Routing rules must be positioned at the top of the system prompt, before any persona or personality text. LLMs anchor on early context. Test each routing category with at least 3 edge-case phrasings in the 98-case harness before closing this task.

---

### Task 1.3 — Email tool disambiguation logic

**What to do:**  
Add a pre-processing rule in the Organizer's tool selection context:

- If the user says "what emails do I have", "any emails from X", "check my inbox" → force `search_email`
- If the user says "read email #5", "open the email from John", "read that email" with a specific reference → use `read_email`
- Add few-shot examples to Kooki's system prompt demonstrating these two cases explicitly

**Why:**  
Without examples, the LLM conflates "read my email" (query intent) with `read_email` (specific-ID retrieval tool). These are semantically close but functionally different. A few-shot example resolves 4 Cat-C failures.

---

### Task 1.4 — Implicit action recognition in prompt

**What to do:**  
Add a section to Kooki's prompt covering implicit completion phrases:

```
## Implicit Actions
- "I finished it" / "done" / "I completed the task" → call complete_task() for the most recently discussed task
- "Never mind" / "forget it" → call cancel_reminder() or acknowledge with no tool call
- "Actually, move it to tomorrow" → call reschedule_event(), do not ask for confirmation
```

**Why:**  
4 Cat-D failures are the agent doing nothing when the user gives an implicit completion signal. The fix is explicit prompt instructions — not a model change.

---

### Task 1.5 — Re-run 98-case harness and update dashboard

**What to do:**  
After Tasks 1.1–1.4, run:
```bash
python tests/harness/run_benchmark.py --suite full
python scripts/generate_dashboard.py
```

Capture the new success rate. Target: ≥ 93/98.  
Commit the updated harness report JSON to `tests/harness/reports/`.

**Why:**  
We need a verified number, not an estimate. The dashboard makes regression visible across future commits.

---

## Phase 2 — STT Measurement & Configuration

**Goal:** Establish a real WER/CER baseline before making any STT changes. You cannot improve what you haven't measured.  
**Entry requirement:** Phase 1 complete (≥ 93/98 intent success).  
**Exit criteria:** STT benchmark report generated with WER, CER, false endpoint rate, and correct endpointing ms value identified.

---

### Task 2.1 — Build STT utterance dataset (100+ items)

**What to do:**  
Create `tests/stt_harness/utterances/` directory. Collect or record 100+ audio clips in WAV format (16kHz, mono) covering:
- Short commands: "Set a timer for 5 minutes"
- Medium sentences: "Schedule a meeting with Sarah tomorrow at 3pm"
- Long compound requests: "Send an email to John about the report and remind me to follow up in 2 days"
- Noisy variants (background noise, mic movement)
- Edge cases: numbers, proper nouns, email addresses

Store ground-truth transcripts in `tests/stt_harness/utterances/manifest.json`:
```json
[
  {"id": "ut001", "file": "ut001.wav", "transcript": "Set a timer for five minutes", "category": "short_command"},
  ...
]
```

**Why:**  
Right now we have zero STT measurement infrastructure. Every decision about endpointing, model choice, and local vs cloud is opinion-based. The dataset gives us a fixed ground truth to measure against.

---

### Task 2.2 — Build STT benchmark runner with WER/CER metrics

**What to do:**  
Create `tests/stt_harness/run_stt_benchmark.py`. It should:
1. Load the utterance manifest
2. Send each file through the STT provider (Deepgram first)
3. Compare the returned transcript against ground truth
4. Calculate WER (Word Error Rate) and CER (Character Error Rate) using `jiwer`
5. Report per-category breakdown and overall numbers

```bash
pip install jiwer
```

```python
from jiwer import wer, cer

def score(reference: str, hypothesis: str) -> dict:
    return {
        "wer": wer(reference.lower(), hypothesis.lower()),
        "cer": cer(reference.lower(), hypothesis.lower()),
    }
```

Output: `tests/stt_harness/reports/stt_benchmark_YYYYMMDD_HHMMSS.json`

**Why:**  
WER and CER are the standard STT quality metrics. We need them in report form so we can compare: Deepgram Nova vs Deepgram Flux vs Whisper turbo. Without this, we can't know if adding Whisper actually improved anything.

---

### Task 2.3 — Fix `keywords` → `keyterm` in Deepgram provider

**What to do:**  
Open `src/poiesis/voice/stt/deepgram.py`. Find the WebSocket URL construction. Replace:
```python
# OLD (deprecated for Nova-3)
params["keywords"] = ",".join(keywords)

# NEW
params["keyterm"] = ",".join(keyterms)
```

Update the connection logic to pass user-specific vocabulary terms (contact names, app names) as `keyterm` values.

**Why:**  
Deepgram deprecated `keywords` for Nova-3. Using the deprecated param may silently degrade transcription accuracy for proper nouns and contact names — exactly the words that matter for task execution.

---

### Task 2.4 — Empirically benchmark endpointing configurations

**What to do:**  
Run the STT benchmark with three endpointing configs: 200ms, 300ms, 400ms. Measure:
- False endpoint rate (utterance cut off before user finished)
- True endpoint latency (time from last word spoken to `UtteranceEnd` event)
- WER impact (did cutting early hurt accuracy?)

Add an endpointing config parameter in `src/poiesis/config/voice.py`:
```python
class VoiceConfig(BaseSettings):
    stt_endpointing_ms: int = 300  # default, tunable
```

**Why:**  
Currently production uses 600ms VAD + 600ms Deepgram endpointing. The test loop uses 1200ms as a safety net. We don't know the real optimal value. 300ms might save 300ms per turn with no accuracy loss. We need the data.

---

### Task 2.5 — Run Deepgram Nova vs Flux comparison

**What to do:**  
Run the same 100-item STT benchmark against both `nova-3` and `nova-3-flux` (if available in the region). Record WER, CER, latency to first word, and cost estimate. Document the result in `tests/stt_harness/reports/`.

**Why:**  
Model selection is a performance lever. If Flux has lower WER for short commands at similar latency, we should switch.

---

## Phase 3 — STT Provider Abstraction

**Goal:** Create a clean provider interface so Deepgram and Whisper are swappable without pipeline changes.  
**Entry requirement:** Phase 2 complete (STT baseline measured).  
**Exit criteria:** `BaseSTTProvider` exists, Deepgram wrapped, Whisper turbo working on local GPU, STT router selecting by mode.

---

### Task 3.1 — Define `BaseSTTProvider` protocol

**What to do:**  
Create `src/poiesis/voice/stt/base.py`:

```python
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

class BaseSTTProvider(ABC):
    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def send_audio(self, chunk: bytes) -> None: ...

    @abstractmethod
    async def transcripts(self) -> AsyncIterator[str]: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def health_check(self) -> bool: ...
```

**Why:**  
Right now the pipeline is tightly coupled to Deepgram. Adding Whisper means duplicating pipeline logic. A clean abstract base means the pipeline calls `provider.send_audio()` and gets transcripts — it doesn't care if it's Deepgram or Whisper.

---

### Task 3.2 — Wrap existing Deepgram STT in the provider interface

**What to do:**  
Refactor `src/poiesis/voice/stt/deepgram.py` so `DeepgramSTTProvider` implements `BaseSTTProvider`. No behaviour changes — this is pure structural refactoring.  
Update imports in `src/poiesis/voice/pipeline.py` to use the abstracted interface.

**Why:**  
Wrapping the existing provider before adding Whisper means the refactoring is verifiable: run all existing pipeline tests, confirm green. Then add Whisper separately. Don't do both at once.

---

### Task 3.3 — Implement `WhisperSTTProvider` using `faster-whisper`

**What to do:**  
Create `src/poiesis/voice/stt/whisper.py`. Use `faster-whisper` for GPU-accelerated local transcription (RTX 4050, 6GB VRAM).

```bash
pip install faster-whisper
```

```python
from faster_whisper import WhisperModel

class WhisperSTTProvider(BaseSTTProvider):
    def __init__(self, model_size: str = "turbo", device: str = "cuda"):
        self.model = WhisperModel(model_size, device=device, compute_type="float16")

    async def transcribe_chunk(self, audio: bytes) -> str:
        # Buffer audio → transcribe on silence boundary
        ...
```

Use VAD output from the existing Silero VAD (`src/poiesis/voice/vad/silero.py`) to determine when to run inference — don't run it on every chunk.

**Why:**  
Whisper turbo on a local GPU eliminates Cloudflare STT latency and works offline. For privacy mode, it's the only viable STT option. The RTX 4050 can run `whisper-turbo` at real-time factor ~3x, which means transcription lag ≈ 200–400ms.

---

### Task 3.4 — Build STT router

**What to do:**  
Create `src/poiesis/voice/stt/router.py`:

```python
class STTRouter:
    def __init__(self, mode: Literal["cloud", "local", "auto"]):
        self.mode = mode

    def get_provider(self) -> BaseSTTProvider:
        if self.mode == "cloud":
            return DeepgramSTTProvider()
        if self.mode == "local":
            return WhisperSTTProvider()
        if self.mode == "auto":
            # Try cloud, fallback to local on failure
            return CloudWithFallback(DeepgramSTTProvider(), WhisperSTTProvider())
```

**Why:**  
The router lets the user switch between cloud (lower latency on good connection), local (privacy, offline), or auto (best effort) without changing pipeline code.

---

### Task 3.5 — Run STT benchmark again with Whisper turbo

**What to do:**  
Run the 100-item STT benchmark from Phase 2 against `WhisperSTTProvider`. Record WER, CER, latency. Compare against Deepgram results.

**Why:**  
We need the real numbers to know which provider wins and under what conditions. The comparison table goes into the Phase 9 dashboard.

---

## Phase 4 — Laya Fast-Path Classifier

**Goal:** Add a lightweight local classifier that routes common intents before hitting the LLM.  
**Entry requirement:** Phase 3 complete (STT abstraction stable).  
**Exit criteria:** Laya classifying ≥ 4 intent classes with < 40ms latency, connected to pipeline.

---

### Task 4.1 — Define Laya intent taxonomy

**What to do:**  
Create `src/poiesis/classifier/taxonomy.py` defining the intent classes:

```python
from enum import Enum

class LayaIntent(Enum):
    SYSTEM_CONTROL  = "system_control"   # "turn off", "stop", "pause", "volume"
    ORGANIZER       = "organizer"        # "schedule", "email", "remind", "task"
    MEMORY          = "memory"           # "remember that", "what did I say about"
    GENERAL         = "general"          # everything else → goes to LLM
```

**Why:**  
The taxonomy must be stable before building the classifier. These 4 classes cover ~70% of real usage. GENERAL is the safe fallback — Laya never blocks an LLM call, it just potentially fast-tracks a confident classification.

---

### Task 4.2 — Build rule-based baseline classifier

**What to do:**  
Create `src/poiesis/classifier/laya.py` starting with a pure rule-based implementation:

```python
SYSTEM_CONTROL_KEYWORDS = {"stop", "pause", "volume", "mute", "quit", "cancel"}
ORGANIZER_KEYWORDS = {"schedule", "meeting", "email", "remind", "task", "alarm", "timer", "note", "message"}
MEMORY_KEYWORDS = {"remember", "recall", "what did i say", "earlier you said"}

class LayaClassifier:
    def classify(self, text: str) -> tuple[LayaIntent, float]:
        words = set(text.lower().split())
        if words & SYSTEM_CONTROL_KEYWORDS:
            return LayaIntent.SYSTEM_CONTROL, 0.95
        if words & ORGANIZER_KEYWORDS:
            return LayaIntent.ORGANIZER, 0.85
        if words & MEMORY_KEYWORDS:
            return LayaIntent.MEMORY, 0.90
        return LayaIntent.GENERAL, 1.0  # always confident on fallback
```

**Why:**  
Start with rules, not embeddings. Rules are deterministic, require zero GPU, run in < 1ms, and are debuggable. Add embeddings only if rule accuracy is insufficient (< 85% on evaluation set). Don't prematurely add ML complexity.

---

### Task 4.3 — Benchmark rule-based Laya accuracy

**What to do:**  
Create `tests/classifier/test_laya_accuracy.py`. Build a 100-item classification dataset manually (utterances + expected class). Run Laya against it. Record accuracy per class and overall. Target: ≥ 85% overall.

**Why:**  
If rules hit 85%, we're done — no embeddings needed. If not, Task 4.4 adds sentence embeddings. Never add complexity before measuring whether it's needed.

---

### Task 4.4 — Add sentence-embedding classifier (if rules < 85%)

**What to do:**  
Only if Task 4.3 shows < 85%:

```bash
pip install sentence-transformers
```

Use `all-MiniLM-L6-v2` (22MB, CPU-fast):

```python
from sentence_transformers import SentenceTransformer
import numpy as np

class LayaEmbeddingClassifier:
    def __init__(self):
        self.model = SentenceTransformer("all-MiniLM-L6-v2")
        self.prototypes = self._load_prototypes()  # one embedding per class
```

Classify by cosine similarity to class prototype embeddings. Target: < 40ms on CPU.

**Why:**  
MiniLM-L6-v2 is 22MB and runs < 20ms on CPU. It handles paraphrase variance that keyword matching misses. But it's overkill if rules are sufficient.

---

### Task 4.5 — Integrate Laya into voice pipeline

**What to do:**  
In `src/poiesis/voice/pipeline.py`, after STT produces a transcript, run Laya classification:

```python
intent, confidence = laya.classify(transcript)

if intent == LayaIntent.SYSTEM_CONTROL and confidence > 0.9:
    await self._handle_system_control(transcript)
elif intent == LayaIntent.ORGANIZER and confidence > 0.8:
    await self.organizer_agent.run(transcript)  # skip Kairo routing
else:
    await self.manager_agent.run(transcript)  # full LLM path
```

**Why:**  
For high-confidence system control commands (stop, volume, mute), we skip the LLM entirely — saving 2–3 seconds. For Organizer-class intents, we route directly, saving the Manager ↔ Organizer delegation round-trip.

---

## Phase 5 — Local LLM Provider

**Goal:** Replace Cloudflare with a local Ollama-backed LLM for low-latency, offline, private inference.  
**Entry requirement:** Phase 4 complete (Laya integrated).  
**Exit criteria:** `OllamaLLMProvider` working, TTFT < 180ms on RTX 4050, LLM router selecting cloud vs local.

---

### Task 5.1 — Define `BaseLLMProvider` interface

**What to do:**  
Create `src/poiesis/llm/base.py`:

```python
from abc import ABC, abstractmethod

class BaseLLMProvider(ABC):
    @abstractmethod
    async def complete(self, messages: list[dict], tools: list[dict] | None = None) -> str: ...

    @abstractmethod
    async def stream(self, messages: list[dict]) -> AsyncIterator[str]: ...

    @abstractmethod
    async def health_check(self) -> bool: ...

    @property
    @abstractmethod
    def avg_ttft_ms(self) -> float: ...
```

**Why:**  
Currently the `LocalLLMClient` is a stub and Cloudflare is the only real provider. A clean interface lets us swap providers without touching agent code.

---

### Task 5.2 — Implement `OllamaLLMProvider`

**What to do:**  
Install Ollama on the dev machine. Pull `qwen2.5:3b` and `llama3.2:3b`.

Create `src/poiesis/llm/ollama.py`:

```python
import httpx

class OllamaLLMProvider(BaseLLMProvider):
    BASE_URL = "http://localhost:11434"

    async def complete(self, messages, tools=None):
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.BASE_URL}/api/chat",
                json={"model": self.model, "messages": messages, "stream": False},
                timeout=30.0
            )
            return response.json()["message"]["content"]
```

Implement streaming via `/api/chat` with `stream: true` and async line iteration.

**Why:**  
Cloudflare TTFT was 3235ms in V1 — the dominant latency factor. Ollama on a local GPU targets < 180ms TTFT for a 3B parameter model. That's an 18x reduction in LLM latency.

---

### Task 5.3 — Benchmark Qwen2.5-3B vs Llama3.2-3B

**What to do:**  
Create `tests/llm_harness/run_llm_benchmark.py`. Run the 98-case intent suite against both local models. Measure:
- TTFT (time to first token)
- Intent success rate (must be ≥ 88% to be usable)
- Tool call accuracy (argument matching rate)

Record results in `tests/llm_harness/reports/`.

**Why:**  
Not all 3B models handle tool calling equally well. Qwen2.5-3B was specifically trained on function-calling tasks. We need the real numbers before committing to a model.

---

### Task 5.4 — Build LLM router with health-based fallback

**What to do:**  
Create `src/poiesis/llm/router.py`:

```python
class LLMRouter:
    async def get_provider(self) -> BaseLLMProvider:
        if self.mode == "local":
            return self.local
        if self.mode == "cloud":
            return self.cloud
        # auto: try local, fallback to cloud
        if await self.local.health_check():
            return self.local
        return self.cloud
```

Track rolling average TTFT per provider. In auto mode, add a latency-aware switch: if local TTFT > 500ms for 3 consecutive turns, switch to cloud.

**Why:**  
The local model can be unavailable (Ollama not running, GPU OOM). The router must degrade gracefully to cloud, not crash the pipeline.

---

### Task 5.5 — Wrap Cloudflare provider in `BaseLLMProvider`

**What to do:**  
Refactor `src/poiesis/llm/cloudflare.py` to implement `BaseLLMProvider`. No behaviour change. Run existing tests to confirm.

**Why:**  
Same reason as STT abstraction — refactor existing provider before adding new ones, then verify with tests.

---

## Phase 6 — TTS Provider Architecture

**Goal:** Add Deepgram Aura streaming TTS and Piper local TTS. Build a TTS router.  
**Entry requirement:** Phase 5 complete (LLM router stable).  
**Exit criteria:** Three TTS providers working, TTS router selecting by mode, TTFA < 150ms for streaming TTS.

---

### Task 6.1 — Define `BaseTTSProvider` interface

**What to do:**  
Create `src/poiesis/voice/tts/base.py`:

```python
class BaseTTSProvider(ABC):
    @abstractmethod
    async def synthesize(self, text: str) -> AsyncIterator[bytes]: ...

    @abstractmethod
    async def health_check(self) -> bool: ...
```

`synthesize` must be a streaming async generator — yields audio chunks as they are produced. First chunk arriving is the TTFA measurement point.

**Why:**  
EdgeTTS (existing) generates the entire audio before playing. For naturalness, we need the first audio chunk in < 150ms so playback starts before synthesis is complete.

---

### Task 6.2 — Implement `DeepgramAuraTTSProvider` (WebSocket streaming)

**What to do:**  
Create `src/poiesis/voice/tts/deepgram_aura.py`. Use Deepgram's WebSocket TTS API:

```python
class DeepgramAuraTTSProvider(BaseTTSProvider):
    ENDPOINT = "wss://api.deepgram.com/v1/speak?model=aura-asteria-en&encoding=linear16&sample_rate=24000"

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        async with websockets.connect(self.ENDPOINT, ...) as ws:
            await ws.send(json.dumps({"type": "Speak", "text": text}))
            await ws.send(json.dumps({"type": "Flush"}))
            async for message in ws:
                if isinstance(message, bytes):
                    yield message
```

**Why:**  
WebSocket TTS starts returning audio in ~80–120ms (first chunk), vs EdgeTTS full-synthesis which takes 800–1200ms before playback starts. This alone drops perceived TTS latency by ~700ms.

---

### Task 6.3 — Implement `PiperTTSProvider` (local)

**What to do:**  
Install Piper TTS binary and a voice model (e.g., `en_US-amy-medium`):

```bash
pip install piper-tts
```

Create `src/poiesis/voice/tts/piper.py`:

```python
class PiperTTSProvider(BaseTTSProvider):
    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        proc = await asyncio.create_subprocess_exec(
            "piper", "--model", self.model_path, "--output-raw",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate(text.encode())
        yield stdout  # raw PCM
```

**Why:**  
Piper is fully local, runs on CPU, and has < 100ms synthesis latency for short phrases on modern hardware. It's required for privacy mode and offline operation. It's not as natural as Aura but it's sufficient.

---

### Task 6.4 — Implement TTS router

**What to do:**  
Create `src/poiesis/voice/tts/router.py`. Route by mode (`cloud`, `local`, `auto`). In auto mode, use Aura if available, fall back to EdgeTTS (existing) or Piper.

**Why:**  
The pipeline should not care which TTS provider is active. Routing is centralized, testable, and fallback-safe.

---

### Task 6.5 — Measure TTFA for each TTS provider

**What to do:**  
Create `tests/tts_harness/run_tts_benchmark.py`. Test 20 sentences of varying length (short: 5 words, medium: 15 words, long: 40 words). Record:
- Time to first audio chunk (TTFA)
- Total synthesis duration
- Naturalness (subjective rating 1–5)

Compare: EdgeTTS vs Deepgram Aura vs Piper.

**Why:**  
We need the real numbers. TTFA is user-perceived latency — the moment the agent "starts speaking." This directly impacts conversational naturalness.

---

## Phase 7 — Voice Interaction & Naturalness

**Goal:** Make the conversational loop feel natural. Add turn IDs, human vocal backchannels (no robotic chimes or blips), contextual fillers, barge-in improvements, and PTT.  
**Entry requirement:** Phase 6 complete (all providers working).  
**Exit criteria:** Turn cancellation working, human vocal backchannel triggering within 100ms when needed, filler triggering on tool delay > 1.5s.

---

### Task 7.1 — Implement turn ID + cancellation manager

**What to do:**  
Add `turn_id: str` to every pipeline event. Create `TurnCancellationManager` in `src/poiesis/voice/turn.py`:

```python
import uuid

class TurnCancellationManager:
    def __init__(self):
        self._current_turn_id: str | None = None
        self._tokens: dict[str, asyncio.Event] = {}

    def new_turn(self) -> str:
        turn_id = str(uuid.uuid4())
        self._current_turn_id = turn_id
        self._tokens[turn_id] = asyncio.Event()
        return turn_id

    def cancel_turn(self, turn_id: str):
        if turn_id in self._tokens:
            self._tokens[turn_id].set()

    def is_cancelled(self, turn_id: str) -> bool:
        return self._tokens.get(turn_id, asyncio.Event()).is_set()
```

Pass `turn_id` into the LLM call, TTS synthesis, and tool execution. On barge-in, call `cancel_turn()` and stop all three.

**Why:**  
Currently barge-in stops audio playback but may leave an LLM call or tool execution running in the background. With turn IDs, every async operation checks `is_cancelled()` and exits cleanly. This prevents stale responses playing after the user already started a new sentence.

---

### Task 7.2 — Human vocal backchannels (No artificial chimes/blips)

**What to do:**  
Create `src/poiesis/voice/backchannel.py`. **Do not use synthetic beeps, chimes, or electronic blips** (which sound like an appliance). Instead, synthesize or pre-render ultra-short, natural human vocalizations using the **exact same voice profile/timbre** as the active TTS:
- `"Mm-hmm..."`
- `"Yeah..."`
- `"Uh-huh..."`
- `"Right..."`

Store the clean pre-rendered PCM audio clips in `src/poiesis/assets/audio/backchannels/`.

When speech completes and complex reasoning or tool invocation is expected to take > 800ms, immediately play a natural backchannel in < 50ms while LLM generation begins in the background:
```python
class BackchannelManager:
    def __init__(self, audio_playback: AudioPlayback, enabled: bool = True):
        self.audio = audio_playback
        self.enabled = enabled

    async def acknowledge_turn(self):
        if not self.enabled:
            return
        clip = self.select_random_backchannel()
        await self.audio.play_raw_pcm(clip)
```

Make backchannels completely toggleable via `VoiceConfig.enable_vocal_backchannels: bool = True`.

**Why:**  
Chimes and beeps break conversational suspension of disbelief and make users feel like they are operating a microwave or smart speaker. Human conversation relies on subtle acoustic nods (*"Mm-hmm"*, *"Yeah"*) to signal listening and cognitive processing without sounding mechanical.

---

### Task 7.3 — Implement contextual filler phrases

**What to do:**  
Create `src/poiesis/voice/fillers.py`. Define per-tool filler phrases:

```python
TOOL_FILLERS = {
    "search_email": ["Let me check your emails…", "Checking your inbox…"],
    "schedule_event": ["Adding that to your calendar…", "One second…"],
    "default": ["Got it…", "On it…", "Sure…"],
}
```

In the pipeline, start a 1.5-second timer after STT endpoint. If the LLM/tool hasn't responded by 1.5s, play a random filler. Stop the filler immediately when the real response arrives.

**Why:**  
Silence > 1.5 seconds feels like the agent froze. A filler (even a generic "Got it…") maintains the conversational flow. This is especially critical for tool calls that hit external APIs.

---

### Task 7.4 — Add Push-to-Talk (PTT) hotkey mode

**What to do:**  
Add a PTT mode to `src/poiesis/voice/pipeline.py`. When enabled, VAD is bypassed. The user holds a hotkey (configurable, default: `Ctrl+Space`), audio is captured, and released on key-up.

```python
from pynput import keyboard

class PTTController:
    def on_press(self, key): self.pipeline.start_capture()
    def on_release(self, key): self.pipeline.end_capture()
```

**Why:**  
PTT eliminates false VAD triggers in noisy environments and gives the user explicit control. It's also a requirement for the privacy-focused use case where continuous microphone access is undesirable.

---

### Task 7.5 — Barge-in benchmark

**What to do:**  
Create `tests/voice_harness/test_bargein.py`. Script: agent starts playing a 10-second audio response. Measure time from user speaking to audio playback stopping. Target: < 200ms.

**Why:**  
Barge-in responsiveness is core to natural conversation. 200ms is the threshold below which interruption feels immediate. If it's > 500ms, the user feels they're fighting the agent.

---

## Phase 8 — Advanced Latency Tuning

> ⚠️ **Only start Phase 8 after Phase 7 is complete and stable. Do NOT speculate on optimizations before having real Phase 2–7 numbers.**

**Goal:** Squeeze additional latency from the pipeline using parallelism and streaming optimizations.  
**Entry requirement:** Phase 7 complete. Full test suite green.  
**Exit criteria:** End-to-end TTFA (STT → Laya → LLM → TTS first chunk) < 1200ms on local stack.

---

### Task 8.1 — Reduce STT silence window empirically

**What to do:**  
Using the Phase 2 benchmark data, select the optimal endpointing value (likely 300ms or 400ms vs current 600ms). Update `VoiceConfig.stt_endpointing_ms` and run Phase 2 benchmark again to confirm false endpoint rate < 5%.

**Why:**  
Every millisecond saved in STT endpoint detection directly reduces TTFA. But cutting it too aggressively causes clipped sentences. Use the measured data from Phase 2 to make this decision — not gut feel.

---

### Task 8.2 — Parallel TTS sentence queue

**What to do:**  
Split LLM response by sentence boundary (`.`, `!`, `?`). Start TTS synthesis on sentence 1 immediately, while sentence 2 is still being generated. Queue audio chunks and play them in order.

```python
async def stream_response_with_tts(self, token_stream):
    sentence_buffer = ""
    async for token in token_stream:
        sentence_buffer += token
        if sentence_buffer.endswith((".", "!", "?")):
            asyncio.create_task(self._synthesize_and_queue(sentence_buffer))
            sentence_buffer = ""
```

**Why:**  
With streaming LLM + streaming TTS, the user hears the first sentence before the LLM has finished generating the second. This reduces perceived response time by the length of the first sentence synthesis time (often 200–400ms).

---

### Task 8.3 — Measure and document TTFA ladder

**What to do:**  
Run a physical voice session with timing instrumentation at each stage:
1. VAD triggers → STT endpoint: Δ ms
2. STT endpoint → Laya classification: Δ ms
3. Laya → LLM first token: Δ ms
4. LLM first token → TTS first chunk: Δ ms
5. TTS first chunk → audio starts playing: Δ ms

Total = TTFA. Compare against V1 baseline (3625ms). Target: < 1200ms local stack.

**Why:**  
Without per-stage timing, we can't know where to optimize next. The ladder gives us a surgical view of where time is spent.

---

### Task 8.4 — Speculative STT-to-Laya pre-routing (read-only queries only)

**What to do:**  
For read-only operations (search_email, get_schedule, get_tasks) only: start the LLM call as soon as Laya classification returns with high confidence (> 0.92), before STT UtteranceEnd fires. If the STT transcript changes after the LLM call starts, cancel and retry.

**Why:**  
For highly predictable queries, we can overlap STT finalization with LLM start. The risk is low for read-only tools (wrong args = retry, no side effect). Never do this for write operations.

---

## Phase 9 — V1.1 Measurement & Verification (Test Phase)

**Goal:** Produce a complete, reproducible set of V1.1 numbers. These numbers go into the dashboard and serve as the V1.1 baseline for future development.

**This is not an exploratory phase. Every test here has a pass/fail criterion.**

---

### Test 9.1 — Intent Benchmark (98 cases)

**Command:**
```bash
python tests/harness/run_benchmark.py --suite full --report v1.1
```

**Metrics to record:**
- Total success rate (target: ≥ 93/98)
- Success rate by category (SYSTEM_CONTROL, ORGANIZER, MEMORY, GENERAL)
- Argument matching rate (target: ≥ 96%)
- Failure list (which 5 or fewer cases still fail and why)

**Pass criterion:** ≥ 93/98 intent success, ≥ 96% argument matching.

---

### Test 9.2 — STT Benchmark (100+ utterances)

**Command:**
```bash
python tests/stt_harness/run_stt_benchmark.py --providers deepgram,whisper
```

**Metrics to record:**
| Provider | WER | CER | Latency (p50) | Latency (p95) |
|---|---|---|---|---|
| Deepgram Nova-3 | — | — | — | — |
| Deepgram Nova-3 (keyterm) | — | — | — | — |
| Whisper turbo (local) | — | — | — | — |

**Pass criterion:** At least one provider achieves WER < 8% on the test set.

---

### Test 9.3 — Laya Classification Benchmark (100 utterances)

**Command:**
```bash
python tests/classifier/run_laya_benchmark.py
```

**Metrics to record:**
| Class | Precision | Recall | F1 | Latency (avg ms) |
|---|---|---|---|---|
| SYSTEM_CONTROL | — | — | — | — |
| ORGANIZER | — | — | — | — |
| MEMORY | — | — | — | — |
| GENERAL | — | — | — | — |

**Pass criterion:** Overall accuracy ≥ 85%, latency < 40ms.

---

### Test 9.4 — LLM Provider Comparison (98 cases)

**Command:**
```bash
python tests/llm_harness/run_llm_benchmark.py --providers cloudflare,qwen2.5-3b,llama3.2-3b
```

**Metrics to record:**
| Provider | Intent Success | Arg Match | TTFT p50 | TTFT p95 |
|---|---|---|---|---|
| Cloudflare (V1 baseline) | 79.34% | — | 3235ms | — |
| Qwen2.5-3B (local) | — | — | — | — |
| Llama3.2-3B (local) | — | — | — | — |

**Pass criterion:** Best local model achieves ≥ 88% intent success and TTFT p50 < 200ms.

---

### Test 9.5 — TTS Provider TTFA Benchmark

**Command:**
```bash
python tests/tts_harness/run_tts_benchmark.py
```

**Metrics to record:**
| Provider | Short TTFA | Medium TTFA | Long TTFA | Naturalness |
|---|---|---|---|---|
| EdgeTTS (V1 baseline) | — | — | — | — |
| Deepgram Aura (cloud) | — | — | — | — |
| Piper (local) | — | — | — | — |

**Pass criterion:** Aura TTFA < 150ms for short phrases. Piper TTFA < 200ms.

---

### Test 9.6 — Physical Voice Loop TTFA Ladder

**Command:**
```bash
python scripts/test_voice_loop.py --timed --iterations 20
```

Run 20 spoken commands through the full pipeline. Measure per-stage timing.

**Metrics to record (ms, median over 20 runs):**
| Stage | V1 (ms) | V1.1 local (ms) | V1.1 cloud (ms) |
|---|---|---|---|
| VAD → STT endpoint | — | — | — |
| STT → Laya classification | — | — | — |
| Laya → LLM first token | 3235 | — | — |
| LLM → TTS first chunk | — | — | — |
| TTS chunk → audio plays | — | — | — |
| **Total TTFA** | **3625** | **< 1200** | **< 1800** |

**Pass criterion:** Local stack TTFA < 1200ms. Cloud stack TTFA < 1800ms.

---

### Test 9.7 — Barge-in Response Time

**Command:**
```bash
python tests/voice_harness/test_bargein.py --iterations 10
```

**Metrics to record:**
- Time from user voice detected to TTS stopping (ms, p50 and p95)

**Pass criterion:** Barge-in response p50 < 200ms, p95 < 400ms.

---

### Test 9.8 — Privacy Mode Verification

**Command:**
```bash
python tests/harness/run_privacy_mode_test.py
```

Run the pipeline with all providers in local mode. Use a network traffic monitor to confirm zero outbound traffic to cloud APIs during a 5-minute session.

**Metrics to record:**
- Outbound bytes to cloud during 5-minute local session (target: 0)
- All 3 pipeline components confirmed local: STT (Whisper), LLM (Ollama), TTS (Piper)

**Pass criterion:** Zero cloud calls when privacy mode is enabled.

---

### Test 9.9 — Full Regression Suite

**Command:**
```bash
pytest tests/ -v --tb=short
```

**Pass criterion:** All existing tests pass (currently 342). Count of tests must be ≥ 342 (new tests from V1.1 phases should add to this number).

---

### Test 9.10 — Generate V1.1 Dashboard

**Command:**
```bash
python scripts/generate_dashboard.py --version v1.1
```

The dashboard must display:
- Intent success rate comparison: V1 vs V1.1
- TTFA ladder chart: V1 vs V1.1 local vs V1.1 cloud
- STT WER comparison table
- LLM TTFT comparison table
- TTS TTFA comparison table
- Laya classification accuracy table

Commit the report JSON and updated dashboard HTML:
```bash
git add tests/harness/reports/ tests/stt_harness/reports/ tests/llm_harness/reports/ tests/tts_harness/reports/
git commit -m "test(v1.1): add full V1.1 measurement report"
```

---

## Acceptance Summary

| Metric | V1 Baseline | V1.1 Target |
|---|---|---|
| Intent success rate | 79.34% (77/98) | ≥ 95% (93/98) |
| Argument matching rate | ~72% | ≥ 96% |
| Physical TTFA (cloud) | 3625ms | < 1800ms |
| Physical TTFA (local) | N/A | < 1200ms |
| Laya classification accuracy | N/A | ≥ 85% |
| Laya classification latency | N/A | < 40ms |
| Best STT WER | Unmeasured | < 8% |
| Local LLM TTFT (p50) | N/A (no local LLM) | < 200ms |
| TTS first chunk (streaming) | ~900ms (EdgeTTS) | < 150ms (Aura) |
| Barge-in response time (p50) | Unmeasured | < 200ms |
| Test suite size | 342 | ≥ 342 + new |
| Privacy mode (zero cloud) | Not implemented | Verified |

---

## File Structure After V1.1

```
src/poiesis/
├── classifier/
│   ├── taxonomy.py          # NEW: LayaIntent enum
│   └── laya.py              # NEW: LayaClassifier
├── llm/
│   ├── base.py              # NEW: BaseLLMProvider
│   ├── cloudflare.py        # REFACTORED: implements BaseLLMProvider
│   ├── ollama.py            # NEW: OllamaLLMProvider
│   └── router.py            # NEW: LLMRouter
├── voice/
│   ├── stt/
│   │   ├── base.py          # NEW: BaseSTTProvider
│   │   ├── deepgram.py      # REFACTORED: keyterm fix, implements BaseSTTProvider
│   │   ├── whisper.py       # NEW: WhisperSTTProvider
│   │   └── router.py        # NEW: STTRouter
│   ├── tts/
│   │   ├── base.py          # NEW: BaseTTSProvider
│   │   ├── edge.py          # REFACTORED: EdgeTTSProvider (existing)
│   │   ├── deepgram_aura.py # NEW: DeepgramAuraTTSProvider
│   │   ├── piper.py         # NEW: PiperTTSProvider
│   │   └── router.py        # NEW: TTSRouter
│   ├── backchannel.py       # NEW: natural human vocal backchannels
│   ├── fillers.py           # NEW: contextual filler phrases
│   └── turn.py              # NEW: TurnCancellationManager
├── config/
│   └── voice.py             # UPDATED: stt_endpointing_ms, provider mode
tests/
├── stt_harness/             # NEW: STT WER/CER benchmark
├── llm_harness/             # NEW: LLM TTFT + accuracy benchmark
├── tts_harness/             # NEW: TTS TTFA benchmark
├── classifier/              # NEW: Laya accuracy benchmark
└── voice_harness/           # NEW: barge-in, TTFA ladder tests
```

---

*This document is the authoritative implementation plan for Poiesis V1.1. Do not skip phases. Do not implement Phase N+1 until Phase N's acceptance criteria are verified with real numbers.*
