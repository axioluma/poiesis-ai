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

## Phase 2 — STT Measurement & Candidate Evaluation

**Goal:** Establish a real performance, accuracy, and resource baseline across **all STT candidates** before committing to a provider. This is a product, not a prototype — we pick the winner from data, not assumptions.  
**Entry requirement:** Phase 1 complete (≥ 93/98 intent success).  
**Exit criteria:** Full comparison report generated for all 5 STT candidates: WER, CER, inference latency, peak VRAM/RAM, emotion detection capability — winner selected.

> **Design Principle:** Models are loaded and evaluated **sequentially, one at a time**. The benchmark runner unloads each model and clears CUDA cache before loading the next. Your laptop never holds more than one model in memory at once.

---

### Task 2.1 — Build STT utterance dataset (100+ items)

**What to do:**  
Create `tests/stt_harness/utterances/` directory. Collect or record 100+ audio clips in WAV format (16kHz, mono) covering:
- **Short commands:** "Set a timer for 5 minutes", "Mute the volume"
- **Medium sentences:** "Schedule a meeting with Sarah tomorrow at 3pm"
- **Long compound requests:** "Send an email to John about the report and remind me to follow up in 2 days"
- **Noisy variants:** background noise, mic movement, keyboard clicks
- **Edge cases:** numbers, proper nouns, email addresses, accented speech
- **Emotionally toned clips:** calm, frustrated, excited, rushed — to test emotion detection

Store ground-truth transcripts in `tests/stt_harness/utterances/manifest.json`:
```json
[
  {
    "id": "ut001",
    "file": "ut001.wav",
    "transcript": "Set a timer for five minutes",
    "category": "short_command",
    "emotion_ground_truth": "neutral"
  },
  {
    "id": "ut045",
    "file": "ut045.wav",
    "transcript": "I already told you to cancel that meeting",
    "category": "frustrated_command",
    "emotion_ground_truth": "frustrated"
  }
]
```

**Why:**  
This is a product that many users will run on varying hardware and with varying vocal styles. We need a benchmark that covers real-world speech diversity, not just clean studio samples. The emotion ground-truth labels let us evaluate which models accurately detect user tone.

---

### Task 2.2 — Build multi-provider STT benchmark runner

**What to do:**  
Create `tests/stt_harness/run_stt_benchmark.py`. It evaluates all providers **sequentially** — one model loaded at a time — measuring 4 product metrics per provider:

```python
import torch, gc, psutil
from jiwer import wer, cer

PROVIDERS_TO_TEST = [
    "deepgram_nova3",
    "sensevoice_small",
    "moonshine_base",
    "faster_whisper_turbo",
    "cactus_whistle",
]

def clear_memory():
    """Unload current model and free GPU memory before loading the next."""
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.synchronize()

def measure_resources() -> dict:
    ram_mb = psutil.Process().memory_info().rss / 1e6
    vram_mb = torch.cuda.memory_allocated() / 1e6 if torch.cuda.is_available() else 0
    return {"ram_mb": round(ram_mb), "vram_mb": round(vram_mb)}

for provider_name in PROVIDERS_TO_TEST:
    provider = load_provider(provider_name)
    results = run_benchmark(provider, manifest)
    save_report(provider_name, results)
    clear_memory()   # ← always unload before next model
```

**Metrics recorded per provider:**
1. **Inference latency (ms):** Time from VAD silence detection to transcript string ready (p50 and p95).
2. **WER / CER:** Word and character error rate against ground-truth transcripts.
3. **System resource footprint:** Peak VRAM (MB), Peak RAM (MB), Peak CPU utilization (%).
4. **Emotion metadata:** Does the provider return emotion/prosody tags? Record F1 score against emotion ground-truth labels.

Output: `tests/stt_harness/reports/stt_benchmark_YYYYMMDD_HHMMSS.json`

**Why:**  
Poiesis runs on end-user hardware from high-end workstations to budget laptops. A model that is fast but burns 4GB of VRAM is a non-starter — it leaves zero headroom for the LLM. We need the real resource cost, not just a WER number in isolation.

---

### Task 2.3 — Benchmark Candidate 1: Deepgram Nova-3 (Cloud Streaming)

**What to do:**  
Run the full 100-item dataset through the existing `DeepgramSTTProvider` (WebSocket streaming, VAD-triggered). Record all 4 metrics. This is the **cloud baseline** — the number every local provider must beat or match on latency and accuracy to justify running locally.

Also run against `nova-3-flux` if available in the India region.

Fix `keywords` → `keyterm` before running:
```python
# OLD (deprecated for Nova-3)
params["keywords"] = ",".join(keywords)
# NEW
params["keyterm"] = ",".join(keyterms)
```

**Why:**  
Deepgram is the performance ceiling we are trying to match locally without cloud dependency. Fixing `keyterm` before benchmarking ensures accurate comparison numbers.

---

### Task 2.4 — Benchmark Candidate 2: SenseVoice-Small (Alibaba / Hugging Face)

**What to do:**  
```bash
pip install funasr onnxruntime
# Model: iic/SenseVoiceSmall (~250MB)
```

```python
from funasr import AutoModel

class SenseVoiceSTTProvider(BaseSTTProvider):
    """
    VAD-chunked. Non-autoregressive single forward pass.
    Runs on CPU — zero VRAM, full GPU headroom for Ollama LLM.
    Returns transcript + native emotion tag.
    """
    def __init__(self):
        self.model = AutoModel(
            model="iic/SenseVoiceSmall",
            device="cpu",
        )

    async def transcribe_chunk(self, audio_chunk: bytes) -> dict:
        result = self.model.generate(input=audio_chunk, language="en", use_itn=True)
        return {
            "transcript": result[0]["text"],
            "emotion": result[0].get("emotion", "neutral"),
            # Returns: happy | sad | angry | surprised | neutral
        }
```

Benchmark on all 100 samples. Record WER, inference latency (~60–80ms on CPU), RAM footprint (0 VRAM), and emotion detection F1 against ground-truth labels.

**Why:**  
SenseVoice is the only candidate with **native built-in emotion/tone detection** (5 classes). If emotion F1 ≥ 70%, Poiesis can feed this directly into Kairo's context — enabling empathetic responses when a user sounds frustrated or rushed. Runs on CPU with ~250MB RAM. Zero GPU contention with Ollama.

---

### Task 2.5 — Benchmark Candidate 3: Moonshine (Useful Sensors / ONNX)

**What to do:**  
```bash
pip install moonshine-onnx
# Models: moonshine/tiny (~27M) or moonshine/base (~61M)
```

```python
from moonshine_onnx import MoonshineOnnxModel, load_audio

class MoonshineSTTProvider(BaseSTTProvider):
    """
    VAD-chunked. Built specifically for edge real-time voice assistants.
    No 30-second padding overhead like Whisper.
    """
    def __init__(self, model_name: str = "moonshine/base"):
        self.model = MoonshineOnnxModel(model_name=model_name)

    async def transcribe_chunk(self, audio_chunk: bytes) -> str:
        audio = load_audio(audio_chunk, sr=16000)
        tokens = self.model.generate(audio)
        return self.model.decode(tokens)
```

Benchmark on all 100 samples. Record WER, inference latency, RAM footprint.

**Why:**  
Moonshine avoids Whisper's hallucination problem on short utterances by not padding to 30 seconds. It is 5x faster than Whisper Tiny on CPU and uses ~150MB RAM. Zero VRAM. A potential winner on the speed + accuracy + resource tradeoff for a production edge deployment.

---

### Task 2.6 — Benchmark Candidate 4: Faster-Whisper Turbo (Accuracy Reference)

**What to do:**  
```bash
pip install faster-whisper
```

```python
from faster_whisper import WhisperModel

class WhisperSTTProvider(BaseSTTProvider):
    """
    VAD-chunked. CTranslate2 optimized Whisper.
    INT8 on CPU: 0 VRAM, ~1.2GB RAM.
    float16 on GPU: ~1.5GB VRAM (only if LLM is on CPU).
    """
    def __init__(self, model_size: str = "turbo"):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    async def transcribe_chunk(self, audio_chunk: bytes) -> str:
        segments, _ = self.model.transcribe(audio_chunk)
        return " ".join(seg.text for seg in segments)
```

