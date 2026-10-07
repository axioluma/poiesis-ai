# GPT-4o Voice Gap Analysis — Poiesis v2

**Date:** 2026-10-06  
**Status:** Internal Assessment  
**Purpose:** Honest evaluation of voice pipeline gaps vs. GPT-4o and actionable improvement roadmap

---

## Fundamental Gaps vs. GPT-4o Voice

| Capability | GPT-4o Voice | Poiesis v2 Roadmap | Gap Type |
|------------|--------------|-------------------|----------|
| **Native Audio-to-Audio** | End-to-end neural (no STT/LLM/TTS cascade) | Cascade pipeline (STT → LLM → TTS) | Architectural |
| **Latency (TTFA)** | ~200–300 ms | Target <800 ms | 3–4× slower |
| **Prosody/Emotion** | Native modeling of tone, laughter, hesitation | Sentence-chunked TTS (fixed voices) | Model-level |
| **Interruption Handling** | True full-duplex, overlapping speech | VAD barge-in (half-duplex, needs headphones) | No AEC until v1.5 |
| **Contextual Fillers** | Natural "hmm", "let me think" | Planned v1.5 (explicit fillers only) | Heuristic vs. learned |
| **Backchanneling** | "uh-huh", "right" while listening | v2 roadmap | Missing |
| **Voice Cloning/Custom** | Limited but expressive | Skin marketplace (static voices) | Different approach |

---

## What You *Can* Achieve by v2

A **best-in-class cascade pipeline** — reliable, private, local-first, with:

- Sub-800 ms TTFA (your target)
- Solid barge-in with headphones
- Pluggable providers (BYOK + local)
- Skin/voice customization
- Full tool execution (not just chat)

---

## Why GPT-4o Wins on "Feel"

1. **Single model** — no error compounding across STT/LLM/TTS
2. **Trained on audio** — understands prosody, not just text
3. **Full duplex** — hears you while speaking (needs AEC + architectural change)
4. **Massive compute** — you're constrained by local/edge hardware

---

## Your Real Competitive Advantage

Not "better voice" — **execution + privacy + local-first**:

- Actually *does* things (email, calendar, system control, code)
- Runs offline (Privacy mode)
- User owns data
- Extensible agent architecture

---

## Honest Assessment

| Metric | Poiesis v2 | GPT-4o |
|--------|------------|--------|
| Conversational naturalness | 6/10 | 9/10 |
| Task execution | 9/10 | 4/10 |
| Privacy/local control | 10/10 | 2/10 |
| Latency | 6/10 | 9/10 |
| Extensibility | 9/10 | 3/10 |

> **Don't chase GPT-4o's voice quality. You'll lose. Build the best execution layer with good-enough voice — that's your moat.**

---

## Latency Improvements (Target: <500 ms TTFA)

### 1. STT Layer — Deepgram Tuning

```python
# Reduce endpointing from 600 ms → 300 ms
endpointing: 300  # Faster finalization, slight accuracy trade-off

# Enable interim results + use for speculative LLM start
# Current: Waits for TranscriptFinal → then starts LLM
# Better: Start LLM on high-confidence TranscriptPartial (>0.8)
```

### 2. LLM Layer — Speculative Execution

```python
# In VoicePipeline._process_turn():
# Don't wait for final transcript. Start LLM on partial with >0.8 confidence.
# If final differs, cancel + restart (cheap for local models).

async def _process_turn(self, user_text: str, ...):
    # Start LLM immediately on partial
    # Use cancellation_token for rollback
```

### 3. TTS Layer — Parallel Sentence Pipeline

```python
# Current: Sequential sentence → TTS → playback
# Better: Pipeline sentences with worker pool

sentence_queue: asyncio.Queue[str] = asyncio.Queue()
NUM_WORKERS = 3

async def tts_worker():
    while sentence := await sentence_queue.get():
        async for chunk in tts.stream_synthesize(sentence):
            playback.write(chunk)

# Start workers at pipeline initialization
for _ in range(NUM_WORKERS):
    asyncio.create_task(tts_worker())
```

### 4. Local Model Stack (Privacy Mode)

| Model | Est. Latency | Hardware |
|-------|--------------|----------|
| `whisper.cpp` (tiny/base) | ~150 ms STT | CPU |
| `llama.cpp` (3B–8B) | ~200 ms TTFT | CPU/GPU |
| `piper` / `kitten-tts` | ~50 ms TTS | CPU |
| **Total Local TTFA** | **~400 ms** | **Achievable** |

