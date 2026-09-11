"""
Audio Pipeline Diagnostic Script
=================================
Tests each layer of the voice pipeline independently and prints what it sees.
Run: uv run python scripts/diagnose_audio.py

What it checks (in order):
  Step 1 — List all available audio devices
  Step 2 — Capture mic audio for 3s and measure RMS levels (is mic alive?)
  Step 3 — Run Silero VAD on captured frames and print probabilities (is VAD seeing speech?)
  Step 4 — Check Deepgram connectivity and send 3s of real mic audio (does Deepgram transcribe?)
"""
import asyncio
import sys
import os
import json
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

# ── make src importable ──────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


SAMPLE_RATE   = 16000
CHANNELS      = 1
CHUNK_SAMPLES = 512          # 32 ms per frame
DTYPE         = "int16"
RECORD_SECS   = 4            # How long to capture for each test


# ════════════════════════════════════════════════════════════════════════════
# STEP 1 — List audio devices
# ════════════════════════════════════════════════════════════════════════════
def step1_list_devices() -> None:
    print("\n" + "═" * 60)
    print("  STEP 1 — Available Audio Devices")
    print("═" * 60)
    devices = sd.query_devices()
    default_input  = sd.default.device[0]
    default_output = sd.default.device[1]

    for idx, dev in enumerate(devices):
        marker = ""
        if idx == default_input:
            marker += " ◄ DEFAULT INPUT"
        if idx == default_output:
            marker += " ◄ DEFAULT OUTPUT"
        in_ch  = dev["max_input_channels"]
        out_ch = dev["max_output_channels"]
        if in_ch > 0 or out_ch > 0:
            print(f"  [{idx:2d}] {dev['name'][:45]:<45}  in={in_ch} out={out_ch}{marker}")

    di = sd.query_devices(default_input)
    print(f"\n  → Default input device  : [{default_input}] {di['name']}")
    print(f"    Native sample rate     : {int(di['default_samplerate'])} Hz")
    print(f"    Max input channels     : {di['max_input_channels']}")


# ════════════════════════════════════════════════════════════════════════════
# STEP 2 — Capture mic audio and print RMS energy levels
# ════════════════════════════════════════════════════════════════════════════
def step2_capture_and_rms() -> list[bytes]:
    print("\n" + "═" * 60)
    print(f"  STEP 2 — Microphone RMS Levels ({RECORD_SECS}s capture)")
    print(f"  ⚠  SPEAK CLEARLY NOW and watch if levels respond")
    print("═" * 60)

    frames: list[bytes] = []
    frame_rms: list[float] = []

    def callback(indata, frame_count, time_info, status):
        if status:
            print(f"  [WARN] PortAudio status: {status}")
        raw = indata.tobytes()
        frames.append(raw)
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt(np.mean(samples ** 2)))
        frame_rms.append(rms)

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype=DTYPE,
        blocksize=CHUNK_SAMPLES,
        callback=callback,
    ):
        end_time = time.time() + RECORD_SECS
        printed_frames = 0
        while time.time() < end_time:
            time.sleep(0.1)
            # Print a new RMS bar every ~10 frames (320 ms)
            while printed_frames < len(frame_rms):
                rms = frame_rms[printed_frames]
                bar_len = min(50, int(rms / 80))
                bar = "█" * bar_len
                flag = "  ← LOUD — LIKELY SPEECH" if rms > 300 else ""
                print(f"  RMS {rms:6.1f} |{bar:<50}|{flag}")
                printed_frames += 1

    total = len(frames)
    avg_rms = float(np.mean(frame_rms)) if frame_rms else 0
    max_rms = float(np.max(frame_rms)) if frame_rms else 0
    print(f"\n  → Captured {total} frames ({total * 32} ms)")
    print(f"  → Average RMS : {avg_rms:.1f}")
    print(f"  → Peak RMS    : {max_rms:.1f}")

    if max_rms < 50:
        print("\n  ❌ DIAGNOSIS: Microphone appears SILENT or not capturing.")
        print("     Check: correct device selected, mic unmuted, permissions granted.")
    elif max_rms < 300:
        print("\n  ⚠  DIAGNOSIS: Mic is picking up something but levels are LOW.")
        print("     Possible: wrong device (e.g. loopback/monitor), mic too far, gain too low.")
    else:
        print("\n  ✅ Microphone capturing audio with strong signal.")

    return frames