Benchmark both CPU-INT8 and GPU-float16 configs separately. Record their distinct resource and latency profiles.

**Why:**  
Faster-Whisper is the **WER accuracy ceiling** for offline STT. This number tells us the maximum accuracy available locally and is the reference point for evaluating whether faster/lighter models (Moonshine, SenseVoice, Cactus) lose too much accuracy to be viable.

---

### Task 2.7 — Benchmark Candidate 5: Cactus Whistle (Ultra-Lightweight Edge)

**What to do:**  
```bash
pip install cactus-whistle
```

```python
class CactusSTTProvider(BaseSTTProvider):
    """
    VAD-chunked. Ultra-lightweight ONNX edge model.
    Designed for devices with <512MB RAM and no GPU.
    This is the minimum hardware floor provider.
    """
    async def transcribe_chunk(self, audio_chunk: bytes) -> str:
        ...
```

Benchmark on all 100 samples. Record WER, inference latency, and system resource footprint.

**Why:**  
Poiesis must run for users on budget devices with no GPU. Cactus Whistle sets the minimum viable local STT baseline. If a user's system cannot run SenseVoice or Moonshine, Cactus is the last resort that keeps Poiesis functional without Deepgram.

---

### Task 2.8 — Generate full STT provider comparison report

**What to do:**  
After all 5 providers are benchmarked sequentially, generate a unified comparison report. The final table must include:

| Provider | WER | CER | Latency p50 | Latency p95 | Peak VRAM | Peak RAM | Emotion Detection |
|---|---|---|---|---|---|---|---|
| Deepgram Nova-3 (Cloud) | — | — | — | — | 0 MB | — | Partial |
| SenseVoice-Small (CPU) | — | — | — | — | **0 MB** | ~250 MB | **Yes (5 classes)** |
| Moonshine-Base (CPU) | — | — | — | — | **0 MB** | ~150 MB | No |
| Whisper Turbo CPU INT8 | — | — | — | — | **0 MB** | ~1.2 GB | No |
| Cactus Whistle (CPU) | — | — | — | — | **0 MB** | <100 MB | No |

**Provider role selection criteria from this data:**
- **Cloud Primary:** Deepgram Nova-3 (if online, lowest cloud latency)
- **Local Primary:** Best WER × latency × resource tradeoff (likely SenseVoice or Moonshine)
- **Emotion Provider:** SenseVoice-Small if emotion F1 ≥ 70% (feeds user tone into LLM context)
- **Edge / Minimum Hardware Fallback:** Cactus Whistle

Commit the report to `tests/stt_harness/reports/`.

**Why:**  
No guessing. No gut feel. The comparison table is the evidence base that drives the Phase 3 implementation decision entirely.

---

### Task 2.9 — Empirically benchmark Deepgram endpointing configurations

**What to do:**  
Run the STT benchmark with three endpointing configs: 200ms, 300ms, 400ms. Measure:
- False endpoint rate (utterance cut off before user finished)
- True endpoint latency (time from last word spoken to `UtteranceEnd` event)
- WER impact (did cutting early hurt accuracy?)

Add an endpointing config parameter in `src/poiesis/config/voice.py`:
```python
class VoiceConfig(BaseSettings):
    stt_endpointing_ms: int = 300  # default, tunable
    enable_vocal_backchannels: bool = True
```

**Why:**  
Currently production uses 600ms VAD + 600ms Deepgram endpointing. 300ms might save 300ms per turn with no accuracy loss. We need the measured data to make this call.


---


## Phase 3 — STT Provider Abstraction & Implementation

**Goal:** Implement all STT providers identified in Phase 2 behind a clean abstraction layer. The pipeline must not care which provider is active — same interface, different engines.  
**Entry requirement:** Phase 2 complete (winner selected from comparison report).  
**Exit criteria:** All 5 providers implemented, STT router working across 4 tiers (cloud, local-primary, emotion, edge), pipeline unchanged.

> **Key design decision from our discussion:** Deepgram does true WebSocket streaming. Local/edge models (SenseVoice, Moonshine, Whisper, Cactus) operate cleanly on **VAD-chunked audio** via Silero. We do NOT force streaming behaviour onto models not designed for it — that creates brittle wrappers and production bugs. The `BaseSTTProvider` must support both modes natively.

---

### Task 3.1 — Define `BaseSTTProvider` with dual-mode support

**What to do:**  
Create `src/poiesis/voice/stt/base.py`. The protocol must support both streaming (Deepgram) and VAD-chunked (local models) without forcing local models into a fake streaming wrapper:

```python
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from enum import Enum

class STTMode(Enum):
    STREAMING   = "streaming"   # True real-time streaming (Deepgram)
    VAD_CHUNKED = "vad_chunked" # Audio chunk sent after VAD silence (local models)

@dataclass
class STTResult:
    transcript: str
    confidence: float = 1.0
    emotion: str | None = None      # "neutral" | "happy" | "sad" | "angry" | "surprised"
    emotion_confidence: float | None = None
    latency_ms: float | None = None

class BaseSTTProvider(ABC):
    mode: STTMode  # Must be declared by each provider

    # --- Streaming mode (Deepgram) ---
    async def connect(self) -> None: ...
    async def send_audio(self, chunk: bytes) -> None: ...
    async def transcripts(self) -> AsyncIterator[STTResult]: ...
    async def disconnect(self) -> None: ...

    # --- VAD-chunked mode (local models) ---
    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult: ...

    # --- Universal ---
    @abstractmethod
    async def health_check(self) -> bool: ...

    @property
    @abstractmethod
    def resource_footprint(self) -> dict: ...
    # Returns: {"vram_mb": 0, "ram_mb": 250, "runs_on": "cpu"}
```

The `STTResult` dataclass is the unified output format. The pipeline always receives an `STTResult` — it never inspects provider internals.

**Why:**  
This dual-mode design is pragmatic. Forcing VAD-chunked models to fake streaming (sending one word at a time) creates hallucination artifacts, broken sentence context, and unreliable transcripts. Respecting each model's natural operating mode gives us the best quality from each provider.

---

### Task 3.2 — Wrap existing Deepgram in `BaseSTTProvider`

**What to do:**  
Refactor `src/poiesis/voice/stt/deepgram.py` to implement `BaseSTTProvider` with `mode = STTMode.STREAMING`. Update return values to emit `STTResult` objects instead of raw strings. No behaviour change — pure structural refactoring.

Run all existing pipeline tests immediately after. Must be green before moving to next task.

**Why:**  
Refactor existing provider first, confirm green tests, then add new providers one at a time. This way any failure introduced by a new provider is immediately attributable to that specific provider.

---

### Task 3.3 — Implement `SenseVoiceSTTProvider` (Local Primary + Emotion)

**What to do:**  
Create `src/poiesis/voice/stt/sensevoice.py`. This is the top candidate for **local primary** because it has the best speed/resource/feature combination: ~70ms inference, CPU-only (0 VRAM), and native emotion tags.

```python
from funasr import AutoModel

class SenseVoiceSTTProvider(BaseSTTProvider):
    mode = STTMode.VAD_CHUNKED

    def __init__(self):
        # Loads ~250MB to RAM, 0 VRAM — GPU stays free for Ollama
        self.model = AutoModel(model="iic/SenseVoiceSmall", device="cpu")

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        result = self.model.generate(input=audio_chunk, language="en", use_itn=True)
        text = result[0]["text"]
        emotion = result[0].get("emotion", "neutral")
        return STTResult(transcript=text, emotion=emotion)

    async def health_check(self) -> bool:
        return self.model is not None

    @property
    def resource_footprint(self):
        return {"vram_mb": 0, "ram_mb": 250, "runs_on": "cpu"}
```

**Emotion-to-context pipeline:** When `STTResult.emotion` is not `"neutral"`, pass it as context to the LLM system prompt:
```python
# In pipeline.py, after transcription:
if result.emotion and result.emotion != "neutral":
    context_note = f"[User tone detected: {result.emotion}. Adapt your response accordingly.]"
    system_prompt = inject_context(system_prompt, context_note)
```

