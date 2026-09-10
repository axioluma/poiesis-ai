# ADR-002: Async Stream Cancellation & Audio Feedback Handling

## Context
During live voice testing (`uv run poiesis`), two phenomena occurred:
1. **Acoustic Feedback Loop:** Output audio from the assistant played through the device's speakers and was picked up by the microphone, triggering continuous re-transcription and self-conversations.
2. **`RuntimeError: athrow()` on `Ctrl+C`:** Abruptly interrupting an in-flight LLM stream caused Python to raise `GeneratorExit` within an open `httpx.stream` async context manager, leading to `athrow(): asynchronous generator is already running` during event loop teardown.

---

## Decisions Made

### 1. Graceful Async Generator Cancellation (Resolved in Stage 4)
- **Decision:** Wrap token-yielding loops inside all LLM streaming methods (`CloudflareLLMClient.stream`, `LocalLLMClient.stream`) in:
  ```python
  except (GeneratorExit, asyncio.CancelledError):
      return
  ```
- **Rationale:** Prevents Python's async generator cleanup from colliding with `httpx` context manager teardown when barge-in or `Ctrl+C` occurs, ensuring silent and clean shutdowns.

### 2. Acoustic Echo & Audio Loopback Mitigation
- **Immediate Practice:** When testing live voice assistant features locally, use headphones or lower the speaker volume so the microphone does not pick up the assistant's own TTS output.
- **Future Roadmap Consideration:** Introduce software Acoustic Echo Cancellation (AEC) or half-duplex mute/ducking during TTS playback if headphone-free desktop operation is required.

### 3. Audio Clicks & Inter-Sentence Stutter Elimination
- **Context:** Sharp clicking/popping noises occurred between spoken sentences due to Deepgram wrapping raw linear16 audio in a 44-byte RIFF/WAV header (which the sound card played as maximum-volume PCM spikes), and brief buffer starvation occurred while waiting sequentially for subsequent sentences to synthesize.
- **Decision:**
  1. Strip the 44-byte RIFF/WAV container header in `DeepgramTTSProvider` before yielding PCM chunks so only pure 16-bit sound samples reach the speaker.
  2. Implement an internal contiguous byte buffer in `AudioPlayback` to support arbitrary chunk sizes and eliminate sample boundary clicks.
  3. Parallelize sentence generation and audio synthesis via an asynchronous sentence queue in `VoicePipeline`, pre-fetching and buffering sentence *N+1* while sentence *N* is playing out loud.
- **Outcome:** Clean, pop-free, gapless speech with zero latency sacrifice (TTFA < 800 ms preserved).
