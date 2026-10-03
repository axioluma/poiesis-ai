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

## 4. Running the Floating HUD (Tauri Desktop App)

Poiesis includes a sleek, floating glassmorphic desktop HUD built with Tauri v2, React, TypeScript, and Tailwind CSS.

### System Prerequisites (Linux / Ubuntu)

Before running Tauri for the first time, ensure the required webkit and graphics dependencies are installed:

```bash
sudo apt update && sudo apt install -y \
  libwebkit2gtk-4.1-dev \
  build-essential \
  curl \
  wget \
  file \
  libssl-dev \
  libgtk-3-dev \
  libayatana-appindicator3-dev \
  librsvg2-dev
```

Ensure Node dependencies are installed:
```bash
npm --prefix ui install
```

---

### Step 1: Start the Backend API Server

The desktop HUD communicates with the Poiesis runtime via local HTTP and SSE (Server-Sent Events) on `http://127.0.0.1:8000`. By default, the API server runs with the **full voice pipeline active** (microphone listening with Silero VAD, Deepgram streaming STT, and voice TTS):

#### Option A: Full Voice + HUD (Laptop Speakers / No Headphones)
If using laptop speakers without headphones, add `--no-barge-in` to prevent the assistant from hearing its own voice and cutting itself off:
```bash
uv run poiesis --api --no-barge-in
```

#### Option B: Full Voice + HUD (Headphones / Full Duplex)
Plug in headphones to allow mid-sentence interruption:
```bash
uv run poiesis --api
```

#### Option C: Text-Only HUD (Disable Microphone)
If you want to use the HUD with text typing without microphone capture:
```bash
uv run poiesis --api --no-voice
```

*(Additional options: `--port 8000`, `--host 127.0.0.1`, `--debug` for verbose routing traces).*

---

### Step 2: Launch the Native Desktop HUD

In a separate terminal window, launch the Tauri desktop client:

```bash
cargo tauri dev
```

This will automatically launch the Vite dev server (`http://localhost:1420`), compile the Rust Tauri wrapper, and display the transparent, draggable floating HUD.

---

### Alternative: Browser Web Preview

To test or develop the frontend inside your standard web browser without compiling Tauri:

1. Ensure the API server is running:
   ```bash
   uv run poiesis --api
   ```
2. Start the web frontend:
   ```bash
   npm --prefix ui run dev
   ```
3. Open **`http://localhost:1420`** in your browser.

---

### Building for Production (Desktop Binary / AppImage / Deb)

To compile an optimized, standalone production release:

```bash
cargo tauri build
```

Bundled installers and binaries will be generated under:
`src-tauri/target/release/bundle/`

---

### Key HUD Features & Controls

- **Draggable Window**: Click and drag anywhere on the header bar or capsule surface to reposition the HUD.
- **Agent Switcher**: Click the avatar or identity label to dynamically toggle between **Manager (Kairo)** and **Organizer (Kooki)** modes.
- **Privacy & Intelligence Mode**: Click the mode indicator (🔒 **Privacy** | ⚖️ **Balanced** | ⚡ **Intelligence**) in the header to open the tradeoff popover and switch between local-only and cloud reasoning models on the fly.
- **Compact Capsule**: Click the minimize/collapse icon (`_` / `⤢`) to reduce the HUD to a compact floating pill. Click the expand button to return to the full HUD.
- **Confirmation Dialogs**: Destructive or high-risk actions (Tier 3 & Tier 4) display real-time approval modals with a 30s auto-cancel visual countdown bar. You can confirm via mouse click, keyboard (`Enter` / `Esc`), or voice ("Yes" / "Cancel").
- **Interactive Input Bar**: Submit text queries directly from the bottom input bar while monitoring live streaming STT speech transcripts.

---

## 5. Useful Flags & Overrides

| Action | Command |
| :--- | :--- |
| **Launch Full Voice + Desktop HUD (Laptop Speakers)** | `uv run poiesis --api --no-barge-in` |
| **Launch Full Voice + Desktop HUD (Headphones)** | `uv run poiesis --api` |
| **Launch Text-Only Desktop HUD (No Mic)** | `uv run poiesis --api --no-voice` |
| **Launch Desktop HUD Window (Tauri)** | `cargo tauri dev` |
| **Launch Web HUD Preview in Browser** | `npm --prefix ui run dev` |
| **Use Free Edge TTS** | `TTS_PROVIDER=edge uv run poiesis --no-barge-in` |
| **Use Deepgram TTS** | `TTS_PROVIDER=deepgram uv run poiesis --no-barge-in` |
| **Run Terminal Voice Only** | `uv run poiesis --no-barge-in` |
| **Run Terminal Text REPL Only** | `uv run poiesis --text` |
| **Verbose Debug Logging** | `LOG_LEVEL=DEBUG uv run poiesis --api --debug` |

---

## 6. Running the Test Suite

Run all 304+ unit and integration tests across database, LLM, audio, VAD, STT, skins, API, and voice pipeline:

```bash
uv run pytest
```