### 5. Audio Stack Optimizations

- **Reduce chunk size**: 512 → 256 samples (16 ms) — more frequent VAD/STT updates
- **Jitter buffer**: Tiny (1–2 chunks) in playback
- **Exclusive mode**: `sounddevice` with `exclusive=True` (Windows/WASAPI, Linux/PipeWire)

---

## Conversational Naturalness Improvements

### 1. Contextual Fillers (v1.5 — High Impact, Low Effort)

```python
# In VoicePipeline._process_turn():
# Detect slow tools → emit filler BEFORE tool call

SLOW_TOOLS = {"search_email", "read_email", "browser_search", "code_execution"}

async def _process_turn(...):
    if tool_name in SLOW_TOOLS:
        await self._speak_sentence("Let me check that...", context, is_first=True)
    result = await tool.execute(...)
```

**Filler Templates by Agent/Skin:**

| Agent | Fillers |
|-------|---------|
| Kairo (Manager) | "Let me think...", "One moment...", "Checking..." |
| Kooki (Organizer) | "Looking at your calendar...", "Checking your tasks..." |
| Researcher (v1.5) | "Searching...", "Fetching that..." |

### 2. Streaming Prosody Control

```python
# Deepgram Aura: Voice settings for rate/pitch
# Edge TTS: Full SSML support

# Example: Micro-pauses at clause boundaries
text = "I checked your calendar. <break time='150ms'> You have a meeting at 2."
```

### 3. Backchanneling (Listener Responses)

```python
# During user speech (VAD active), occasionally emit:
BACKCHANNELS = ["mm-hmm", "right", "okay", "got it"]

# Trigger: 15% chance per 2 s of continuous user speech
# Play at low volume (ducked under user audio)
```

### 4. Turn-Taking Nuances

| Behavior | Implementation |
|----------|----------------|
| **Hold floor** | Don't yield on brief pauses (<400 ms) — user may be breathing |
| **Yield gracefully** | On barge-in: "Go ahead." / "Sorry, you first." |
| **Completion signals** | Downward intonation on final sentence (TTS voice config) |

### 5. Skin-Aware Delivery

```python
# In _speak_sentence(): Adjust per skin
SKIN_STYLE = {
    "kairo": {"rate": 1.0, "pitch": 0, "pause_ms": 200},
    "kooki": {"rate": 1.05, "pitch": +5, "pause_ms": 150},
}
# Apply via TTS voice settings or SSML
```

### 6. Disfluency Modeling (Advanced)

```python
# Inject natural disfluencies for thinking-heavy responses:
THINKING_MARKERS = [
    "So, ", "Right, ", "Well, ", "Let's see... ", "Hmm, "
]

# Prepend to first sentence when LLM TTFT > 1.5 s
```

---

## Priority Order (ROI)

| Priority | Change | Effort | Latency Gain | Naturalness Gain |
|----------|--------|--------|--------------|------------------|
| 1 | Speculative LLM on partial STT | Medium | **150–300 ms** | Low |
| 2 | Contextual fillers for slow tools | Low | Perceived: **500 ms+** | **High** |
| 3 | Local model stack (Whisper+Llama+Piper) | High | **<400 ms total** | Medium |
| 4 | Parallel TTS sentence pipeline | Medium | **100–200 ms** | Medium |
| 5 | Backchanneling | Low | None | **High** |
| 6 | SSML/prosody per skin | Medium | None | **High** |
| 7 | Reduce VAD chunk to 256 samples | Low | **50–100 ms** | Low |
| 8 | Disfluency injection | Low | None | Medium |

---

## Quick Wins This Week

1. **Add contextual fillers** — 2 hours, massive perceived latency improvement
2. **Reduce Deepgram endpointing to 300 ms** — 1 line config change
3. **Enable Edge TTS SSML** — Add `<break time='150ms'>` at sentence boundaries
4. **Skin-aware pause timing** — Kairo slower, Kooki faster

---

## Architectural Ceiling

You **cannot** match GPT-4o's naturalness with a cascade pipeline. The realistic ceiling:

- **Latency**: ~300 ms (local) / ~400 ms (cloud) — *achievable*
- **Naturalness**: 7.5/10 — *with fillers, prosody, backchanneling*

**Accept this.** Invest remaining energy in **execution quality** (tools, memory, agents) — that's where you win.