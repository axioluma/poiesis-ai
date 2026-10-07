<div align="center">

# 🎙️ Poiesis

### The Open, Ultra-Low Latency Conversational Voice Engine

**Zero awkward silences. Real-time conversational intelligence. Deploy locally or scale on the edge.**

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg)]()
[![Status](https://img.shields.io/badge/version-v1.1--dev-green.svg)]()

[Quickstart](#-quickstart) • [Highlights](#-highlights) • [Deployment Profiles](#-deployment-profiles) • [SDK & Usage](#-sdk--usage) • [Cloud & Self-Hosting](#-cloud--self-hosting)

</div>

---

## Overview

**Poiesis** is a high-performance conversational voice platform built for seamless, human-speed interaction. While traditional voice assistants stutter behind 2-to-4-second round trips and robotic chimes, Poiesis provides sub-second conversational turn-taking, natural vocal acoustics, and hands-free speakerphone operation.

Whether running fully private on consumer hardware or powered by cloud edge infrastructure, Poiesis gives developers the tools to build natural voice experiences without sacrificing privacy, control, or latency.

---

## ⚡ Highlights

* **Sub-Second Turn-Taking:** Intelligent fast-path decision routing bypasses heavy model latency for common operations, delivering responsive conversational cadence.
* **Natural Human Cadence:** Acoustic vocal acknowledgements (*"Mm-hmm"*, *"Right"*) and contextual thinking cues replace mechanical beeps and appliance chimes.
* **Hands-Free Speakerphone (AEC):** Integrated WebRTC acoustic echo cancellation allows seamless conversation through laptop speakers without self-interruption or headset requirements.
* **Model & Provider Independence:** Connect to local offline engines (Ollama, Kokoro, SenseVoice) or cloud edge providers (Cloudflare AI Gateway, Deepgram, Claude, Gemini, OpenAI) using standard APIs.
* **Dual-Agent Coordination:** Separates high-level executive reasoning from deterministic tool execution for calendars, emails, timers, and workflows.
* **Enterprise Privacy Control:** A strict local mode ensures zero audio or text data leaves the host environment.

---

## 🚀 Quickstart

### 1. Install

```bash
# Clone repository
git clone https://github.com/avinash/Poiesis.git
cd Poiesis

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure

Initialize your environment configuration:

```bash
cp .env.example .env
```

Choose your deployment mode in `.env`:

```env
# Mode: "local" (100% Offline) | "byok" (Your API Keys) | "cloud"
POIESIS_MODE=local

# Local Engine (Ollama)
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen2.5:3b
```

### 3. Run

Launch the voice engine:

```bash
python -m poiesis.voice.pipeline
```

---

## 🎧 Deployment Profiles

Poiesis adapts to your compute environment and privacy requirements on startup:

| Profile | Target Environment | Latency (TTFA) | Storage Footprint | Primary Stack |
| :--- | :--- | :--- | :--- | :--- |
| **🚀 Cloud Accelerated** | Laptops / Desktops with Web Access | **<800ms** | **~25 MB** download | Deepgram Nova-3 • Cloudflare AI Gateway • Deepgram Aura |
| **🔒 100% Private Offline** | Workstations / Laptops (RTX / Apple Silicon) | **<1.2s** | **~3.4 GB** cached | SenseVoice • Local Choice Decision • Ollama (Qwen 3B) • Kokoro-82M |
| **⚡ Lightweight Edge** | Battery-saver / CPU-only laptops | **<1.5s** | **~2.1 GB** cached | Moonshine / Cactus • Piper TTS • Llama 3.2 1B |

---

## 💻 SDK & Usage

### Interactive Voice Session

```python
import asyncio
from poiesis.voice.pipeline import VoicePipeline
from poiesis.config.voice import VoiceConfig

async def main():
    config = VoiceConfig(mode="local")
    pipeline = VoicePipeline(config)
    
    print("Poiesis is listening...")
    await pipeline.start()

if __name__ == "__main__":
    asyncio.run(main())
```

### Headless Agent Execution

```python
from poiesis.agents.manager import KairoManager

manager = KairoManager()
response = await manager.run("Check my unread emails and summarize my afternoon meetings.")
print(response)
```

---

## 📊 Evaluation & Verification

Poiesis includes an automated benchmark harness to verify accuracy, latency, and model behavior across hardware configurations:

```bash
# Run intent accuracy benchmark (98 standardized test cases)
python tests/harness/run_benchmark.py --suite full

# Benchmark speech transcription engines (WER & Latency)
python tests/stt_harness/run_stt_benchmark.py

# Benchmark speech synthesis performance (TTFA)
python tests/tts_harness/run_tts_benchmark.py

# Generate HTML telemetry report
python scripts/generate_dashboard.py
```

The resulting interactive dashboard is generated at `tests/harness/reports/dashboard.html`.

---

## 🌐 Cloud & Self-Hosting

Poiesis supports two production hosting paradigms:

1. **Self-Hosted & BYOK (Bring Your Own Key):**
   * Run completely free on local hardware with zero external dependencies.
   * Provide your own Cloudflare AI Gateway, Anthropic, Google, or OpenAI credentials directly in your configuration with zero platform markups.

2. **Managed Gateway Deployment:**
   * Deploy behind your own reverse proxy or Cloudflare Worker for centralized authentication, rate limiting, and team subscription billing.

---

## 📄 License

Poiesis is licensed under the [Apache License 2.0](LICENSE).
