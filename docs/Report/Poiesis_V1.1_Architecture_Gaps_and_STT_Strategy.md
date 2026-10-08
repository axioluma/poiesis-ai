# Poiesis V1.1 — Architecture Gaps, STT Strategy & Implementation Addendum

**Project:** Poiesis  
**Version:** V1.1 Addendum  
**Purpose:** Capture the additional engineering requirements and architectural decisions identified during the V1 → V1.1 review.

---

## 1. Purpose

Poiesis V1 already has a functioning foundation: voice input/output, Silero VAD, Deepgram streaming STT, Kairo Manager, Kooki Organizer, LLM/tool execution, SQLite state, memory, scheduler, provider abstractions, a test harness, and physical microphone/speaker integration.

V1.1 should not become a random collection of optimizations.

> **Goal: make the existing voice agent measurable, accurate, fast, replaceable, reliable, and natural.**

Main problems identified in V1:

1. Voice latency
2. STT endpointing delay
3. Speech-recognition accuracy
4. Tool/schema argument mismatch
5. Slow cloud-model first-token latency
6. Slow/buffered TTS
7. Cold conversational behavior
8. Lack of a fast intent-routing layer
9. Lack of provider switching/fallback
10. Lack of cancellation/rollback architecture
11. Lack of a dedicated real-world voice benchmark
12. Lack of a proper STT evaluation system
13. Lack of a clear local/cloud model-routing strategy
14. Lack of explicit AEC/audio-preprocessing architecture

---

# 2. Core Principle: Measure Before Optimizing

Poiesis needs measurements for:

- STT accuracy
- STT endpoint latency
- LLM TTFT
- TTS time-to-first-audio
- Physical TTFA
- Tool-selection accuracy
- Argument extraction accuracy
- False endpoint rate
- False barge-in rate
- Command completion rate
- Cancellation success
- End-to-end task success

A faster system that executes the wrong action is not an improvement.

> **Measurement comes before aggressive optimization.**

---

# 3. V1.1 Priority Order

## Priority 1 — Accuracy

- Pydantic schema aliases
- Routing rules
- Argument normalization
- STT domain terminology
- Intent classification
- Benchmark methodology

## Priority 2 — STT

- Deepgram configuration
- Deepgram model choice
- Keyterm prompting
- Endpointing
- Local Whisper alternatives
- Transcript normalization
- Fallback behavior

## Priority 3 — Local Model

- Ollama provider
- Local small model
- Model provider abstraction
- Privacy/offline mode

## Priority 4 — TTS

- Deepgram Aura
- Piper
- Edge TTS
- Streaming behavior
- Provider switching

## Priority 5 — Voice Interaction

- Fillers
- Earcons
- PTT
- Barge-in
- Cancellation
- Conversational turn-taking

## Priority 6 — Advanced Latency

Only after the previous layers are stable:

- Speculative execution
- Aggressive interim-transcript execution
- Parallel generation
- More complex prediction

---

# 4. Recommended V1.1 Voice Architecture

```text
Mic
 ↓
AEC / Noise Suppression
 ↓
Silero VAD
 ↓
STT Router
 ├── Deepgram Nova / Flux
 └── Local Whisper / faster-whisper
 ↓
Transcript Normalizer
 ↓
Laya — Fast Intent Router
 ├── Direct System Tools
 ├── Kooki Organizer
 └── Memory / Kairo
 ↓
Model Router
 ├── Local Fast Model
 ├── Cloud Strong Model
 └── Specialized Model
 ↓
Policy + Tool Execution + Cancellation
 ↓
TTS Router
 ├── Aura
 ├── Piper
 └── Edge TTS
 ↓
Speaker
```

Cross-cutting systems:

```text
Cancellation
Observability
Memory
Security
Permissions
Provider Health
Fallback
Configuration
Testing
```

---

# 5. STT Must Become a First-Class Provider

Introduce an abstraction:

```text
BaseSTTProvider
 ├── DeepgramSTTProvider
 │    ├── Nova
 │    └── Flux
 └── WhisperSTTProvider
      └── faster-whisper
```

Suggested interface:

```python
class STTProvider(Protocol):
    async def connect(self) -> None: ...
    async def send_audio(self, audio: bytes) -> None: ...
    async def receive_transcript(self): ...
    async def finalize(self): ...
    async def close(self): ...
```

The rest of Poiesis should not care whether the transcript came from Deepgram or Whisper.

---

# 6. STT Router

Support:

```text
STT_MODE=cloud
STT_MODE=local
STT_MODE=auto
```

### Cloud

Deepgram: low local compute, streaming, mature real-time infrastructure, strong recognition, easy scaling.

### Local

faster-whisper: privacy, offline operation, no network dependency, useful fallback.

### Auto

```text
Internet available?
 ├── YES → Deepgram
 └── NO  → Local Whisper
```

Later, expose explicit:

- Fast local mode
- Privacy mode
- Cloud accuracy mode
- Offline mode

---

# 7. Do Not Replace Deepgram Immediately

A misrecognition does not automatically mean Deepgram is the wrong STT.

Possible causes:

- Missing domain terminology
- Poor keyterm configuration
- Endpointing
- Microphone quality
- Background noise
- VAD behavior
- Audio preprocessing
- Accent/language characteristics
- Ambiguous speech
- Transcript normalization
- Model choice

Correct process:

```text
Problem
 ↓
Measure
 ↓
Configure correctly
 ↓
Benchmark
 ↓
Compare alternatives
 ↓
Choose
```

---

# 8. Deepgram Keyterm Prompting

For supported Deepgram models, use domain-specific terminology.

Example Poiesis vocabulary:

```text
Poiesis
Kairo
Kooki
AETHER
Silero
Deepgram
ChromaDB
Ollama
LangGraph
Piper
Aura
faster-whisper
Whisper
SQLite
Tauri
FastAPI
Pydantic
```

Use contextual keyterms rather than a giant permanent list.

### Technical context

```text
Poiesis, Kairo, Kooki, ChromaDB, Ollama, LangGraph, Silero, Deepgram, Piper
```

### Calendar context

```text
calendar, reminder, event, schedule, Kooki, Poiesis
```

### Coding context

```text
Python, TypeScript, FastAPI, Next.js, Pydantic, Docker, MongoDB, SQLite
```

> Give STT the vocabulary relevant to the current conversation.

---

# 9. `keyterm` vs Legacy `keywords`

For current Deepgram Nova-3 usage, prefer `keyterm` rather than the older `keywords` parameter.

Current Deepgram documentation states that `keywords` is not supported on Nova-3 and that `keyterm` should be used.

Do not copy old examples that rely on weighted `keywords` syntax for Nova-3.

---

# 10. Dynamic Keyterms

Eventually, keyterms can be updated according to conversation context.

```text
Coding conversation
 ↓
Update STT vocabulary
 ↓
Poiesis / Kairo / Kooki / FastAPI / Pydantic / Ollama / LangGraph
```

Then:

```text
Calendar conversation
 ↓
calendar / reminder / event / schedule / Kooki
```

Implement this only after basic STT benchmarking is stable.

### Regional limitation

Current Deepgram documentation indicates that dynamic mid-stream Nova-3 keyterm updates are available on the global endpoint but are not yet available on some regional endpoints, including India. Therefore dynamic keyterms must not be a hard dependency.

Use:

```text
Dynamic updates supported?
 ├── YES → update during stream
 └── NO  → static/session-start keyterms
```

---

# 11. STT Benchmark System

One of the biggest missing components is a dedicated STT evaluation system.

Suggested structure:

```text
tests/
└── stt/
    ├── dataset.json
    ├── benchmark.py
    ├── metrics.py
    └── reports/
```

Start with at least **100–200 Poiesis-specific utterances**.

Include:

- Simple commands
- Natural language commands
- Technical terminology
- Long commands
- Corrections
- Accent variations
- Noisy environments
- Different microphone distances
- Fan/keyboard/background speech

Use the user's natural speaking style rather than artificially perfect recordings.

---

# 12. STT Metrics

Measure:

## WER — Word Error Rate

```text
WER = substitutions + deletions + insertions
      -------------------------------------
              reference words
```

## CER — Character Error Rate

Useful for names and technical terminology.

## Command Success Rate

The most important agent-specific metric.

