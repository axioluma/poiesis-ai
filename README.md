<div align="center">

# 🎙️ Poiesis

**An Ultra-Low Latency, Multi-Agent Voice Operating System**  
*Conversational naturalness • Zero-LLM Fast-Path Routing • 100% Private Offline or Cloud-Accelerated*

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg)]()
[![Status](https://img.shields.io/badge/version-v1.1--dev-green.svg)]()

[Features](#-key-features) • [Architecture](#-architecture) • [Getting Started](#-getting-started) • [Voice Profiles](#-voice-profiles) • [Roadmap](#-roadmap)

</div>

---

## ⚡ What is Poiesis?

**Poiesis** is a production-grade conversational voice agent system designed for genuine, human-like turn-taking. Most voice assistants suffer from 2–4 second delays, awkward silences, and constant self-interruption over laptop speakers. 

Poiesis eliminates these barriers with a **hybrid edge-cloud architecture**:
* **Sub-50ms Turn Taking:** Uses **Laya**, a typed ChoiceQA edge decision engine, to bypass heavy LLMs completely for common system, hardware, and routine tasks.
* **Natural Conversational Flow:** Subtle human acoustic backchannels (*"Mm-hmm"*, *"Right"*), dynamic context fillers, and zero robotic beeps or chimes.
* **Acoustic Echo Cancellation (AEC):** True hands-free speakerphone operation using Google WebRTC AEC3—speak freely without headphones and without the assistant interrupting itself.
* **Flexible Deployment:** Runs **100% privately offline** on everyday consumer hardware (like an RTX 4050 or laptop CPU) or **cloud-accelerated** via Deepgram and Cloudflare AI Gateway.

---

## 🚀 Key Features

| Capability | What It Does | Why It Matters |
| :--- | :--- | :--- |
| **🏎️ Laya Fast-Path Router** | Single forward-pass ChoiceQA network (<25ms on GPU). | Bypasses the LLM entirely for volume, playback, cancellation, and direct organizer dispatches. |
| **🔇 WebRTC AEC3 Integration** | Subtracts speaker playback from microphone audio stream in real-time. | Enables genuine hands-free conversation through laptop speakers without self-triggering barge-in. |
| **🧠 Dual-Agent Intelligence** | **Kairo** (Executive Coordinator) & **Kooki** (Task & Organizer specialist with 12 tools). | Clear division between complex reasoning and deterministic calendar/email/task tool execution. |
| **🗣️ Human Vocal Acoustics** | Replaces mechanical chimes with subtle vocal nods matching the TTS timbre. | Signals cognitive listening and eliminates the feeling of operating a household appliance. |
| **🌐 Universal LLM Gateway** | Single OpenAI-compatible wire adapter for Ollama, Cloudflare AI Gateway, Claude, and Gemini. | Zero codebase changes when switching between offline models and cloud providers. |
| **🎙️ Multi-Tier STT & TTS** | Support for Deepgram Nova-3, SenseVoice (with emotion detection), Moonshine, Kokoro-82M, and ChatTTS. | Pick between ultra-fast streaming, 100% offline privacy, or conversational nuance modes. |

---

## 🏗️ Architecture

```
                    ┌─────────────────────────┐
                    │    Microphone Input     │
                    └────────────┬────────────┘
                                 │
                                 ▼
                     [ WebRTC AEC3 Cancellation ] ◄── (Speaker Loopback Reference)
                                 │
                                 ▼
                     [ Silero VAD Speech Gate ]
                                 │
                 ┌───────────────┴───────────────┐
                 ▼                               ▼
      [ Cloud Streaming STT ]         [ Local VAD-Chunked STT ]
        (Deepgram Nova-3)               (SenseVoice / Moonshine / Whisper)
                 │                               │
                 └───────────────┬───────────────┘
                                 │
                                 ▼
                     [ Fast Interrupt Detector ] ── (Stop/Cancel) ──► Instant Mute (<1ms)
                                 │
                                 ▼
                     [ Laya ChoiceQA Engine ] (<25ms GPU)
                                 │
         ┌───────────────────────┼───────────────────────┐
         ▼                       ▼                       ▼
  [ Local System ]        [ Direct Kooki ]        [ Standard Path ]
  Volume, playback,       Calendar, tasks, email  Kairo Coordinator ──► LLM
  mute, sleep (0ms LLM)   (skips Kairo roundtrip) (Ollama / Cloudflare AI Gateway)
                                 │
                                 ▼
                     [ Contextual Filler / Ack ] ──► (Instant "Mm-hmm..." / Thinking phrase)
                                 │
                                 ▼
                     [ Multi-Provider TTS ]
                     • Kokoro-82M (Local HF, <50ms)
                     • Deepgram Aura (Cloud WebSocket, ~80ms TTFA)
                     • ChatTTS (Nuance / Laughter mode)
                     • Piper (CPU Battery-Saver fallback)
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │     Speaker Output      │
                    └─────────────────────────┘
```

---

## 🎧 Voice Profiles

Poiesis adapts to your hardware and privacy preferences out-of-the-box:

```
┌────────────────────────────────────────────────────────────────────────┐
│                    Choose Your Voice Experience                        │
│                                                                        │
│  [●] 🚀 Ultra-Fast & Cloud-Accelerated  (Recommended)                  │
│      • Best conversational response time (~600–800ms TTFA)             │
│      • Deepgram Nova-3 + Cloudflare AI Gateway + Deepgram Aura         │
│      • Total download size: ~25 MB                                     │
│                                                                        │
│  [ ] 🔒 100% Private & Offline                                         │
│      • Audio and text never leave your computer                        │
│      • SenseVoice STT + Laya + Ollama (Qwen 2.5 3B) + Kokoro-82M TTS    │
│      • Total download size: ~3.4 GB (cached locally)                   │
│                                                                        │
│  [ ] ⚡ Lightweight / Battery Saver                                    │
│      • Minimal CPU and memory footprint for older laptops              │
│      • Moonshine / Cactus Edge STT + Piper TTS + Llama 3.2 1B          │
│      • Total download size: ~2.1 GB                                    │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 🛠️ Getting Started

### Prerequisites
* Python 3.11+
* Linux, macOS, or Windows
* Optional: NVIDIA GPU with CUDA (recommended for local profiles: RTX 3050/4050+ with 4GB+ VRAM)
* PortAudio development libraries installed (`sudo apt install portaudio19-dev` on Ubuntu/Debian)

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/avinash/Poiesis.git
cd Poiesis

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

### Configuration

Copy the example environment template:

```bash
cp .env.example .env
```

Open `.env` and set your preferred keys:
```env
# Operational Mode: "local" | "byok" | "cloud_subscription"
POIESIS_MODE=local

# Cloud Providers (Optional)
DEEPGRAM_API_KEY=your_deepgram_key_here
CLOUDFLARE_API_TOKEN=your_cloudflare_token_here
CLOUDFLARE_ACCOUNT_ID=your_account_id_here
CLOUDFLARE_GATEWAY_SLUG=your_gateway_slug_here

# Local Models (Ollama)
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen2.5:3b
```

### Running Poiesis

Launch the interactive voice pipeline:

```bash
# Run voice assistant
python -m poiesis.voice.pipeline

# Or run the physical hardware test loop
python scripts/test_voice_loop.py
```

---

## 📊 Evaluation & Benchmarking

Poiesis includes a built-in benchmark harness to evaluate real physical latency, intent accuracy, and transcription error rates:

```bash
# Run the 98-case intent accuracy suite
python tests/harness/run_benchmark.py --suite full

# Benchmark all STT engines (WER, CER, Latency, Peak VRAM)
python tests/stt_harness/run_stt_benchmark.py

# Benchmark TTS synthesis speed (TTFA)
python tests/tts_harness/run_tts_benchmark.py

# Generate live HTML telemetry dashboard
python scripts/generate_dashboard.py
```

View the generated dashboard at `tests/harness/reports/dashboard.html`.

---

## 🗺️ Roadmap

- [x] **v1.0 Baseline:** Silero VAD, Deepgram STT, Kairo/Kooki dual agents, EdgeTTS, 98-case intent harness.
- [ ] **v1.1 Speed, Accuracy & Multi-Provider (In Progress):**
  - [x] Pydantic `AliasChoices` on all tool schemas (resolving v1.0 failures).
  - [x] Laya typed ChoiceQA fast-path edge classifier on GPU.
  - [x] Multi-tier STT architecture (Deepgram, SenseVoice, Moonshine, Whisper, Cactus).
  - [x] Universal OpenAI-compatible LLM router (Ollama, Cloudflare AI Gateway).
  - [x] Multi-provider TTS (Kokoro-82M, ChatTTS, Deepgram Aura, Piper).
  - [x] Acoustic Echo Cancellation (WebRTC AEC3) and natural human vocal backchannels.
- [ ] **v1.2 Multilingual & Voice Cloning:** Code-switching (English/Hindi), custom zero-shot voice cloning.
- [ ] **v1.3 Proactive Context:** Ambient awareness and screen-context integration.

---

## 📄 License

Poiesis is licensed under the [Apache License 2.0](LICENSE).