**Why:**  
SenseVoice is the only local model that returns emotion tags natively. Feeding detected user emotion into the LLM context is a feature that sets Poiesis apart from every mainstream voice assistant. If a user sounds frustrated, Kairo knows to be brief, direct, and empathetic — without the user saying "I'm frustrated."

---

### Task 3.4 — Implement `MoonshineSTTProvider` (Local Fast / Edge)

**What to do:**  
Create `src/poiesis/voice/stt/moonshine.py`:

```python
from moonshine_onnx import MoonshineOnnxModel, load_audio

class MoonshineSTTProvider(BaseSTTProvider):
    mode = STTMode.VAD_CHUNKED

    def __init__(self, model_name: str = "moonshine/base"):
        # ~150MB RAM, 0 VRAM
        self.model = MoonshineOnnxModel(model_name=model_name)

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        audio = load_audio(audio_chunk, sr=16000)
        tokens = self.model.generate(audio)
        text = self.model.decode(tokens)
        return STTResult(transcript=text)

    @property
    def resource_footprint(self):
        return {"vram_mb": 0, "ram_mb": 150, "runs_on": "cpu"}
```

**Why:**  
Moonshine is the fastest local model for voice assistants, built specifically for this use case. If Phase 2 data shows Moonshine beats SenseVoice on WER while being faster, it becomes local primary. If SenseVoice wins on accuracy or the emotion feature proves valuable, Moonshine serves as a secondary fast option or fallback.

---

### Task 3.5 — Implement `WhisperSTTProvider` (Local Accurate / GPU optional)

**What to do:**  
Create `src/poiesis/voice/stt/whisper.py`. Default to CPU INT8 (safe, no VRAM) but allow GPU float16 for users with VRAM headroom:

```python
from faster_whisper import WhisperModel

class WhisperSTTProvider(BaseSTTProvider):
    mode = STTMode.VAD_CHUNKED

    def __init__(self, model_size: str = "turbo", device: str = "cpu", compute_type: str = "int8"):
        self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
        self._device = device

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        segments, _ = self.model.transcribe(audio_chunk)
        text = " ".join(seg.text.strip() for seg in segments)
        return STTResult(transcript=text)

    @property
    def resource_footprint(self):
        if self._device == "cuda":
            return {"vram_mb": 1500, "ram_mb": 400, "runs_on": "gpu"}
        return {"vram_mb": 0, "ram_mb": 1200, "runs_on": "cpu"}
```

Use Silero VAD from `src/poiesis/voice/vad/silero.py` to trigger inference only on complete utterances.

**Why:**  
Whisper is the accuracy ceiling. If a user reports STT errors from SenseVoice or Moonshine, they can switch to Whisper (CPU INT8 mode) for maximum accuracy at the cost of higher RAM and slower latency. It is also the most reliable option for privacy mode since it is the best-tested offline STT model.

---

### Task 3.6 — Implement `CactusSTTProvider` (Edge / Minimum Hardware)

**What to do:**  
Create `src/poiesis/voice/stt/cactus.py`:

```python
class CactusSTTProvider(BaseSTTProvider):
    """
    VAD-chunked. Ultra-lightweight ONNX edge model.
    Target: runs on any device with <512MB RAM, no GPU required.
    This is the minimum hardware floor for Poiesis STT.
    """
    mode = STTMode.VAD_CHUNKED

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        # Cactus ONNX inference
        ...
        return STTResult(transcript=text)

    @property
    def resource_footprint(self):
        return {"vram_mb": 0, "ram_mb": 80, "runs_on": "cpu"}
```

**Why:**  
Not every Poiesis user will have an RTX GPU or 16GB RAM. Cactus Whistle is the safety net that makes Poiesis functional on the widest possible hardware range without requiring cloud connectivity.

---

### Task 3.7 — Build multi-tier STT router

**What to do:**  
Create `src/poiesis/voice/stt/router.py`. The router selects providers in a 4-tier hierarchy, falling back gracefully if a provider is unavailable:

```python
from typing import Literal

class STTRouter:
    """
    Tier 1 (cloud):         Deepgram Nova-3       — streaming, fastest, online only
    Tier 2 (local-primary): SenseVoice or Moonshine — VAD-chunked, CPU, 0 VRAM
    Tier 3 (local-accurate): Whisper Turbo          — VAD-chunked, highest accuracy
    Tier 4 (edge):           Cactus Whistle         — VAD-chunked, minimum RAM
    """

    def __init__(self, mode: Literal["cloud", "local", "edge", "auto"] = "auto",
                 local_primary: Literal["sensevoice", "moonshine", "whisper"] = "sensevoice"):
        self.mode = mode
        self.local_primary = local_primary

    async def get_provider(self) -> BaseSTTProvider:
        if self.mode == "cloud":
            return DeepgramSTTProvider()

        if self.mode == "local":
            return self._get_local_primary()

        if self.mode == "edge":
            return CactusSTTProvider()

        # auto: cloud → local-primary → whisper → cactus
        if await self._cloud_available():
            return DeepgramSTTProvider()
        provider = self._get_local_primary()
        if await provider.health_check():
            return provider
        return CactusSTTProvider()  # last resort, always available

    def _get_local_primary(self) -> BaseSTTProvider:
        if self.local_primary == "sensevoice":
            return SenseVoiceSTTProvider()
        if self.local_primary == "moonshine":
            return MoonshineSTTProvider()
        return WhisperSTTProvider()
```

Configure via `VoiceConfig`:
```python
class VoiceConfig(BaseSettings):
    stt_mode: Literal["cloud", "local", "edge", "auto"] = "auto"
    stt_local_primary: Literal["sensevoice", "moonshine", "whisper"] = "sensevoice"
    stt_endpointing_ms: int = 300
    enable_vocal_backchannels: bool = True
```

**Why:**  
The router is what makes Poiesis a product, not a script. Users don't configure providers manually — they set `stt_mode = "auto"` and the system does the right thing. The fallback chain ensures Poiesis never silently breaks — it degrades gracefully from cloud to local to edge.

---

### Task 3.8 — Verify all providers pass the STT benchmark

**What to do:**  
After implementing all providers, re-run:
```bash
python tests/stt_harness/run_stt_benchmark.py --providers all
```

Compare against Phase 2 benchmark results. Numbers must be within 5% — if not, debug the provider implementation. All providers must return valid `STTResult` objects on all 100 test utterances (no exceptions, no empty transcripts).

---

## Phase 4 — Laya Typed Choice Decision Engine & Fast-Path Router

**Goal:** Implement Laya using the official open-source `laya` package (`convaiinnovations/laya-typed-decisions`) on **GPU (RTX 4050)** to achieve ultra-fast (<25ms) structured routing. Laya natively uses typed decision primitives (`choice`, `noul`, `score`) in a single batched forward pass over conversational state.
**Entry requirement:** Phase 3 complete (STT abstraction stable across all providers).  
**Exit criteria:** Laya operating behind feature flag `ENABLE_LAYA_ROUTER`, running official `laya.Router` on GPU, answering batched typed questions (<30ms), executing local commands, routing directly to Kooki/Memory, enforcing strict read-only speculation, and falling back transparently to Kairo.

---

### Architectural Foundations & The 19 Invariants