A transcript can be imperfect while the agent still performs the correct action. Therefore textual accuracy and task accuracy must be measured separately.

---

# 13. Measure More Than WER

Track:

```text
WER
CER
Intent accuracy
Tool selection accuracy
Argument accuracy
Task completion rate
Endpoint latency
TTFA
False endpoint rate
False barge-in rate
Cancellation success rate
```

The final product metric should be:

> **How often does the user successfully accomplish the intended task?**

---

# 14. Compare Deepgram Models

Benchmark relevant Deepgram models instead of assuming one is best.

At minimum investigate:

```text
Nova-3
Flux
```

### Nova

Useful candidate for general transcription, broad features, formatting, multilingual/code-switching behavior, and custom terminology.

### Flux

Designed specifically for conversational voice agents and includes model-native end-of-turn detection.

Because turn detection is a current Poiesis bottleneck, Flux should be included in the benchmark.

---

# 15. Do Not Hardcode 300–400 ms Endpointing

V1.1's goal of reducing endpoint delay is correct, but the exact value should be empirical.

Benchmark:

```text
200 ms
300 ms
400 ms
500 ms
600 ms
```

Measure:

- Endpoint latency
- False endpoint rate
- Interrupted commands
- User corrections
- Overall task success

The best value is the one that produces the best user experience, not necessarily the smallest number.

---

# 16. Local Whisper Evaluation

Because the target machine has an RTX 4050 6 GB GPU, local Whisper should be benchmarked rather than assumed to be either impossible or automatically better.

Potential models:

```text
small
medium
turbo
```

Approximate published VRAM guidance for the original Whisper family:

```text
tiny/base  ~1 GB
small      ~2 GB
medium     ~5 GB
turbo      ~6 GB
large      ~10 GB
```

Actual usage depends on implementation/runtime. Poiesis may also need GPU resources for a local LLM, so benchmark simultaneous workload rather than theoretical model memory alone.

---

# 17. Local STT Benchmark Matrix

| Provider | Model | Device | TTFA | WER | CER | Command Success | RAM | VRAM |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Deepgram | Nova-3 | Cloud | TBD | TBD | TBD | TBD | Low | N/A |
| Deepgram | Flux | Cloud | TBD | TBD | TBD | TBD | Low | N/A |
| Whisper | small | Local | TBD | TBD | TBD | TBD | TBD | TBD |
| Whisper | medium | Local | TBD | TBD | TBD | TBD | TBD | TBD |
| Whisper | turbo | Local | TBD | TBD | TBD | TBD | TBD | TBD |

Do not fill these values with assumptions.

---

# 18. Transcript Normalization Layer

Architecture:

```text
Transcript
 ↓
Normalizer
 ↓
Agent
```

The normalizer can handle predictable domain issues, e.g. a probable rendering of `ChromaDB`.

Do **not** build a giant blind replacement dictionary. A context-aware approach is safer:

```text
raw transcript
 ↓
context
 ↓
candidate correction
 ↓
confidence
 ↓
accept/reject
```

Potential interface:

```python
class TranscriptNormalizer:
    async def normalize(
        self,
        transcript: str,
        context: ConversationContext
    ) -> NormalizedTranscript:
        ...
```

---

# 19. Explicit Confidence

Eventually track:

```text
STT confidence
Intent confidence
Tool-selection confidence
Argument confidence
Action-risk level
```

Confidence should be visible to policy, not treated as permission to execute.

---

# 20. Confidence Is Not Permission

Never build:

```text
confidence > 0.85
 ↓
execute everything
```

Use:

```text
Confidence
 +
Action Risk
 +
Policy
 +
Confirmation Rules
 ↓
Execution Decision
```

Example:

```text
"What's the weather?"
→ low risk → direct
```

```text
"Send this email."
→ external side effect → confirmation/policy may apply
```

```text
"Delete all my tasks."
→ destructive → explicit confirmation
```

---

# 21. Laya — What It Actually Is

Laya should **not** become another general-purpose LLM brain.

Laya is:

> **A very fast first-stage intent router and dispatcher.**

Its job is:

```text
What kind of request is this?
```

not:

```text
How do I solve the whole request?
```

---

# 22. Laya Initial Classes

Start with:

```text
SYSTEM_CONTROL
ORGANIZER
MEMORY
GENERAL_CONVERSATION
```

Later, split Organizer if measurements justify it:

```text
SYSTEM_CONTROL
ORGANIZER_MUTATION
ORGANIZER_QUERY
MEMORY_OPERATION
GENERAL_CONVERSATION
```

Do not start with 20 classes.

---

# 23. Laya Flow

```text
Transcript
 ↓
Laya
 ├── SYSTEM_CONTROL → direct system tool
 ├── ORGANIZER → Kooki
 ├── MEMORY → memory service
 └── GENERAL → Kairo
```

---

# 24. Laya Implementation Strategy

Start simple:

```text
Rules
 +
Command signatures
 +
Keywords
 +
Small embedding similarity
```

Only add a heavier classifier if measurements justify it.

Possible progression:

```text
Stage 1: Rules
Stage 2: Rules + embeddings
Stage 3: Small local classifier
Stage 4: Learned routing model
```

Target:

```text
< 40–50 ms
```

---

# 25. Laya Should Be Deterministic Where Possible

Examples:

```text
"mute the microphone"
→ direct system tool
```

```text
"what is on my calendar tomorrow?"
→ Kooki
```

```text
"remember that I prefer local models"
→ memory
```

```text
"explain why transformers work"
→ Kairo/general reasoning
```

The generative model should not be used for work that can be deterministically routed.

---

# 26. Model Router

Laya and Model Router solve different problems.

### Laya

> Which subsystem should handle this?

### Model Router

> Which model should perform the reasoning/generation?

Architecture:

```text
Transcript
 ↓
Laya
 ↓
Agent
 ↓
Model Router
 ↓
Model
```

---

# 27. Multi-Model Architecture

Do not add models merely because multiple models look advanced.

Each model must have a reason to exist.

Recommended roles:

```text
Laya
→ fast classification

Local small model
→ fast/simple/private tasks

Cloud strong model
→ complex reasoning

Specialized model
→ specific workloads

Local model
→ offline/privacy mode
```

---

# 28. Example Model Routing

```text
"What's the time?"
→ direct tool
→ no LLM required
```

```text
"Create a reminder for 7 PM."
→ Laya → Kooki
→ fast/structured model if needed
```

```text
"Explain why my agent architecture has this latency."
→ Laya → Kairo
→ strong reasoning model
```

```text
"Handle this privately without sending data online."
→ local model
```

---

# 29. Local LLM Provider

Add a provider abstraction:

```text
BaseLLMProvider
 ├── CloudflareLLMProvider
 └── OllamaLLMProvider
```

Potential local models to benchmark:

```text
Qwen 2.5 3B Instruct
Llama 3.2 3B
```

The exact model should be chosen from Poiesis benchmark results.

---

# 30. Ollama Provider

Potential configuration:

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:3b-instruct
```

Application code should depend on the provider interface rather than provider-specific branches scattered throughout the codebase.

Preferred:

```python
llm = provider_factory.create(config)
response = await llm.generate(...)
```

---

# 31. TTS Provider Architecture

```text
BaseTTSProvider
 ├── EdgeTTSProvider
 ├── DeepgramAuraProvider
 └── PiperTTSProvider
```

Potential configuration:

```env
TTS_PROVIDER=edge
TTS_PROVIDER=deepgram_aura
TTS_PROVIDER=piper
```

The goal is not simply to replace Edge TTS. The goal is to make TTS interchangeable.

---

# 32. TTS Strategy

### Edge TTS

Keep as a cloud option if it remains acceptable.

### Deepgram Aura

Investigate for low first-audio latency and streaming.

### Piper

Use for local/offline/privacy-first operation and low latency.

---

# 33. Privacy Mode

Define an explicit privacy mode.

Example:

```env
PRIVACY_MODE=local
```

Local pipeline:

```text
Microphone
 ↓
Local VAD
 ↓
Local STT
 ↓
Laya
 ↓
Local LLM
 ↓
Local tools
 ↓
Local TTS
 ↓
Speaker
```

In strict local mode, voice and transcript data should not leave the machine. This must be verified technically.

---

# 34. Latency Budget

Split physical latency into measurable stages:

```text
User stops speaking
 ↓
STT endpoint
 ↓
