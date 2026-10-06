"""
Interactive Physical Voice Loop Latency Benchmark.
Tests real physical hardware: Microphone -> Silero VAD -> Deepgram STT -> Cloudflare LLM -> Edge/Deepgram TTS -> Speakers.
Measures real-world end-to-end TTFA (Time-To-First-Audio) latency in milliseconds.

Run:
    python scripts/test_voice_loop.py
"""
import asyncio
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, AsyncIterator, List, Optional

import numpy as np
import sounddevice as sd

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SpeechEnded, SpeechStarted, TranscriptFinal
from poiesis.core.message import Message, Role
from poiesis.llm.factory import get_llm_client
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.factory import get_tts_provider
from poiesis.voice.vad.silero import SileroVAD

SENTENCE_SPLIT_REGEX = re.compile(r"([.!?\n]+)")


def play_chime_test(device: Optional[int] = None) -> None:
    """Play a short 0.5s gentle chime to verify speaker functionality."""
    sample_rate = 16000
    duration = 0.4
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    # Gentle harmonic chime (440Hz + 880Hz)
    audio = 0.2 * np.sin(2 * np.pi * 587.33 * t) + 0.15 * np.sin(2 * np.pi * 880.0 * t)
    # Fade envelope
    envelope = np.exp(-5 * t)
    audio = (audio * envelope * 32767).astype(np.int16)
    try:
        sd.play(audio, samplerate=sample_rate, device=device)
        sd.wait()
    except Exception as e:
        print(f"Warning: Failed to play speaker chime: {e}")


async def test_mic_level(capture: AudioCapture, seconds: float = 2.0) -> float:
    """Capture mic frames and measure live peak RMS level."""
    await capture.start()
    max_rms = 0.0
    start_t = time.perf_counter()
    while time.perf_counter() - start_t < seconds:
        chunk = await capture.read_chunk()
        if chunk:
            samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(samples**2)))
            max_rms = max(max_rms, rms)
            bars = int(min(rms * 100, 30))
            meter = "█" * bars + "░" * (30 - bars)
            print(f"\r  Microphone Level: [{meter}] RMS: {rms:.4f}", end="", flush=True)
        await asyncio.sleep(0.02)
    await capture.stop()
    print()
    return max_rms