# ════════════════════════════════════════════════════════════════════════════
# STEP 3 — Run Silero VAD on captured frames and print speech probabilities
# ════════════════════════════════════════════════════════════════════════════
def step3_vad_probabilities(frames: list[bytes]) -> None:
    print("\n" + "═" * 60)
    print("  STEP 3 — Silero VAD Probabilities")
    print("═" * 60)

    model_path = Path("models/silero_vad.onnx")
    if not model_path.exists():
        print(f"  ❌ ONNX model not found at {model_path}")
        print("     Cannot run VAD test.")
        return

    try:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        print(f"  ✅ Silero ONNX loaded: {model_path}")
    except Exception as exc:
        print(f"  ❌ Failed to load ONNX: {exc}")
        return

    state = np.zeros((2, 1, 128), dtype=np.float32)
    context = np.zeros(64, dtype=np.float32)
    threshold = 0.5
    probs: list[float] = []
    speech_frames = 0

    for i, raw in enumerate(frames):
        audio_int16 = np.frombuffer(raw, dtype=np.int16)
        audio_float = audio_int16.astype(np.float32) / 32768.0

        if len(audio_float) < 512:
            audio_float = np.pad(audio_float, (0, 512 - len(audio_float)))
        elif len(audio_float) > 512:
            audio_float = audio_float[:512]

        # Silero VAD v5 requires 64 context samples prepended (total 576 samples)
        input_data = np.concatenate([context, audio_float]).astype(np.float32)
        input_tensor = np.expand_dims(input_data, axis=0)
        sr_tensor = np.array(SAMPLE_RATE, dtype=np.int64)

        out, new_state = session.run(None, {
            "input": input_tensor,
            "state": state,
            "sr": sr_tensor,
        })
        state = new_state
        context = audio_float[-64:].copy()
        prob = float(out[0][0])
        probs.append(prob)

        bar_len = int(prob * 40)
        bar = "█" * bar_len
        flag = "  ← SPEECH" if prob >= threshold else ""
        if prob >= threshold:
            speech_frames += 1

        # Print every 3rd frame to keep output readable
        if i % 3 == 0:
            print(f"  Frame {i:3d}  prob={prob:.3f} |{bar:<40}|{flag}")

    max_prob = max(probs) if probs else 0
    print(f"\n  → Max VAD probability : {max_prob:.3f}")
    print(f"  → Speech frames       : {speech_frames}/{len(frames)}")
    print(f"  → Threshold           : {threshold}")

    if max_prob < 0.3:
        print("\n  ❌ DIAGNOSIS: VAD never saw speech. Microphone is silent or capturing wrong source.")
    elif max_prob < threshold:
        print(f"\n  ⚠  DIAGNOSIS: VAD saw some activity (max {max_prob:.3f}) but never crossed threshold {threshold}.")
        print("     Options:")
        print("       1. Speak louder / bring mic closer")
        print("       2. Lower VAD threshold from 0.5 → 0.35 in silero.py")
        print("       3. Wrong microphone device selected (try --device N)")
    else:
        print(f"\n  ✅ VAD detected speech successfully (max prob: {max_prob:.3f})")


# ════════════════════════════════════════════════════════════════════════════
# STEP 4 — Send audio to Deepgram and check if transcript comes back
# ════════════════════════════════════════════════════════════════════════════
async def step4_deepgram_live_test() -> None:
    print("\n" + "═" * 60)
    print(f"  STEP 4 — Live Deepgram Transcription Test ({RECORD_SECS}s)")
    print(f"  ⚠  SPEAK CLEARLY NOW — testing if Deepgram hears you")
    print("═" * 60)

    try:
        import websockets
        from poiesis.config import settings
    except ImportError as exc:
        print(f"  ❌ Import error: {exc}")
        return

    api_key = None
    if settings.DEEPGRAM_API_KEY:
        api_key = settings.DEEPGRAM_API_KEY.get_secret_value()

    if not api_key:
        print("  ❌ DEEPGRAM_API_KEY not set in .env — cannot test STT")
        return

    ws_url = (
        "wss://api.deepgram.com/v1/listen?"
        "encoding=linear16&sample_rate=16000&channels=1"
        "&model=nova-2&smart_format=true&interim_results=true"
    )

    transcripts: list[str] = []
    frames_sent = 0
    audio_queue: asyncio.Queue[bytes | None] = asyncio.Queue()

    def mic_callback(indata, frame_count, time_info, status):
        raw = indata.tobytes()
        loop.call_soon_threadsafe(audio_queue.put_nowait, raw)

    try:
        headers = {"Authorization": f"Token {api_key}"}
        async with websockets.connect(ws_url, additional_headers=headers) as ws:
            print("  ✅ Connected to Deepgram WebSocket")

            async def sender():
                nonlocal frames_sent
                end = time.time() + RECORD_SECS
                while time.time() < end:
                    chunk = await asyncio.wait_for(audio_queue.get(), timeout=1.0)
                    await ws.send(chunk)
                    frames_sent += 1
                await ws.send(json.dumps({"type": "CloseStream"}))

            async def receiver():
                try:
                    async for msg in ws:
                        data = json.loads(msg)
                        channel = data.get("channel", {})
                        alts = channel.get("alternatives", [])
                        if not alts:
                            continue
                        text = alts[0].get("transcript", "").strip()
                        if not text:
                            continue
                        is_final = data.get("is_final", False)
                        label = "FINAL  " if is_final else "partial"
                        print(f"  [{label}] \"{text}\"")
                        transcripts.append(text)
                except Exception:
                    pass

            loop = asyncio.get_running_loop()

            with sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype=DTYPE,
                blocksize=CHUNK_SAMPLES,
                callback=mic_callback,
            ):
                await asyncio.gather(sender(), receiver())

        print(f"\n  → Frames sent to Deepgram : {frames_sent}")
        if transcripts:
            print(f"  ✅ Deepgram transcribed    : {len(transcripts)} segments")
            print(f"     Last text              : \"{transcripts[-1]}\"")
        else:
            print("  ❌ DIAGNOSIS: No transcripts received from Deepgram.")
            print("     Options:")
            print("       1. Microphone levels too low (re-check Step 2 & 3)")
            print("       2. API key valid but account quota exhausted")
            print("       3. Network issue between you and api.deepgram.com")

    except Exception as exc:
        print(f"  ❌ Deepgram test failed: {exc}")


# ════════════════════════════════════════════════════════════════════════════
# MAIN
# ════════════════════════════════════════════════════════════════════════════
async def main() -> None:
    print("\n╔══════════════════════════════════════════════════════════╗")
    print("║         Poiesis Audio Pipeline Diagnostic Tool          ║")
    print("╚══════════════════════════════════════════════════════════╝")

    step1_list_devices()
    frames = step2_capture_and_rms()
    step3_vad_probabilities(frames)
    await step4_deepgram_live_test()

    print("\n" + "═" * 60)
    print("  Diagnostic complete.")
    print("═" * 60 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