LLM TTFT
 ↓
TTS TTFA
 ↓
Speaker
```

Track:

```text
STT endpoint latency
+ LLM TTFT
+ TTS TTFA
+ audio buffering
+ playback startup
= Physical TTFA
```

---

# 35. V1 Baseline

Current V1 observed values:

| Component | V1 |
|---|---:|
| Physical TTFA | ~3625 ms |
| Cloudflare TTFT | ~3235 ms |
| TTS buffering | ~1621 ms |
| STT endpoint delay | ~1200 ms |
| Intent benchmark | 70/98 |
| Intent accuracy | 79.34% |
| Tool argument matching | 68.2% |

---

# 36. V1.1 Target Direction

| Metric | Target |
|---|---:|
| Local physical TTFA | <600 ms |
| Cloud physical TTFA | <900 ms |
| Local LLM TTFT | <180 ms |
| Cloud LLM TTFT | <500 ms |
| TTS TTFA | <150 ms |
| STT endpoint delay | ≤400 ms |
| Intent benchmark | ≥93/98 |
| Tool argument matching | ≥96% |
| Tool-processing earcon | <150 ms |

These are engineering targets, not guarantees.

---

# 37. Schema Resilience

Use Pydantic aliases at the LLM/tool boundary.

Example:

```python
class CreateEventArgs(BaseModel):
    start_time: str = Field(
        validation_alias=AliasChoices(
            "start_time",
            "start_at",
            "start_date",
            "time",
            "start",
        )
    )
```

Keep the internal schema canonical.

```text
LLM output
 ↓
Alias validation
 ↓
Canonical model
 ↓
Tool execution
```

---

# 38. Tool Routing Rules

Kairo/Kooki should have explicit routing rules.

```text
Calendar → Kooki
Tasks → Kooki
Reminders → Kooki
Routines → Kooki
```

A task completion request must actually invoke the completion tool rather than simply saying it is done.

---

# 39. Memory Rules

Personal-information updates should use the memory system.

```text
User: "Remember that I prefer local models."
 ↓
Memory operation
 ↓
update_memory
```

The agent should not merely claim that it remembered something without persistence.

---

# 40. Email Tool Rules

Distinguish:

```text
Read/search email
```

from:

```text
Draft/send email
```

Sending is an external side effect and should have stronger policy controls than reading.

---

# 41. Cancellation Architecture

Every user turn should have a unique ID:

```text
turn_id
```

Example:

```text
turn_001
turn_002
turn_003
```

Carry it through:

```text
STT
 ↓
Laya
 ↓
LLM
 ↓
Tool
 ↓
TTS
```

---

# 42. Cancellation Flow

```text
User starts request
 ↓
Turn 001 begins
 ↓
Agent processes
 ↓
User says "Stop"
 ↓
Cancellation manager
 ↓
cancel Turn 001
 ↓
stop LLM / tool if cancellable / TTS / playback
```

This prevents stale responses from continuing after the user has moved on.

---

# 43. Cancellation Tokens

Conceptually:

```python
class TurnContext:
    turn_id: str
    cancellation_event: asyncio.Event
```

Long-running components should check cancellation.

Eventually cover:

- STT
- LLM streaming
- Tool execution
- TTS generation
- Audio playback

---

# 44. Rollback / Transaction Strategy

Tools should declare properties such as:

```text
reversible
irreversible
idempotent
non_idempotent
```

Examples:

```text
Create local task → potentially reversible
Send email → irreversible
Delete data → destructive
```

Risky tools can use:

```text
validate
 ↓
confirm
 ↓
execute
```

---

# 45. Audio Preprocessing

Noise calibration is not AEC.

### Noise suppression

Reduces environmental noise.

### AEC

Reduces speaker output leaking back into the microphone.

### VAD

Detects speech/non-speech.

These are separate systems.

Recommended conceptual pipeline:

```text
Microphone
 ↓
AEC
 ↓
Noise Suppression
 ↓
VAD
 ↓
STT
```

---

# 46. Dynamic VAD Calibration

Keep the V1.1 idea:

```text
500 ms ambient sample
 ↓
estimate noise floor
 ↓