async def run_voice_turn(
    capture: AudioCapture,
    vad: SileroVAD,
    stt: DeepgramStreamingSTT,
    playback: AudioPlayback,
    tts: Any,
    llm: Any,
) -> None:
    """Execute a single physical voice turn with millisecond latency instrumentation."""
    print("\n" + "=" * 74)
    print("                     LISTENING... SPEAK NOW")
    print("=" * 74)
    print("Suggested test phrases:")
    print('  - "Set volume to 50%"')
    print('  - "Remind me to call John tomorrow at 3 PM"')
    print('  - "What is the capital of France?"')
    print("-" * 74)

    # State tracking
    speech_detected = False
    speech_end_time: Optional[float] = None
    final_transcript: Optional[str] = None
    transcript_arrived_time: Optional[float] = None
    first_llm_token_time: Optional[float] = None
    first_tts_audio_time: Optional[float] = None
    last_transcript_time: Optional[float] = None
    deepgram_ended = False

    # Callback when Deepgram yields transcript
    def on_stt_event(data: dict) -> None:
        nonlocal final_transcript, transcript_arrived_time, last_transcript_time, speech_detected, deepgram_ended
        channel = data.get("channel", {})
        alts = channel.get("alternatives", [])
        is_final = bool(data.get("is_final", False))
        speech_final = data.get("speech_final")

        if alts:
            alt = alts[0]
            txt = alt.get("transcript", "").strip()
            if txt:
                speech_detected = True
                last_transcript_time = time.perf_counter()
                transcript_arrived_time = last_transcript_time
                final_transcript = txt
                # Real-time transcript display in terminal
                status_icon = "📝" if not is_final else "✅"
                print(f"\r  Heard ({status_icon}): \"{txt[:50]}\"..." if len(txt) > 50 else f"\r  Heard ({status_icon}): \"{txt}\"                  ", end="", flush=True)

                # If Deepgram server detected end of speech
                if speech_final is True:
                    deepgram_ended = True

    stt.register_transcript_callback(on_stt_event)

    # 1. Connect STT first before mic capture to ensure WebSocket handshake is established
    try:
        await stt.connect()
    except Exception as exc:
        print(f"\n⚠️ Deepgram initial handshake error ({exc}), retrying once...")
        await asyncio.sleep(1.0)
        await stt.connect()

    # 2. Start hardware mic capture
    await capture.start()
    vad.reset()
    stt.reset_utterance()

    # VAD & Audio capture loop
    print("  Status: [Listening for speech...]", end="", flush=True)
    audio_stream_active = True
    listen_start_time = time.perf_counter()

    try:
        while audio_stream_active:
            chunk = await capture.read_chunk()
            if not chunk:
                await asyncio.sleep(0.01)
                continue

            # Send audio frames to Deepgram
            await stt.send_audio(chunk)

            # Silero VAD analysis
            transition = await vad.process_chunk(chunk)

            if transition == "speech_started" or (vad.is_speaking and not speech_detected):
                speech_detected = True
                print("\r  Status: [🗣️  SPEECH DETECTED - SPEAKING...]      ", end="", flush=True)

            now = time.perf_counter()

            # Endpoint conditions:
            # 1. Silero VAD signaled speech_ended
            # 2. Deepgram STT signaled speech_final
            # 3. We heard transcript, and 1.2s of silence elapsed without further words
            vad_ended = speech_detected and transition == "speech_ended"
            silence_timeout = (
                speech_detected
                and last_transcript_time is not None
                and (now - last_transcript_time) >= 1.2
            )

            if vad_ended or deepgram_ended or silence_timeout:
                speech_end_time = now
                reason = "Deepgram endpoint" if deepgram_ended else ("Silence timeout" if silence_timeout else "VAD speech offset")
                print(f"\n  Status: [🔇 TURN COMPLETE - {reason}] Streaming response...")
                # Force Deepgram to finalize any pending buffered audio
                await stt.finalize()
                break

            # If user hasn't spoken at all for 15 seconds, timeout gracefully
            if not speech_detected and (now - listen_start_time) > 15.0:
                print("\r  Status: [⏱️ Listening timed out after 15s]                 ")
                break

            await asyncio.sleep(0.005)

    finally:
        await capture.stop()

    # Wait for Deepgram STT final transcript (up to 2.5s)
    wait_stt_start = time.perf_counter()
    while final_transcript is None and (time.perf_counter() - wait_stt_start) < 2.5:
        await asyncio.sleep(0.02)

    await stt.disconnect()

    if not final_transcript:
        print("\n⚠️ No speech transcript received from Deepgram. Please speak louder or check microphone.")
        return

    # Baseline: speech ended is either when VAD/timeout ended or when final transcript arrived
    speech_end_baseline = speech_end_time or transcript_arrived_time or time.perf_counter()
    stt_latency_ms = round(max(0.0, (transcript_arrived_time - speech_end_baseline) * 1000), 1) if transcript_arrived_time and speech_end_baseline else 0.0
    print(f"\n  🎯 User Spoke: \"{final_transcript}\"")
    print(f"     (STT Latency: {stt_latency_ms} ms)")

    # 3. Stream through Live LLM
    print("\n  Status: [Querying LLM & Generating Streaming Audio...]")
    llm_start_time = time.perf_counter()
    full_response_text = ""
    sentence_buffer = ""

    # Start playback stream for speaker output
    await playback.start()

    messages = [
        Message(
            role=Role.SYSTEM,
            content="You are Poiesis, a helpful voice assistant. Respond concisely in 1-2 natural spoken sentences. Avoid markdown.",
        ),
        Message(role=Role.USER, content=final_transcript),
    ]

    async for token in llm.stream(messages):
        if first_llm_token_time is None:
            first_llm_token_time = time.perf_counter()
        full_response_text += token
        sentence_buffer += token

        # Sentence boundary split for instant TTS streaming
        match = SENTENCE_SPLIT_REGEX.search(sentence_buffer)
        if match:
            end_pos = match.end()
            sentence = sentence_buffer[:end_pos].strip()
            sentence_buffer = sentence_buffer[end_pos:]

            if sentence:
                # Stream sentence to TTS
                async for audio_chunk in tts.stream_synthesize(sentence):
                    if first_tts_audio_time is None:
                        first_tts_audio_time = time.perf_counter()
                    await playback.write(audio_chunk)

    # Synthesize any remaining trailing text
    if sentence_buffer.strip():
        async for audio_chunk in tts.stream_synthesize(sentence_buffer.strip()):
            if first_tts_audio_time is None:
                first_tts_audio_time = time.perf_counter()
            await playback.write(audio_chunk)

    # Calculate Timing Ladder
    llm_ttft_ms = round((first_llm_token_time - transcript_arrived_time) * 1000, 1) if first_llm_token_time and transcript_arrived_time else 0.0
    tts_latency_ms = round((first_tts_audio_time - first_llm_token_time) * 1000, 1) if first_tts_audio_time and first_llm_token_time else 0.0
    total_ttfa_ms = round((first_tts_audio_time - speech_end_time) * 1000, 1) if first_tts_audio_time and speech_end_time else 0.0

    # Wait for audio to finish playing
    while playback.is_playing_audio:
        await asyncio.sleep(0.05)

    playback.stop()

    # 4. Display Timing Report
    print("\n" + "=" * 74)
    print("                     PHYSICAL VOICE TIMING REPORT")
    print("=" * 74)
    print(f"  [1] User Speech Finished (t0):            0.0 ms  (Silero VAD)")
    print(f"  [2] STT Transcript Received:           +{stt_latency_ms:>6.1f} ms  (Deepgram Streaming STT)")
    print(f"  [3] LLM First Token Generated:         +{llm_ttft_ms:>6.1f} ms  ({settings.LLM_PROVIDER.value} TTFT)")
    print(f"  [4] TTS Audio Synthesized (t1):        +{tts_latency_ms:>6.1f} ms  ({settings.TTS_PROVIDER.value} First Chunk)")
    print("-" * 74)
    print(f"  TOTAL PHYSICAL TTFA (t1 - t0):          {total_ttfa_ms:>6.1f} ms")
    target_status = "✅ MET (< 800 ms SLA)" if total_ttfa_ms <= 800.0 else f"⚠️ EXCEEDED 800 ms (+{total_ttfa_ms - 800:.1f}ms)"
    print(f"  Target SLA:                             < 800.0 ms  ->  {target_status}")
    print("=" * 74)
    print(f"  🤖 Assistant Spoke: \"{full_response_text.strip()}\"")
    print("=" * 74 + "\n")

    # 5. Persist physical benchmark result into harness reports directory
    try:
        from datetime import datetime, timezone
        report_dir = Path(__file__).resolve().parent.parent / "tests" / "harness" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        now_utc = datetime.now(timezone.utc)
        ts_str = now_utc.strftime("%Y%m%d_%H%M%S")
        voice_report_path = report_dir / f"voice_{ts_str}.json"

        voice_data = {
            "run_at": now_utc.isoformat(),
            "user_transcript": final_transcript,
            "assistant_response": full_response_text.strip(),
            "total_ttfa_ms": total_ttfa_ms,
            "target_ms": 800.0,
            "pass": bool(total_ttfa_ms <= 800.0),
            "breakdown": {
                "stt_latency_ms": stt_latency_ms,
                "llm_ttft_ms": llm_ttft_ms,
                "tts_latency_ms": tts_latency_ms,
            },
            "models": {
                "stt": "deepgram/nova-2",
                "llm": settings.LLM_PROVIDER.value,
                "tts": settings.TTS_PROVIDER.value,
            },
        }

        with open(voice_report_path, "w", encoding="utf-8") as f:
            json.dump(voice_data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())

        print(f"  📊 Physical voice result saved to: {voice_report_path.name}")

        # Automatically regenerate dashboard so the user immediately sees the result
        from scripts.generate_dashboard import main as generate_dash
        generate_dash()
    except Exception as exc:
        print(f"  ⚠️ Note: Could not save voice benchmark report ({exc})")


