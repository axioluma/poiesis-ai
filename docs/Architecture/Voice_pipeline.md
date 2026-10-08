Voice Pipeline Architecture Analysis
Overall Pipeline Flow
Microphone → AudioCapture (16kHz/512-sample chunks) 
    → Silero VAD (speech detection + 320ms pre-buffer) 
    → Deepgram Streaming STT (WebSocket, linear16, interim+final transcripts)
    → EventBus (TranscriptPartial/TranscriptFinal)
    → VoicePipeline (orchestrator)
    → message_handler / LLM (streaming tokens)
    → Sentence boundary chunking (SENTENCE_SPLIT_REGEX)
    → TTS Provider (Deepgram Aura / Edge TTS)
    → AudioPlayback (thread-safe queue, instant barge-in stop)
    → Speaker
Component Details
1. Audio Capture (src/poiesis/voice/audio.py)
Parameter	Value	Purpose
Sample Rate	16,000 Hz	Deepgram/Silero standard
Channels	1 (mono)	Speech optimization
Chunk Size	512 samples (32 ms)	Matches Silero VAD frame window
Format	int16 PCM	Linear 16-bit
Queue Max	50 chunks (1.6s buffer)	Prevents latency drift, drops oldest on overflow
Backend	sounddevice (PortAudio)	Cross-platform, low-level
Key Implementation:
- Thread-safe callback (_audio_callback) runs in PortAudio OS thread
- Uses loop.call_soon_threadsafe() to enqueue to asyncio queue
- AudioCapture.stream() yields chunks as AsyncIterator[bytes]
2. Voice Activity Detection - Silero VAD (src/poiesis/voice/vad/silero.py)
Parameter	Value
Model	Silero VAD v5 ONNX (models/silero_vad.onnx)
Threshold	0.50 (speech probability)
Frame Size	512 samples (32 ms @ 16kHz)
Silence Duration	600 ms (19 chunks) to declare speech ended
Pre-speech Buffer	10 chunks (~320 ms) to avoid cutting consonants
Min Speech	1 chunk
Critical Implementation Details:
- RNN State Management: Maintains internal state (2, 1, 128) float32 + 64-sample context
- 576-sample Input: Prepends 64 context samples from previous frame → model expects (1, 576)
- Energy Fallback: If ONNX session unavailable, uses RMS > 500 heuristic
- Events Emitted: SpeechStarted, SpeechEnded via EventBus
- Pre-buffer: Returns buffered frames on speech_started for STT pre-roll
3. Streaming STT - Deepgram (src/poiesis/voice/stt/deepgram.py)
Parameter	Value
Model	nova-2
Encoding	linear16
Sample Rate	16,000 Hz
Smart Format	Enabled
Interim Results	Enabled
Endpointing	600 ms
Keywords	["Kooki:2", "Kairo:2", "Poiesis:2"] (boosted)
KeepAlive	Every 8 seconds (prevents 12s idle timeout)
Reconnection	Exponential backoff (1s → 10s max), single-flight guard
Transcript Handling:
- Partial/Interim: Accumulated + emitted as TranscriptPartial
- Final (is_final=true): Accumulated into utterance chunks
- Speech Final (speech_final=true): Emits TranscriptFinal with full utterance
- Auto-flush: finalize() sends {"type": "Finalize"} + flush_utterance() fallback
4. Voice Pipeline Orchestrator (src/poiesis/voice/pipeline.py)
Core Responsibilities:
1. Audio Loop (_audio_loop): Pumps mic → VAD → STT
2. Event Handling: SpeechStarted, SpeechEnded, TranscriptFinal
3. Turn Processing (_process_turn): LLM streaming → sentence chunking → TTS
4. Barge-in (_on_speech_started): Instant cancellation
5. Metrics (TurnMetrics): TTFA, STT latency, LLM TTFT, TTS latency, full response
Sentence Chunking Logic:
SENTENCE_SPLIT_REGEX = re.compile(r"([.!?\n]+)")
# Splits on . ! ? \n boundaries, buffers incomplete sentences
TTFA Measurement:
- Marker set at _speech_end_time (VAD SpeechEnded)
- Measured when first TTS audio chunk written: ttfa_ms = (now - _speech_end_time) * 1000
- Expired after 5s (noise/false-trigger protection)
Barge-in Flow:
1. VAD detects SpeechStarted 
2. playback.stop() → clears buffer + queue + sets _stop_requested=True (<32ms)
3. Cancel _active_context + _turn_task
4. Publish BargeIn event
5. STT reset_utterance()
5. Audio Playback (src/poiesis/voice/audio.py)
Feature	Implementation
Thread Safety	thread_queue.Queue (PortAudio C thread → asyncio thread)
Buffer	bytearray in callback, drained per-frame
Barge-in Stop	_stop_requested flag + buffer clear + queue drain (instant, <32ms)
Format	16kHz int16 mono PCM, 512-sample chunks
is_playing_audio	Checks buffer + queue + _stop_requested
6. TTS Providers (src/poiesis/voice/tts/)
Provider	Deepgram Aura	Edge TTS
API	HTTP REST streaming	edge_tts library (WebSocket)
Output	linear16 16kHz PCM	MP3 → decoded via miniaudio
Voices	aura-asteria-en (default)	en-US-JennyNeural (default)
Voice Mapping	N/A	Maps Deepgram voices → Edge Neural
Streaming	stream_synthesize() yields 1024-byte chunks	MP3 chunks → decode → yield PCM
Cancellation	Respects context.cancellation_token	Same
Cost	Paid (BYOK)	Free
Factory (factory.py): Auto-selects Deepgram if API key present, else Edge TTS.
7. Configuration (src/poiesis/config.py)
TTS_PROVIDER: TTSProvider = DEEPGRAM  # or EDGE
ENABLE_BARGE_IN: bool = True  # False for open speakers (no AEC)
DEEPGRAM_API_KEY: SecretStr  # Required for STT + Deepgram TTS
Key Architectural Decisions (from ADR-003)
Decision	Implementation
Echo Mitigation	V1: Requires headphones (no software AEC). v1.5: WebRTC AEC planned
STT Reconnection	Single-flight guard (_is_reconnecting lock) prevents stampede
Policy Hook	message_handler(user_text, context) → wraps PolicyEngine.evaluate_request() in Phase 5
Cancellation Safety	ExecutionContext.cancellation_token propagated to tools (Phase 8)
VAD Pre-buffer	320ms prevents consonant clipping on speech onset
Current MVP Scope vs. Roadmap
Component	V1 MVP (Implemented)	v1.5	v2
VAD	Silero ONNX + 320ms pre-buffer	Dynamic noise calibration	Beamforming
STT	Deepgram WebSocket + auto-reconnect	Local Whisper (faster-whisper)	Cross-device sync
TTS	Deepgram linear16 + Edge TTS	Kitten, Piper, Coqui local	Skin/Voice Marketplace
Echo	Headphones required	WebRTC AEC software	Hardware DSP
Turn Taking	VAD barge-in + 600ms silence	Contextual fillers	Backchanneling
Activation	Continuous listen + REPL	Hotkey/Push-to-Talk HUD	Wake word ("Hey Kairo")
Test Coverage (tests/integration/test_voice_pipeline_integration.py)
Test	Verifies
test_voice_pipeline_transcript_to_tts_flow	Mock STT → transcript → agent → TTS → playback
test_voice_pipeline_sentence_streaming_synthesis	Multi-sentence token streaming → sentence-chunked TTS
test_voice_pipeline_barge_in_stops_playback_and_cancels_turn	SpeechStarted during playback → stop + cancel context + BargeIn event
Performance Targets (PRD Section 53)
Metric	Target	Measurement Point
TTFA	< 800 ms	User speech end → first TTS audio chunk
Intent Accuracy	98%+	Benchmark commands (Section 54)
Observability & Metrics (TurnMetrics)
Tracked per-turn:
- ttfa_ms — Time to First Audio
- stt_latency_ms — Speech end → final transcript
- llm_ttft_ms — LLM first token
- tts_latency_ms — TTS first audio chunk
- full_response_ms — End-to-end
- tool_execution_ms — Per-tool timings
- Token counts (prompt/completion/total)
- Published as MetricsRecorded event
Known Constraints / Limitations
1. No Acoustic Echo Cancellation — Requires headphones; open speakers cause self-interruption
2. Deepgram Dependency — STT requires cloud; local Whisper deferred to v1.5
3. Single-turn Context — No conversation history in voice pipeline yet (handled by Manager/Memory layer)
4. Wake Word Absent — Continuous listening only; push-to-talk/hotkey in v1.5
5. No Contextual Fillers — "Let me check..." for slow tools deferred to v1.5
Integration Points
Layer	Interface
Policy	message_handler(user_text, context) → PolicyEngine.evaluate_request()
Manager/Organizer	Via message_handler → LLM/agent streaming tokens
Memory	Via ExecutionContext → MemoryService
Skins	SkinManager → voice_id per agent/skin for TTS
Scheduler	pipeline.speak_notification(text) for proactive alerts
This implementation closely follows the PRD's target architecture (Sections 29-36, 59-61) with proper streaming, barge-in, TTFA tracking, and provider abstraction. The main gaps for full PRD compliance are: local STT (Whisper), contextual fillers, wake word, and software AEC — all correctly scoped to v1.5+ per ADR-003.