configure VAD sensitivity
```

Test with:

- Quiet room
- Fan
- Hostel
- Keyboard
- Background conversation
- Speaker playback

---

# 47. Barge-In

Benchmark:

```text
Can the user interrupt TTS?
How quickly does playback stop?
Does background noise trigger interruption?
Does one spoken word trigger false interruption?
```

Current Deepgram guidance for Nova-3 barge-in favors stronger evidence than a single interim word because one-word interim detection can create false positives.

Benchmark policies using:

```text
1-word interim
2-word interim
final transcript
```

---

# 48. Push-to-Talk

Support:

```text
VAD mode
PTT mode
Hybrid mode
```

PTT is useful for noisy environments, deterministic turn boundaries, debugging, and user control.

---

# 49. Earcons

For longer operations:

```text
User finishes speaking
 ↓
<150 ms acknowledgement
 ↓
Long-running task
 ↓
Result speech
```

Keep earcons short, consistent, contextual, and configurable.

---

# 50. Contextual Fillers

For operations expected to take longer than roughly 500 ms, a short acknowledgement can reduce perceived silence.

Examples:

```text
"One moment."
"Let me check that."
"Got it."
```

Do not use fillers for every request.

---

# 51. Streaming TTS

Avoid waiting for a complete long response.

```text
LLM stream
 ↓
sentence/chunk detector
 ↓
TTS chunk 1 → playback
TTS chunk 2 → generation
TTS chunk 3 → queued
```

Conceptually:

```text
N plays
N+1 generates
N+2 waits
```

---

# 52. Speculative Execution

Treat speculative execution as an experimental Phase 2 optimization, not a foundation.

Risks:

- Incorrect partial transcripts
- Duplicate tool calls
- Cancellation races
- Stale actions
- Argument changes
- Side-effect risk

Recommended progression:

```text
Phase 1: no speculative side-effecting tools
Phase 2: experiment with read-only operations
Phase 3: safe/idempotent mutations
Phase 4: risky operations only with strict validation
```

---

# 53. Real-World Voice Benchmark

The existing 98-case benchmark is valuable but is primarily an agent/tool benchmark.

Create a separate:

```text
Poiesis Voice Benchmark
```

Test the complete path:

```text
audio
 → STT
 → routing
 → LLM
 → tool
 → TTS
 → playback
```

Categories:

- Clean speech
- Noisy speech
- Technical vocabulary
- Long commands
- Interruptions
- Corrections
- Ambiguity
- Fast speech
- Slow speech
- Relevant mixed-language speech

---

# 54. End-to-End Success Metric

Most useful metric:

```text
successful user goals
---------------------
total attempts
```

Example:

```text
100 voice commands
92 correct routes
89 correct arguments
87 successful executions

End-to-end success = 87%
```

This is more meaningful than WER alone.

---

# 55. Observability

Every turn should eventually produce structured telemetry.

Example:

```json
{
  "turn_id": "turn_001",
  "stt_provider": "deepgram",
  "stt_model": "nova-3",
  "stt_endpoint_ms": 340,
  "laya_class": "ORGANIZER",
  "laya_latency_ms": 8,
  "llm_provider": "ollama",
  "llm_model": "qwen2.5:3b",
  "llm_ttft_ms": 165,
  "tool": "create_reminder",
  "tool_latency_ms": 72,
  "tts_provider": "piper",
  "tts_ttfa_ms": 81,
  "physical_ttfa_ms": 524,
  "success": true
}
```

---

# 56. Error Taxonomy

Use specific failure categories:

```text
STT_ERROR
STT_ENDPOINT_ERROR
TRANSCRIPT_NORMALIZATION_ERROR
LAYA_ROUTING_ERROR
LLM_ERROR
LLM_SCHEMA_ERROR
TOOL_SELECTION_ERROR
TOOL_ARGUMENT_ERROR
TOOL_EXECUTION_ERROR
TTS_ERROR
PLAYBACK_ERROR
CANCELLATION_ERROR
POLICY_ERROR
```

Do not log everything as simply `agent failed`.

---

# 57. Provider Health

Providers should expose health information.

Example:

```text
Deepgram
 status: healthy
 latency: 230 ms

Ollama
 status: healthy
 model: qwen2.5:3b

Piper
 status: healthy