1. **Feature-Flagged Deployment:** Operates behind `ENABLE_LAYA_ROUTER: bool = False` (default off until verified).
2. **Deterministic Kairo Fallback:** If disabled, confidence is low, entropy is high, or schema fails, route to Kairo.
3. **Transcript Lifecycle Stages:** Distinguish `interim` (partial), `stable` (prefix locked), and `final` (speech ended).
4. **Typed Decision Primitives:** Use official Laya primitives: `choice` for route/action and `noul` (yes/no) for safety validation.
5. **Structured Decision Schema:** Map outputs cleanly into a validated Pydantic `ClassificationDecision` with probabilities.
6. **Zero Direct Side-Effects:** Laya never executes external mutating tools directly.
7. **Policy Engine Safety Layer:** Deterministic safety policy validates execution eligibility.
8. **Direct Local System Routing:** Hardware controls (volume, mute, pause, sleep, privacy) execute without LLM.
9. **Direct Kooki Routing:** Supported organizer domains route straight to Kooki, bypassing Kairo deliberation.
10. **Direct Memory Routing:** Pure recall and semantic memory lookup route straight to memory service.
11. **Idempotent Read-Only Speculation:** Only safe, non-mutating queries can speculate before final transcript.
12. **Per-Turn Cancellable Speculation:** Track speculative tasks in a `dict[str, asyncio.Task]` tied to `turn_id`.
13. **Vocal Event Interface:** Filler and natural vocal backchannel triggers emit through an asynchronous event bus.
14. **Telemetry & Latency Tracing:** Structured metrics track inference time, decision entropy, and routing paths.
15. **Rigorous Test Matrix:** Comprehensive unit, integration, safety boundary, and fallback tests.
16. **Centralized Configuration:** All taxonomies, candidate options, and thresholds live in `config/laya.yaml`.
17. **No Hardcoded Thresholds:** Confidence and entropy cutoffs are strictly injected from configuration.
18. **Strict Mutation Guardrail:** No sending, deleting, updating, purchasing, or writing memory without policy approval.
19. **Low-Confidence Fail-Safe:** Ambiguous or sub-threshold classifications route immediately to Kairo.

---

### Task 4.1 — Define typed choice schemas and `ClassificationDecision`

**What to do:**  
Create `src/poiesis/classifier/schemas.py`:

```python
from enum import Enum
from pydantic import BaseModel, Field

class TranscriptStage(str, Enum):
    INTERIM = "interim"   # Streaming words; unstable; used only for pre-warming
    STABLE  = "stable"    # Confirmed prefix; safe for read-only speculation
    FINAL   = "final"     # Speech completed & endpointed; safe for final dispatch

class RouteChoice(str, Enum):
    LOCAL_SYSTEM   = "LOCAL_SYSTEM"   # Volume, mute, pause, resume, cancel, status
    KOOKI_ORGANIZER= "KOOKI_ORGANIZER"# Calendar, tasks, email, reminders, alarms
    MEMORY_RECALL  = "MEMORY_RECALL"  # Direct semantic recall, contextual memory query
    KAIRO_FALLBACK = "KAIRO_FALLBACK" # Complex reasoning, multi-step coordination, open chat

class IntentAction(str, Enum):
    # Local System
    SET_VOLUME      = "set_volume"
    MUTE_AUDIO      = "mute_audio"
    PAUSE_PLAYBACK  = "pause_playback"
    RESUME_PLAYBACK = "resume_playback"
    STOP_PLAYBACK   = "stop_playback"
    CANCEL_TURN     = "cancel_turn"
    SYSTEM_STATUS   = "system_status"
    # Organizer
    GET_CALENDAR    = "get_calendar"
    SEARCH_EMAIL    = "search_email"
    READ_EMAIL      = "read_email"
    CREATE_EVENT    = "create_event"
    SEND_EMAIL      = "send_email"
    CREATE_TASK     = "create_task"
    COMPLETE_TASK   = "complete_task"
    SET_TIMER       = "set_timer"
    # Memory
    MEMORY_RECALL   = "memory_recall"
    # Fallback
    GENERAL         = "general"

class FillerChoice(str, Enum):
    NONE             = "NONE"             # Sub-500ms path; immediate speech
    VOCAL_ACK        = "VOCAL_ACK"        # "Mm-hmm", "Right"
    THINKING_FILLER  = "THINKING_FILLER"  # "Looking into that...", "Checking your inbox..."

class ChoiceOptionProbability(BaseModel):
    option: str
    probability: float

class ClassificationDecision(BaseModel):
    turn_id: str
    transcript_revision: int = 0
    stage: TranscriptStage
    route: RouteChoice
    route_confidence: float
    route_distribution: list[ChoiceOptionProbability]
    action: IntentAction
    action_confidence: float
    is_safe_direct_execution: bool
    entropy: float
    filler_action: FillerChoice = FillerChoice.NONE
    speculative: bool = False
    latency_ms: float
```

**Why:**  
Route identifies *where* to dispatch, and Action identifies *what* operation is requested. Having both allows deterministic policy authorization without guessing.

---

### Task 4.2 — Configuration and policy definitions

**What to do:**  
Create `config/laya.yaml` and load it via `src/poiesis/config/laya.py`:

```yaml
laya:
  enabled: false # Controlled by ENABLE_LAYA_ROUTER env var
  model_name: "convaiinnovations/laya-typed-decisions"
  device: "cuda" # Runs on RTX 4050 (~850MB VRAM, ~15-25ms inference)
  thresholds:
    route_confidence_min: 0.85
    action_confidence_min: 0.88
    direct_execute_confidence_min: 0.92
    speculative_execution_min: 0.90
    max_decision_entropy: 0.80
  latency_budget_ms: 35.0
  policy:
    mutating_actions:
      - "send_email"
      - "create_event"
      - "delete_task"
      - "create_task"
      - "complete_task"
    allow_speculative_reads:
      - "search_email"
      - "read_email"
      - "get_calendar"
      - "system_status"
      - "memory_recall"
```

**Why:**  
Confidence thresholds, mutating action blocklists, and speculation allowlists must be configurable without altering code.

---

### Task 4.3 — Implement `OfficialLayaAdapter` using `laya.Router` on GPU

**What to do:**  
Create `src/poiesis/classifier/adapters/official.py` wrapping the official open-source `laya` package:

```bash
pip install laya
```

```python
import time
import math
from laya import Router
from src.poiesis.classifier.schemas import (
    ClassificationDecision, RouteChoice, IntentAction, FillerChoice,
    TranscriptStage, ChoiceOptionProbability
)
from src.poiesis.config.laya import LayaConfig

class OfficialLayaAdapter:
    """
    Wraps the official convaiinnovations/laya-typed-decisions model.
    Runs batched typed decision primitives (choice + noul) in a single GPU pass.
    """
    def __init__(self, config: LayaConfig):
        self.config = config
        # Load official router on GPU
        self.router = Router(model_name=config.model_name, device=config.device)

    def _build_questions(self) -> dict:
        return {
            "route": {
                "type": "choice",
                "instructions": "Which subsystem handles this voice request?",
                "criteria": {
                    "LOCAL_SYSTEM": "Hardware, audio volume, pause, resume, cancel, status.",
                    "KOOKI_ORGANIZER": "Calendar, tasks, email, reminders, alarms, timers.",
                    "MEMORY_RECALL": "Recall remembered information or user facts.",
                    "KAIRO_FALLBACK": "General conversation, reasoning, ambiguous requests."
                }
            },
            "action": {
                "type": "choice",
                "instructions": "What specific action is requested?",
                "criteria": {
                    "set_volume": "Set, raise, lower, or adjust volume percentage.",
                    "mute_audio": "Mute sound or quiet audio.",
                    "pause_playback": "Pause ongoing media.",
                    "resume_playback": "Resume playback.",
                    "cancel_turn": "Cancel the active turn or command.",
                    "system_status": "Check battery, device, or network status.",
                    "get_calendar": "Check agenda or calendar events.",
                    "search_email": "Find, check, or search emails.",
                    "create_event": "Schedule an event.",
                    "send_email": "Send or reply to an email.",
                    "create_task": "Add a task or todo item.",
                    "complete_task": "Mark a task complete or done.",
                    "set_timer": "Start a countdown timer.",
                    "memory_recall": "Search memories or prior statements.",
                    "general": "None of the specific actions above."
                }
            },
            "is_safe_direct": {
                "type": "noul", # Yes/No proposition primitive
                "instructions": "This request is completely read-only or a harmless local audio setting change with zero external side effects."
            }
        }

    async def decide(self, transcript: str, stage: TranscriptStage, turn_id: str,
                     revision: int = 0) -> ClassificationDecision:
        t0 = time.perf_counter()
        questions = self._build_questions()

        # Single batched forward pass on GPU
        results = self.router.predict(state=transcript, questions=questions)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        # Parse route choice distribution
        route_res = results["route"]
        route_probs = [
            ChoiceOptionProbability(option=opt, probability=prob)
            for opt, prob in route_res.get("distribution", {}).items()
        ]
        top_route = route_res.get("selection", "KAIRO_FALLBACK")
        route_conf = route_res.get("probability", 0.0)

        # Parse action choice
        action_res = results["action"]
        top_action = action_res.get("selection", "general")
        action_conf = action_res.get("probability", 0.0)

        # Parse noul (safety proposition)
        is_safe = results.get("is_safe_direct", {}).get("probability", 0.0) > 0.85

        # Calculate decision entropy
        entropy = -sum(p.probability * math.log(p.probability + 1e-9) for p in route_probs)

        # Select filler
        filler = FillerChoice.NONE
        if top_route == "KOOKI_ORGANIZER" and top_action in ["search_email", "get_calendar"]:
            filler = FillerChoice.THINKING_FILLER

        return ClassificationDecision(
            turn_id=turn_id,
            transcript_revision=revision,
            stage=stage,
            route=RouteChoice(top_route) if top_route in RouteChoice._value2member_map_ else RouteChoice.KAIRO_FALLBACK,
            route_confidence=route_conf,
            route_distribution=route_probs,
            action=IntentAction(top_action) if top_action in IntentAction._value2member_map_ else IntentAction.GENERAL,
            action_confidence=action_conf,
            is_safe_direct_execution=is_safe,
            entropy=entropy,
            filler_action=filler,
            speculative=(stage == TranscriptStage.STABLE),
            latency_ms=elapsed_ms
        )
```

