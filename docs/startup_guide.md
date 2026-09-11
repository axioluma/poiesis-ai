# Poiesis Quick Startup Guide

A simple, command-focused guide to running and testing Poiesis.

---

## 1. Environment Setup

Ensure your `.env` file in the project root contains:

```env
# Speech-to-Text & Text-to-Speech
DEEPGRAM_API_KEY=your_deepgram_api_key

# LLM (Cloudflare Workers AI)
CLOUDFLARE_ACCOUNT_ID=your_cloudflare_account_id
CLOUDFLARE_API_TOKEN=your_cloudflare_api_token
LLM_PROVIDER=cloudflare
LLM_MODEL=@cf/meta/llama-3.1-8b-instruct-fp8

# TTS Provider: "edge" (free) or "deepgram"
TTS_PROVIDER=edge

# System
LOG_LEVEL=INFO
USER_TIMEZONE=Asia/Kolkata
```

---

## 2. Running in Voice Mode

### Option A: Open Laptop Speakers (No Headphones)
Use `--no-barge-in` to prevent the assistant from hearing its own voice and cutting itself off:
```bash
TTS_PROVIDER=edge uv run poiesis --no-barge-in
```

### Option B: Headphones or Earbuds (Full Duplex)
Plug in headphones to allow mid-sentence interruption:
```bash
TTS_PROVIDER=edge uv run poiesis
```

---

## 3. Running in Text Mode (Terminal REPL)

Use text mode if you want to chat without using the microphone:

### Standard Text Mode
```bash
uv run poiesis --text
```

### Debug Text Mode (Shows Tool Calls & Request IDs)
```bash
uv run poiesis --text --debug
```

---

## 4. Useful Flags & Overrides

| Action | Command |
| :--- | :--- |
| **Use Free Edge TTS** | `TTS_PROVIDER=edge uv run poiesis --no-barge-in` |
| **Use Deepgram TTS** | `TTS_PROVIDER=deepgram uv run poiesis --no-barge-in` |
| **Run without Voice/Audio** | `uv run poiesis --no-voice` |
| **Verbose Debug Logging** | `LOG_LEVEL=DEBUG uv run poiesis --no-barge-in` |

---

## 5. Running the Test Suite

Run all unit tests across database, LLM, audio, VAD, STT, and voice pipeline:

```bash
uv run pytest
```