```

Provider failure can trigger fallback when policy allows it.

---

# 58. Fallback Architecture

Examples:

```text
Deepgram
 ↓ network failure
Local Whisper
```

```text
Aura
 ↓ failure
Piper / Edge
```

```text
Cloud LLM
 ↓ failure
Local LLM
```

Fallback must respect privacy mode. Strict local mode must never silently send data to the cloud.

---

# 59. Model Selection Should Be Observable

Log:

```text
selected model
reason
latency
result
```

Example:

```text
Model: qwen2.5:3b
Reason: simple organizer mutation + local mode
```

---

# 60. Suggested Repository Structure

```text
src/poiesis/
│
├── audio/
│   ├── capture.py
│   ├── playback.py
│   ├── vad.py
│   ├── aec.py
│   └── noise.py
│
├── stt/
│   ├── base.py
│   ├── router.py
│   ├── deepgram.py
│   ├── whisper.py
│   └── normalizer.py
│
├── classifier/
│   └── laya.py
│
├── agents/
│   ├── manager.py
│   └── organizer.py
│
├── llm/
│   ├── base.py
│   ├── router.py
│   ├── cloudflare.py
│   └── ollama.py
│
├── tts/
│   ├── base.py
│   ├── router.py
│   ├── edge.py
│   ├── aura.py
│   └── piper.py
│
├── tools/
├── policy/
├── memory/
├── scheduler/
│
├── execution/
│   ├── turns.py
│   ├── cancellation.py
│   └── transactions.py
│
├── observability/
└── config/
```

This is an architectural direction, not a requirement to reorganize everything immediately.

---

# 61. What Should NOT Be Added Yet

Avoid unnecessary complexity:

```text
Graph database
20 agents
Large classifier
Reinforcement learning
Multi-model swarm
Speculative execution everywhere
Large local models
Complex autonomous planning
```

V1.1 should improve the existing product.

---

# 62. More Agents ≠ Better Architecture

The important hierarchy is:

```text
Laya
 ↓
Agent routing
 ↓
Model routing
 ↓
Tool execution
```

Not:

```text
Agent
 ↓
Agent
 ↓
Agent
 ↓
Agent
```

Every extra agent adds latency, coordination complexity, state management, debugging difficulty, and failure modes.

---

# 63. Recommended Agent Architecture

Current:

```text
Kairo
Kooki
```

This is sufficient for V1.1.

Future:

```text
Kairo
 ├── Kooki
 ├── Researcher
 ├── Coder
 ├── Social
 └── Financial