**Why:**  
`laya.Router` running on GPU evaluates Route, Action, and Safety in one batched forward pass. No multiple calls, no fake ONNX tensor tinkering, and predictable ~15–25ms execution.

---

### Task 4.4 — Implement safety policy engine

**What to do:**  
Create `src/poiesis/classifier/policy.py`:

```python
from src.poiesis.classifier.schemas import ClassificationDecision, RouteChoice
from src.poiesis.config.laya import LayaConfig

class SafetyPolicyEngine:
    """
    Enforces Invariants #6, #7, #18, #19:
    Authorizes execution deterministically based on thresholds and policy rules.
    """
    def __init__(self, config: LayaConfig):
        self.config = config

    def can_execute_direct(self, decision: ClassificationDecision) -> bool:
        # Check thresholds
        if decision.route_confidence < self.config.thresholds.route_confidence_min:
            return False
        if decision.action_confidence < self.config.thresholds.action_confidence_min:
            return False
        if decision.entropy > self.config.thresholds.max_decision_entropy:
            return False

        # Mutating actions are strictly barred from direct execution
        if decision.action.value in self.config.policy.mutating_actions:
            return False

        # Only local system or pre-approved read actions can execute direct
        return decision.route == RouteChoice.LOCAL_SYSTEM and decision.is_safe_direct_execution

    def can_speculate(self, decision: ClassificationDecision) -> bool:
        if not decision.speculative:
            return False
        if decision.action_confidence < self.config.thresholds.speculative_execution_min:
            return False
        return decision.action.value in self.config.policy.allow_speculative_reads
```

**Why:**  
Even if Laya is confident, direct execution is gated by deterministic policy code.

---

### Task 4.5 — Fast Interrupt Detector (`interrupts.py`)

**What to do:**  
Create `src/poiesis/classifier/interrupts.py`:

```python
class FastInterruptDetector:
    """
    Zero-latency exact phrase detector for immediate turn cancellation.
    Bypasses Laya and LLM completely for instantaneous stopping.
    """
    EXACT_INTERRUPTS = {"stop", "cancel", "never mind", "shut up", "pause", "be quiet"}

    def check_interrupt(self, transcript: str) -> bool:
        clean = transcript.strip().lower().rstrip(".!,?")
        return clean in self.EXACT_INTERRUPTS
```

**Why:**  
When a user says *"Stop"* or *"Never mind"*, waiting even 20ms for a model forward pass is unnecessary. The interrupt detector halts playback immediately in <1ms.

---

### Task 4.6 — Wire Laya router into voice pipeline with per-turn speculation tracking

**What to do:**  
Update `src/poiesis/voice/pipeline.py`:

```python
class VoicePipeline:
    def __init__(self, ...):
        # Per-turn speculation task tracking (dict[turn_id, Task])
        self._speculation_tasks: dict[str, asyncio.Task] = {}
        self.interrupt_detector = FastInterruptDetector()

    async def on_transcript_update(self, transcript: str, stage: TranscriptStage, turn_id: str, revision: int = 0):
        # 1. Check instant interrupt on any stage
        if self.interrupt_detector.check_interrupt(transcript):
            await self.cancel_turn(turn_id)
            return

        # 2. Check feature flag
        if not self.config.enable_laya_router:
            if stage == TranscriptStage.FINAL:
                await self.manager_agent.run(transcript)
            return

        # 3. Laya batched decision
        decision = await self.laya_adapter.decide(transcript, stage, turn_id, revision)

        # 4. Handle STABLE stage speculation (per-turn tracked)
        if stage == TranscriptStage.STABLE and self.policy_engine.can_speculate(decision):
            # Cancel any existing speculation for this turn
            if turn_id in self._speculation_tasks:
                self._speculation_tasks[turn_id].cancel()

            self._speculation_tasks[turn_id] = asyncio.create_task(
                self._run_speculative_read(decision, transcript)
            )
            return

        # 5. Handle FINAL stage dispatch
        if stage == TranscriptStage.FINAL:
            # Clean up speculation task
            spec_task = self._speculation_tasks.pop(turn_id, None)

            # Check direct local system execution
            if self.policy_engine.can_execute_direct(decision):
                await self.local_system_handler.execute(decision.action, transcript)
                return

            # Direct Kooki routing for organizer requests
            if decision.route == RouteChoice.KOOKI_ORGANIZER and decision.route_confidence >= self.config.thresholds.route_confidence_min:
                await self.organizer_agent.run(transcript)
                return

            # Direct Memory routing
            if decision.route == RouteChoice.MEMORY_RECALL and decision.route_confidence >= self.config.thresholds.route_confidence_min:
                await self.memory_service.query(transcript)
                return

            # Standard Kairo fallback for everything else
            await self.manager_agent.run(transcript)
```

**Why:**  
Speculation is cleanly tracked per `turn_id` in a dictionary and cancelled on new revisions. Interrupts trigger in <1ms. Clean routing to Local, Kooki, Memory, or Kairo.

---

### Task 4.7 — Comprehensive test suite for Laya

**What to do:**  
Create:
- `tests/classifier/test_laya_adapter.py`: Verifies batched predictions with `OfficialLayaAdapter` and fake adapter.
- `tests/classifier/test_interrupts.py`: Verifies fast exact-phrase interrupts without false positives (e.g., *"Don't stop the music"*).
- `tests/classifier/test_safety_policy.py`: Verifies mutating actions are never directly authorized.
- `tests/classifier/test_speculation_tracking.py`: Tests `dict[str, asyncio.Task]` per-turn cancellation.
- `tests/classifier/test_fallback.py`: Confirms fallback to Kairo when `ENABLE_LAYA_ROUTER=false` or confidence is low.

**Why:**  
Full test coverage verifying all 19 invariants with zero regression on existing suites.

---



---

## Phase 5 — Multi-Provider LLM Architecture (Local Ollama & Cloudflare AI Gateway)

**Goal:** Provide a unified, model-agnostic LLM interface where users can use **Local Offline Models (Ollama)**, **BYOK (Bring Your Own Key)**, or **Cloud Subscription (Hermes-style Managed Gateway)** without writing separate client code for every model.  
**Entry requirement:** Phase 4 complete (Laya integrated).  
**Exit criteria:** Universal `OpenAICompatibleProvider` handling Local Ollama (`qwen2.5:3b`, `llama3.2:3b`) and Cloudflare AI Gateway (Claude, Gemini, Llama 3.3, OpenAI), local TTFT < 180ms on RTX 4050, tool calling normalized, and dynamic fallback operational.

---

### Key Architectural Realization: The Universal OpenAI Standard