async def main() -> None:
    print("\n" + "=" * 74)
    print("              POIESIS PHYSICAL HARDWARE VOICE BENCHMARK")
    print("=" * 74)

    # 1. Device Information
    input_dev = sd.default.device[0]
    output_dev = sd.default.device[1]
    devices = sd.query_devices()

    in_name = devices[input_dev]["name"] if input_dev is not None and input_dev < len(devices) else "Default"
    out_name = devices[output_dev]["name"] if output_dev is not None and output_dev < len(devices) else "Default"

    print(f"  Microphone:  [{input_dev}] {in_name}")
    print(f"  Speakers:    [{output_dev}] {out_name}")
    print(f"  STT Engine:  Deepgram WebSocket (linear16, 16kHz mono)")
    print(f"  LLM Engine:  {settings.LLM_PROVIDER.value}")
    print(f"  TTS Engine:  {settings.TTS_PROVIDER.value}")
    print("-" * 74)

    # 2. Pre-flight Speaker Test
    print("  Testing Speaker Output...")
    play_chime_test(device=output_dev)
    print("  ✓ Speaker chime played.")

    # 3. Pre-flight Mic Test
    capture = AudioCapture(device=input_dev)
    print("\n  Testing Microphone Level (speak into your mic for 2 seconds)...")
    peak_rms = await test_mic_level(capture, seconds=2.5)

    if peak_rms < 0.005:
        print("  ⚠️ Warning: Very low microphone input detected. Please ensure mic is not muted in OS.")
    else:
        print(f"  ✓ Microphone active (Peak RMS: {peak_rms:.4f})")

    # 4. Initialize Core Pipeline
    vad = SileroVAD()
    stt = DeepgramStreamingSTT()
    playback = AudioPlayback(device=output_dev)
    tts = get_tts_provider()
    llm = get_llm_client()

    # 5. Interactive Conversation Turn Loop
    while True:
        try:
            await run_voice_turn(
                capture=capture,
                vad=vad,
                stt=stt,
                playback=playback,
                tts=tts,
                llm=llm,
            )
            choice = input("Press ENTER to test another voice turn, or type 'q' to quit: ").strip().lower()
            if choice == "q":
                break
        except KeyboardInterrupt:
            print("\nExiting voice benchmark.")
            break
        except Exception as e:
            print(f"\n❌ Error during turn execution: {e}")
            break

    print("\nBenchmark completed. Good job!")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