```

Add specialist agents only when there is a real product requirement.

---

# 64. V1.1 Implementation Sequence

## Sprint 1 — Accuracy

- Add Pydantic aliases
- Normalize canonical schemas
- Strengthen Kairo/Kooki routing instructions
- Fix task completion tool behavior
- Fix memory update behavior
- Separate email read/send semantics
- Re-run 98-case benchmark

Target:

```text
≥93/98 intent success
≥96% argument matching
```

## Sprint 2 — STT Measurement

- Build STT dataset
- Record Poiesis-specific utterances
- Add reference transcripts
- Add WER/CER
- Add command-success metric
- Measure endpointing
- Measure false endpoints
- Test Deepgram configuration
- Add keyterms
- Compare Nova and Flux where applicable

Do not switch providers yet.

## Sprint 3 — STT Provider Abstraction

- Create BaseSTTProvider
- Implement Deepgram provider
- Implement local Whisper provider
- Add STT router
- Add cloud/local/auto modes
- Add fallback behavior
- Benchmark faster-whisper

## Sprint 4 — Laya

- Implement rule-based baseline
- Add intent classes
- Measure latency
- Measure accuracy
- Add embeddings only if needed
- Connect Laya to Kairo/Kooki/direct tools

Target:

```text
<50 ms
```

Preferably:

```text
<40 ms
```

## Sprint 5 — Local LLM

- Create BaseLLMProvider
- Implement Ollama provider
- Test Qwen 3B
- Test Llama 3.2 3B
- Measure TTFT
- Measure tool-call accuracy
- Measure RAM/VRAM
- Add model router

## Sprint 6 — TTS

- Create BaseTTSProvider
- Add Aura
- Add Piper
- Keep Edge
- Measure TTFA
- Measure audio quality
- Measure resource usage
- Add provider router

## Sprint 7 — Voice Interaction

- Add earcons
- Add contextual fillers
- Add PTT
- Add barge-in benchmark
- Add cancellation manager
- Add turn IDs
- Stop stale TTS
- Stop stale LLM generation

## Sprint 8 — Advanced Latency

Only now:

- Streaming TTS optimization
- Sentence-level parallel TTS
- Interim transcript optimization
- Speculative execution experiments
- Advanced routing

---

# 65. Acceptance Criteria

V1.1 should not be considered complete merely because all code exists.

## Accuracy

```text
≥93/98 intent benchmark
≥96% tool argument matching
```

## STT

Measured:

```text
WER
CER
endpoint latency
command success
```

## Latency

Measured:

```text
STT endpoint
Laya
LLM TTFT
TTS TTFA
physical TTFA
```

## Reliability

Test:

```text
provider failure
network loss
LLM failure
TTS failure
STT failure
cancellation
user interruption
```

## Privacy

Verify:

```text
strict local mode sends no voice/transcript externally
```

## Regression

```text
all existing V1 tests green
```

---

# 66. The Most Important Missing System

If only one additional system is built, build:

> **The Poiesis Evaluation & Observability System.**

It should answer:

```text
Did Poiesis understand the user?
Did it select the correct route?
Did it select the correct tool?
Did it extract correct arguments?
Did it execute correctly?
How long did each step take?
Why did it fail?
```

Without this, V1.1 becomes guesswork.

---

# 67. Final Target Architecture

```text
                  USER
                   │
                   ▼
              MICROPHONE
                   │
                   ▼
          AUDIO PREPROCESSING
             │          │
            AEC       Noise
             └────┬─────┘
                  ▼
                VAD
                  │
                  ▼
             STT ROUTER
             │         │
        Deepgram     Whisper
        Nova/Flux    Local
             └────┬────┘
                  ▼
          TRANSCRIPT NORMALIZER
                  │
                  ▼
                LAYA
                  │
       ┌──────────┼───────────┐
       ▼          ▼           ▼
    SYSTEM      KOOKI       MEMORY
    TOOLS        │             │
                 └──────┬──────┘
                        ▼
                      KAIRO
                        │
                        ▼
                  MODEL ROUTER
                  │           │
                LOCAL       CLOUD
                  │           │
                  └────┬──────┘
                       ▼
                     POLICY
                       │
                       ▼
                 TOOL EXECUTION
                       │
                       ▼
                 TTS ROUTER
              │      │      │
            Piper   Aura   Edge
              └──────┬──────┘
                     ▼
                  SPEAKER
                     │
                     ▼
                    USER
```

---

# 68. Bottom Line

The current Poiesis direction is fundamentally correct.

The mistake would be trying to solve V1.1 by simply adding more agents or more models.

The stronger approach is:

```text
V1
 ↓
Make it work
 ↓
V1.1
 ↓
Make it measurable
 ↓
Make it accurate
 ↓
Make it fast
 ↓
Make providers replaceable
 ↓
Make it reliable
 ↓
Make it natural
```

The most important architectural additions are:

1. **STT provider abstraction**
2. **STT evaluation benchmark**
3. **Transcript normalization**
4. **Explicit confidence + risk policy**
5. **Laya fast-path classifier**
6. **Model router**
7. **Local/cloud provider abstraction**
8. **TTS provider abstraction**
9. **Cancellation + turn IDs**
10. **Rollback/transaction semantics**
11. **AEC/noise-processing separation**
12. **Real-world voice benchmark**
13. **Observability/error taxonomy**
14. **Provider health and fallback**
15. **Strict privacy mode**

Most important recommendation:

> **Do not replace Deepgram just because it misheard you. First make Deepgram measurable and configure its terminology support correctly, then benchmark Nova/Flux against local Whisper on the actual Poiesis workload.**

And:

> **Do not make speculative execution a core V1.1 dependency until the normal pipeline is accurate and cancellable.**

The end goal of V1.1 is not a more complicated Poiesis.

It is a **faster, more accurate, more reliable, more observable, provider-independent voice agent.**