Instead of building 5 separate custom client implementations (`claude.py`, `gemini.py`, `openai.py`, `nemotron.py`, etc.), we leverage the industry-standard **OpenAI Chat Completions wire format**:
1. **Local Engine (Ollama):** Natively serves `/v1/chat/completions`.
2. **Cloudflare AI Gateway:** Serves Claude, Gemini, OpenAI, Groq, and Mistral through a single endpoint with edge caching, retry logic, and zero custom SDK dependencies.
3. **Cloudflare Workers AI:** Serves open models (`@cf/meta/llama-3.3-70b-instruct`, `@cf/qwen/qwen2.5-7b-instruct`, DeepSeek R1) over the OpenAI wire protocol.
4. **Subscription Tier (Hermes-style):** Route requests through a managed Cloudflare AI Gateway proxy where user tokens meter usage and secure master keys.

---

### Task 5.1 — Define Universal `BaseLLMProvider` & Normalized Schemas

**What to do:**  
Create `src/poiesis/llm/base.py`:

```python
from abc import ABC, abstractmethod
from typing import AsyncIterator
from pydantic import BaseModel, Field

class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict = Field(default_factory=dict)

class LLMTokenChunk(BaseModel):
    text: str
    is_first_token: bool = False
    finish_reason: str | None = None
    ttft_ms: float | None = None

class LLMResponse(BaseModel):
    content: str
    tool_calls: list[ToolCall] = []
    ttft_ms: float = 0.0
    total_latency_ms: float = 0.0
    model: str
    provider: str

class BaseLLMProvider(ABC):
    @abstractmethod
    async def complete(self, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        """Non-streaming completion with normalized tool calling."""
        ...

    @abstractmethod
    async def stream(self, messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[LLMTokenChunk]:
        """Streaming token-by-token generation emitting TTFT timing on first chunk."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Verify endpoint connectivity and daemon liveness."""
        ...

    @property
    @abstractmethod
    def avg_ttft_ms(self) -> float: ...
```

**Why:**  
Normalizing tool calls into a single `ToolCall` schema ensures that Kooki's 12 tools work identically whether the active model is Qwen-3B, Claude 3.5 Sonnet, or Gemini Flash.

---

### Task 5.2 — Implement Universal `OpenAICompatibleProvider`

**What to do:**  
Create `src/poiesis/llm/providers/openai_compat.py`:

```python
import time
import json
import httpx
from typing import AsyncIterator
from src.poiesis.llm.base import BaseLLMProvider, LLMResponse, LLMTokenChunk, ToolCall

class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Universal workhorse provider.
    Connects to:
      - Local Ollama (http://localhost:11434/v1)
      - Cloudflare AI Gateway (https://gateway.ai.cloudflare.com/v1/{account}/{slug})
      - Cloudflare Workers AI directly
      - OpenAI, Groq, NVIDIA NIM, vLLM
    """
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.client = httpx.AsyncClient(timeout=timeout)
        self._latencies: list[float] = []

    async def complete(self, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        t0 = time.perf_counter()
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {"model": self.model, "messages": messages, "stream": False}
        if tools:
            payload["tools"] = tools

        resp = await self.client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        total_ms = (time.perf_counter() - t0) * 1000.0

        choice = data["choices"][0]["message"]
        content = choice.get("content") or ""
        tool_calls = []
        for tc in choice.get("tool_calls", []):
            tool_calls.append(ToolCall(
                id=tc["id"],
                name=tc["function"]["name"],
                arguments=json.loads(tc["function"]["arguments"])
            ))

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            total_latency_ms=total_ms,
            model=self.model,
            provider="openai_compat"
        )

    async def stream(self, messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[LLMTokenChunk]:
        t0 = time.perf_counter()
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {"model": self.model, "messages": messages, "stream": True}

        first_token = True
        async with self.client.stream("POST", f"{self.base_url}/chat/completions", headers=headers, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                chunk_data = json.loads(line[6:])
                delta = chunk_data["choices"][0].get("delta", {})
                text = delta.get("content", "")
                if text:
                    ttft = (time.perf_counter() - t0) * 1000.0 if first_token else None
                    if first_token:
                        self._latencies.append(ttft)
                    yield LLMTokenChunk(text=text, is_first_token=first_token, ttft_ms=ttft)
                    first_token = False

    async def health_check(self) -> bool:
        try:
            r = await self.client.get(f"{self.base_url}/models", headers={"Authorization": f"Bearer {self.api_key}"})
            return r.status_code == 200
        except Exception:
            return False

    @property
    def avg_ttft_ms(self) -> float:
        return sum(self._latencies[-10:]) / len(self._latencies[-10:]) if self._latencies else 0.0
```

**Why:**  
One single implementation powers 100% of our local and cloud models. Clean, async, streaming-ready, and lightweight.

---

### Task 5.3 — Centralized Multi-Tier Configuration (`config/llm.yaml`)

**What to do:**  
Create `config/llm.yaml` with support for Local (Ollama), BYOK, and Cloud Subscription modes:

```yaml
llm:
  # Active operational mode: "local" | "byok" | "cloud_subscription" | "auto"
  mode: "local"

  # Tier 1: Local Free (Zero API cost, fully private)
  local:
    provider_type: "openai_compat"
    base_url: "http://localhost:11434/v1"
    model: "qwen2.5:3b"
    api_key: "ollama"

  # Tier 2: BYOK (Bring Your Own Key via Cloudflare AI Gateway or direct APIs)
  byok:
    provider_type: "openai_compat"
    base_url: "https://gateway.ai.cloudflare.com/v1/${CLOUDFLARE_ACCOUNT_ID}/${CLOUDFLARE_GATEWAY_SLUG}/openai"
    model: "gpt-4o-mini" # or claude-3-5-sonnet, gemini-1.5-flash via CF gateway
    api_key: "${USER_API_KEY}"

  # Tier 3: Cloud Subscription (Managed Hermes-style Gateway for subscribers)
  cloud_subscription:
    provider_type: "openai_compat"
    base_url: "https://gateway.poiesis.ai/v1"
    model: "claude-3-5-sonnet"
    api_key: "${POIESIS_USER_SUBSCRIPTION_TOKEN}"

  fallback:
    enabled: true
    max_local_ttft_ms: 500.0
    fallback_to: "byok"
```

**Why:**  
Separates business models clearly. Free users run local Ollama; power users bring their own keys; subscribers use your managed Cloudflare gateway.

---

### Task 5.4 — Local Model Benchmark: Qwen2.5-3B vs Llama3.2-3B

**What to do:**  
Run `tests/llm_harness/run_llm_benchmark.py` against both models running on local Ollama:
- Measure TTFT (p50 target < 180ms on RTX 4050)
- Measure Tool Calling Accuracy on Kooki's 12 tools (argument extraction match)
- Intent verification against the 98-case harness

Select the winner as the default `llm.local.model`.

**Why:**  
Qwen2.5-3B is specifically optimized for function calling. We verify whether it matches Cloudflare's accuracy baseline before locking it in.

---

### Task 5.5 — Implement Multi-Provider Router with Graceful Degradation

**What to do:**  
Create `src/poiesis/llm/router.py`:

```python
from src.poiesis.llm.base import BaseLLMProvider
from src.poiesis.llm.providers.openai_compat import OpenAICompatibleProvider
from src.poiesis.config.llm import LLMConfig

class LLMRouter:
    def __init__(self, config: LLMConfig):
        self.config = config
        self.local = OpenAICompatibleProvider(**config.local.model_dump())
        self.byok = OpenAICompatibleProvider(**config.byok.model_dump()) if config.byok else None
        self.subscription = OpenAICompatibleProvider(**config.cloud_subscription.model_dump()) if config.cloud_subscription else None

    async def get_provider(self) -> BaseLLMProvider:
        if self.config.mode == "local":
            if await self.local.health_check():
                return self.local
            # If Ollama daemon is offline or OOM, fallback to cloud if configured
            if self.config.fallback.enabled and self.byok:
                return self.byok

        if self.config.mode == "cloud_subscription" and self.subscription:
            return self.subscription

        if self.config.mode == "byok" and self.byok:
            return self.byok

        return self.local
```

**Why:**  
Provides resilience: if a user forgets to launch Ollama or runs out of GPU memory, the assistant doesn't crash—it seamlessly routes through the cloud fallback.

---


---

## Phase 6 — Multi-Provider TTS Architecture (Local Kokoro, Cloudflare, Aura, & ChatTTS)

