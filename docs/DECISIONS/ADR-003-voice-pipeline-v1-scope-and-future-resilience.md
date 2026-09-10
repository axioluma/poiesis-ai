# ADR-003: Voice Pipeline V1 Scope Boundaries, Echo Cancellation, and Resilience Decisions

**Date:** 2026-09-10  
**Status:** Accepted  
**Context:** Poiesis PRD v1.0 (Sections 29–36, 56–57, 66–68, 76)

---

## 1. Context & Problem Statement

Poiesis is designed as a voice-first personal execution assistant targeting human-like conversational fluidity:
- Time to First Audible Response (**TTFA**) < 800 ms
- Instant **Barge-in / Interruption** (PRD Section 33)
- Pipelined streaming (**STT ➔ LLM ➔ TTS**) without waiting for full generation
- Pluggable TTS engines (**Deepgram linear16** and **Edge TTS**)

During initial implementation and live device testing, several physical and architectural challenges emerged:
1. **Acoustic Echo Bleed (Speaker-to-Mic Loopback):** When using laptop or external desktop speakers, the assistant's voice is picked up by the microphone, falsely triggering VAD speech detection, leading to self-interruption (barge-in cutting off the assistant) or infinite echo feedback loops into STT.
2. **STT WebSocket Disconnection Flooding:** Network blips or Deepgram idle timeouts while audio continues streaming (at ~31 chunks/sec) risked spawning dozens of concurrent reconnection attempts.
3. **Turn Gating for Policy Engine (Phase 5):** The streaming voice pipeline must strictly respect policy evaluation before triggering LLM generation or TTS output.
4. **V1 MVP Scope Boundaries:** Need explicit clarity on what belongs to V1 MVP versus what is deferred to v1.5 and v2.

---

## 2. Decisions & Architecture Strategy

### 2.1 Acoustic Echo Mitigation & Full Duplex
- **V1 MVP Recommendation:** Developer and user interaction requires **Headphones / Headsets** or directional microphones with hardware isolation.
- **Why Deferred:** Integrating software-based acoustic echo cancellation (e.g., WebRTC AEC3 / AECM) introduces heavy native C/C++ dependencies (`pulseaudio-webrtc`, `webrtc-audio-processing`) and platform-specific audio driver calibration on Linux.
- **v1.5 Roadmap:** Native software AEC block to subtract the playback output buffer from the capture stream, enabling open-speaker full duplex.

### 2.2 STT Reconnection Single-Flight Guard
- **Decision:** Implemented `_is_reconnecting` lock in `DeepgramStreamingSTT`.
- When the WebSocket drops, ongoing 32ms audio frames will not trigger concurrent reconnection tasks. Only a single asynchronous reconnection attempt runs at any given time.

### 2.3 Policy Engine Hook Contract
- **Decision:** The Voice Pipeline communicates through an abstracted `message_handler(user_text, context) -> AsyncIterator[str]` callable.
- In Phase 5, the `message_handler` wraps the incoming transcript in `PolicyEngine.evaluate_request()`:
  - If **Allowed**: Forward to LLM stream / Manager Agent.
  - If **Denied**: Yield the policy refusal text directly to the TTS sentence queue, short-circuiting the LLM completely.

### 2.4 Action Cancellation Safety
- **Decision:** `VoicePipeline._on_speech_started()` triggers `ExecutionContext.cancellation_token.cancel()`.
- Future tool operations (Phase 8) must verify `cancellation_token.is_cancelled` before executing irreversible side effects (e.g. database commits, external API calls).

---

## 3. Scope Matrix: V1 MVP vs. Future Roadmaps

| Component | V1 MVP (Current Scope) | v1.5 Roadmap | v2 Roadmap |
| :--- | :--- | :--- | :--- |
| **VAD** | Silero VAD (ONNX Neural model, 16 kHz int16) + 320ms pre-speech buffer | Dynamic ambient noise calibration | Multi-channel beamforming |
| **STT** | Deepgram Streaming STT (WebSocket, linear16, auto-reconnect) | Local Whisper STT (`whisper.cpp` / `faster-whisper`) | Cross-device audio sync |
| **TTS** | Deepgram (linear16 WAV-stripped) & Edge TTS (`miniaudio` MP3-to-PCM) | Kitten TTS, Piper / Coqui local TTS | Skin & Voice Creator Marketplace |
| **Echo Control** | Headphone-recommended hardware isolation | WebRTC AEC software echo cancellation | Hardware array DSP integration |
| **Turn Taking** | VAD speech-onset barge-in + 600ms silence threshold | Contextual fillers ("Let me check...") for slow tools | Conversational breathing / backchanneling ("uh-huh") |
| **Activation** | Continuous microphone listening & REPL text mode | Hotkey / Push-to-Talk floating HUD toggle | Always-on wake word ("Hey Kairo") |

---

## 4. Consequences & Verification

- **Stability:** Deepgram STT maintains persistent connections without socket leaks or reconnect stampedes.
- **Safety:** The boundary between Voice and Policy is decoupled; Phase 5 can cleanly intercept user utterances before any LLM reasoning takes place.
- **Maintainability:** Clear distinction between MVP goals and future roadmap items prevents scope creep and keeps test coverage at 100% green.