**Goal:** Establish a modular, low-latency TTS layer supporting **Local State-of-the-Art Models (Kokoro-82M via Hugging Face)**, **Cloud Streaming (Deepgram Aura)**, **Serverless Edge (Cloudflare Workers AI TTS)**, and **Specialized Nuance Mode (ChatTTS)** with an ultra-lightweight CPU fallback (**Piper**).  
**Entry requirement:** Phase 5 complete (LLM multi-provider router stable).  
**Exit criteria:** Kokoro-82M generating audio chunks in <50ms on RTX 4050/CPU, Deepgram Aura streaming TTFA < 120ms, ChatTTS available for conversational nuance, and TTS router switching cleanly across tiers.

---

### Architectural Foundations: The Multi-Tier Voice Engine

1. **Local Primary (Kokoro-82M):** 82M parameters, downloaded directly from Hugging Face (`hexgrad/Kokoro-82M`). Near-zero VRAM (<350MB), Real-Time Factor <0.05 on GPU, human intonation rivaling ElevenLabs, rock-solid pronunciation for dates, emails, and tasks.
2. **Local Nuance Mode (ChatTTS):** Autoregressive voice model specialized in realistic conversational pauses, laughter, and sighs. Available for users with higher VRAM (8GB+) seeking maximum human-like warmth.
3. **Cloud Streaming Primary (Deepgram Aura):** WebSocket-based streaming emitting raw linear16 audio chunks in ~80–120ms TTFA.
4. **Cloud Serverless Edge (Cloudflare Workers AI TTS):** Leverages OpenAI `/v1/audio/speech` standard over Cloudflare's serverless network for zero local overhead and edge caching.
5. **Local Edge / Battery-Saver Fallback (Piper TTS):** <50MB RAM, pure CPU generation in ~15ms.

---

### Task 6.1 — Define `BaseTTSProvider` Protocol & Streaming Audio Chunks

**What to do:**  
Create `src/poiesis/voice/tts/base.py`:

```python
from abc import ABC, abstractmethod
from typing import AsyncIterator
from pydantic import BaseModel

class AudioChunk(BaseModel):
    data: bytes              # Raw PCM or MP3 bytes
    sample_rate: int = 24000 # Standard voice sample rate
    is_first_chunk: bool = False
    ttfa_ms: float | None = None

class BaseTTSProvider(ABC):
    @abstractmethod
    async def synthesize_stream(self, text: str) -> AsyncIterator[AudioChunk]:
        """Streaming generator yielding audio chunks as they are synthesized."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Verify model readiness or connection liveness."""
        ...

    @property
    @abstractmethod
    def avg_ttfa_ms(self) -> float: ...
```

**Why:**  
The voice pipeline only plays `AudioChunk` packets. Streaming synthesis means the speaker begins playing the first audio packet while the rest of the sentence is still being rendered.

---

### Task 6.2 — Implement `KokoroTTSProvider` (Local Primary from Hugging Face)

**What to do:**  
Install Kokoro ONNX / PyTorch runner:

```bash
pip install kokoro-onnx soundfile
# Weights cached automatically from Hugging Face hub: hexgrad/Kokoro-82M
```

Create `src/poiesis/voice/tts/kokoro.py`:

```python
import time
import asyncio
from typing import AsyncIterator
from kokoro_onnx import Kokoro
from src.poiesis.voice/tts.base import BaseTTSProvider, AudioChunk

class KokoroTTSProvider(BaseTTSProvider):
    """
    Local Primary: Kokoro-82M (82M params, ~300MB download).
    Generates studio-grade voice in <50ms with <350MB RAM footprint.
    """
    def __init__(self, model_path: str = "models/kokoro-v0_19.onnx", voices_path: str = "models/voices.bin"):
        self.kokoro = Kokoro(model_path, voices_path)
        self.default_voice = "af_sarah" # natural conversational female voice
        self._latencies: list[float] = []

    async def synthesize_stream(self, text: str) -> AsyncIterator[AudioChunk]:
        t0 = time.perf_counter()
        # Non-blocking threadpool execution
        samples, sample_rate = await asyncio.to_thread(
            self.kokoro.create, text, voice=self.default_voice, speed=1.0, lang="en-us"
        )
        ttfa = (time.perf_counter() - t0) * 1000.0
        self._latencies.append(ttfa)

        raw_pcm = samples.tobytes()
        # Stream in 4KB chunks
        chunk_size = 4096
        first = True
        for i in range(0, len(raw_pcm), chunk_size):
            yield AudioChunk(
                data=raw_pcm[i:i+chunk_size],
                sample_rate=sample_rate,
                is_first_chunk=first,
                ttfa_ms=ttfa if first else None
            )
            first = False

    async def health_check(self) -> bool:
        return self.kokoro is not None

    @property
    def avg_ttfa_ms(self) -> float:
        return sum(self._latencies[-10:]) / len(self._latencies[-10:]) if self._latencies else 0.0
```

**Why:**  
Kokoro-82M provides ElevenLabs-tier naturalness completely offline, for free, with zero GPU memory contention.

---

### Task 6.3 — Implement `DeepgramAuraTTSProvider` (Cloud Streaming WebSocket)

**What to do:**  
Create `src/poiesis/voice/tts/deepgram_aura.py`:

```python
import time
import json
import websockets
from typing import AsyncIterator
from src.poiesis.voice/tts.base import BaseTTSProvider, AudioChunk

class DeepgramAuraTTSProvider(BaseTTSProvider):
    ENDPOINT = "wss://api.deepgram.com/v1/speak?model=aura-asteria-en&encoding=linear16&sample_rate=24000"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._latencies: list[float] = []

    async def synthesize_stream(self, text: str) -> AsyncIterator[AudioChunk]:
        t0 = time.perf_counter()
        headers = {"Authorization": f"Token {self.api_key}"}
        first = True

        async with websockets.connect(self.ENDPOINT, extra_headers=headers) as ws:
            await ws.send(json.dumps({"type": "Speak", "text": text}))
            await ws.send(json.dumps({"type": "Flush"}))
            async for message in ws:
                if isinstance(message, bytes):
                    ttfa = (time.perf_counter() - t0) * 1000.0 if first else None
                    if first:
                        self._latencies.append(ttfa)
                    yield AudioChunk(data=message, sample_rate=24000, is_first_chunk=first, ttfa_ms=ttfa)
                    first = False

    async def health_check(self) -> bool:
        return bool(self.api_key)

    @property
    def avg_ttfa_ms(self) -> float:
        return sum(self._latencies[-10:]) / len(self._latencies[-10:]) if self._latencies else 0.0
```

**Why:**  
Cloud streaming over WebSocket delivers the first audio packet in ~80–120ms, providing the fastest possible turn-taking when connected to the internet.

---

### Task 6.4 — Implement `ChatTTSProvider` (Conversational Nuance Mode)

**What to do:**  
Install ChatTTS:

```bash
pip install ChatTTS
```

Create `src/poiesis/voice/tts/chat_tts.py`:

```python
import time
import asyncio
from typing import AsyncIterator
import ChatTTS
from src.poiesis.voice/tts.base import BaseTTSProvider, AudioChunk

class ChatTTSProvider(BaseTTSProvider):
    """
    Conversational Nuance Mode: Adds realistic laughter, breathing, and sighs.
    Best suited for open chatter / roleplay (requires ~1.5GB VRAM).
    """
    def __init__(self, device: str = "cuda"):
        self.chat = ChatTTS.Chat()
        self.chat.load(compile=False, device=device)
        self._latencies: list[float] = []

    async def synthesize_stream(self, text: str) -> AsyncIterator[AudioChunk]:
        t0 = time.perf_counter()
        # Add conversational prompt tokens if desired
        wavs = await asyncio.to_thread(self.chat.infer, [text], use_decoder=True)
        ttfa = (time.perf_counter() - t0) * 1000.0
        self._latencies.append(ttfa)

        raw_pcm = (wavs[0] * 32767).astype("int16").tobytes()
        yield AudioChunk(data=raw_pcm, sample_rate=24000, is_first_chunk=True, ttfa_ms=ttfa)

    async def health_check(self) -> bool:
        return self.chat is not None

    @property
    def avg_ttfa_ms(self) -> float:
        return sum(self._latencies[-10:]) / len(self._latencies[-10:]) if self._latencies else 0.0
```

**Why:**  
Gives users with sufficient GPU power the option to experience uncannily human conversational inflections and emotional pauses.

---

### Task 6.5 — Implement `PiperTTSProvider` (Ultra-Lightweight CPU Fallback)

**What to do:**  
Create `src/poiesis/voice/tts/piper.py` wrapping the local Piper binary on CPU for battery-saving and minimum-hardware environments (<50MB RAM).

---

### Task 6.6 — Multi-Provider TTS Router (`config/tts.yaml`)

**What to do:**  
Create `config/tts.yaml`:

```yaml
tts:
  # Mode: "local" | "cloud" | "nuance" | "edge" | "auto"
  mode: "local"

  local:
    provider: "kokoro"
    voice: "af_sarah"
    speed: 1.0

  cloud:
    provider: "deepgram_aura"
    model: "aura-asteria-en"
    api_key: "${DEEPGRAM_API_KEY}"

  nuance:
    provider: "chat_tts"
    device: "cuda"

  edge:
    provider: "piper"
    model_path: "models/piper/en_US-amy-medium.onnx"
```

Create `src/poiesis/voice/tts/router.py` to route dynamically and fall back automatically from Cloud to Kokoro, and from Kokoro to Piper if resources are constrained.

---

### Task 6.7 — Benchmark TTFA and Audio Quality Across Providers

**What to do:**  
Run `tests/tts_harness/run_tts_benchmark.py`:
- Test 20 utterances across short (5 words), medium (15 words), and complex entity sentences (emails, dates).
- Measure TTFA (Time to First Audio Chunk).
- Measure RTF (Real-Time Factor).
- Verify numerical and date pronunciation accuracy.

Output: `tests/tts_harness/reports/tts_benchmark_results.json`.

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

### Task 7.3 — Laya-Driven Contextual Fillers & Thinking Cues

**What to do:**  
Update `src/poiesis/voice/fillers.py`. Instead of relying on a static, dumb timer, **Laya's `ClassificationDecision.filler_action` dynamically drives filler behavior**:

```python
from src.poiesis.classifier.schemas import FillerChoice

TOOL_FILLERS = {
    "search_email": ["Let me check your emails…", "Looking through your inbox…"],
    "get_calendar": ["Checking your calendar…", "Looking at today's schedule…"],
    "default": ["One moment…", "Looking into that…", "Let's see…"]
}

class ContextualFillerManager:
    def __init__(self, playback: AudioPlayback):
        self.playback = playback
        self._active_filler_task: asyncio.Task | None = None

    async def handle_laya_filler(self, filler_action: FillerChoice, action_name: str, turn_id: str):
        if filler_action == FillerChoice.NONE:
            return  # Fast path; speech will start immediately without filler

        if filler_action == FillerChoice.VOCAL_ACK:
            # Emit instant conversational backchannel ("Mm-hmm", "Right") in <50ms
            await self.playback.play_backchannel()
            return

        if filler_action == FillerChoice.THINKING_FILLER:
            # Domain-specific vocal thinking phrase for tools that take >800ms
            phrases = TOOL_FILLERS.get(action_name, TOOL_FILLERS["default"])
            selected_phrase = random.choice(phrases)
            self._active_filler_task = asyncio.create_task(
                self.playback.speak_cancellable(selected_phrase, turn_id)
            )

    def cancel_filler(self):
        if self._active_filler_task and not self._active_filler_task.done():
            self._active_filler_task.cancel()
```

When the LLM first token arrives or the tool finishes, `cancel_filler()` halts any ongoing filler phrase immediately.

**Why:**  
Laya knows the user's intent within 25ms of speech ending. By letting Laya decide whether a filler is necessary (and which domain it belongs to), we replace generic 1.5s silence timeouts with purposeful, natural conversational speech.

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

### Task 7.6 — Acoustic Echo Cancellation (AEC) for Hands-Free Laptop Speaker Use

**What to do:**  
Create `src/poiesis/voice/aec.py`. Integrate WebRTC AEC3 signal processing (`webrtc-audio-processing` or native loopback subtraction):

```bash
pip install webrtc-audio-processing
```

```python
from webrtc_audio_processing import AudioProcessor

class AcousticEchoCanceller:
    """
    Subtracts speaker playback audio (reference) from microphone input (capture).
    Prevents assistant from hearing its own voice and triggering false barge-in.
    """
    def __init__(self, sample_rate: int = 16000):
        self.processor = AudioProcessor(
            enable_aec=True,
            enable_ns=True,       # Noise suppression
            enable_agc=True,      # Automatic gain control
            sample_rate=sample_rate
        )

    def feed_playback_reference(self, playback_chunk: bytes):
        """Pass the audio currently going to the physical speakers."""
        self.processor.process_reverse_stream(playback_chunk)

    def process_mic_capture(self, mic_chunk: bytes) -> bytes:
        """Process microphone audio and remove acoustic echo bleed."""
        return self.processor.process_stream(mic_chunk)
```

In `AudioCapture` (`src/poiesis/voice/audio.py`), pipe raw recorded frames through `AcousticEchoCanceller.process_mic_capture()` before handing them to Silero VAD.

**Why:**  
Without AEC, the assistant's voice coming out of the laptop speakers bleeds into the microphone, causing Silero VAD to falsely trigger a barge-in event. The assistant interrupts itself mid-sentence. AEC enables genuine, hands-free speakerphone operation without headphones.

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
│   ├── schemas.py           # NEW: Typed choice enums, IntentAction, ClassificationDecision
│   ├── policy.py            # NEW: SafetyPolicyEngine, mutation guardrails, deterministic authorization
│   ├── interrupts.py        # NEW: FastInterruptDetector (<1ms exact stop/cancel match)
│   └── adapters/
│       ├── base.py          # NEW: LayaAdapter protocol
│       ├── official.py      # NEW: OfficialLayaAdapter (wraps laya.Router on GPU)
│       └── fake.py          # NEW: FakeLayaAdapter for deterministic tests
├── llm/
│   ├── base.py              # NEW: BaseLLMProvider, ToolCall, LLMTokenChunk, LLMResponse
│   ├── providers/
│   │   └── openai_compat.py # NEW: Universal OpenAICompatibleProvider (Ollama, Cloudflare, BYOK)
│   └── router.py            # NEW: LLMRouter (local, byok, cloud_subscription, fallback)
├── voice/
│   ├── stt/
│   │   ├── base.py          # NEW: BaseSTTProvider, STTResult, STTMode
│   │   ├── deepgram.py      # REFACTORED: keyterm fix, streaming mode
│   │   ├── sensevoice.py    # NEW: SenseVoiceSTTProvider (CPU, emotion tags)
│   │   ├── moonshine.py     # NEW: MoonshineSTTProvider (CPU, ultra-fast)
│   │   ├── whisper.py       # NEW: WhisperSTTProvider (CPU INT8 / GPU float16)
│   │   ├── cactus.py        # NEW: CactusSTTProvider (edge, min hardware)
│   │   └── router.py        # NEW: STTRouter (4-tier: cloud/local/edge/auto)
│   ├── tts/
│   │   ├── base.py          # NEW: BaseTTSProvider, AudioChunk
│   │   ├── kokoro.py        # NEW: KokoroTTSProvider (Hugging Face / ONNX, <50ms)
│   │   ├── chat_tts.py      # NEW: ChatTTSProvider (Conversational nuance mode)
│   │   ├── deepgram_aura.py # NEW: DeepgramAuraTTSProvider (Cloud WebSocket streaming)
│   │   ├── piper.py         # NEW: PiperTTSProvider (Ultra-lightweight CPU fallback)
│   │   └── router.py        # NEW: TTSRouter (local, cloud, nuance, edge, auto)
│   ├── backchannel.py       # NEW: natural human vocal backchannels
│   ├── fillers.py           # NEW: contextual filler phrases (Laya-driven)
│   ├── aec.py               # NEW: Acoustic Echo Cancellation (WebRTC AEC3)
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
