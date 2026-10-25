# Poiesis — Setup & Provider Configuration Guide

**Version:** V1.1  
**Supersedes:** `docs/startup_guide.md` (stale — kept for historical reference only)

This is the single authoritative reference for setting up Poiesis, selecting providers, and understanding every configuration option.

---

## Quick Start (Fastest Path)

```bash
# 1. Install Python dependencies
uv sync

# 2. Copy and fill in your environment
cp .env.example .env

# 3. Pull and configure the local LLM (REQUIRED — see Section 5)
ollama pull qwen2.5:1.5b
echo -e "FROM qwen2.5:1.5b\nPARAMETER num_ctx 2048" > /tmp/Modelfile
ollama create qwen2.5:1.5b -f /tmp/Modelfile

# 4. Run in text mode (no mic required)
uv run poiesis --text

# 5. Run in voice mode (headphones recommended)
uv run poiesis --no-barge-in
```

---

## 1. `.env` Reference

Copy `.env.example` to `.env` and fill in credentials. Variables marked **Required** will prevent startup if missing when their feature is active.

### 1.1 Core Voice & Speech

| Variable | Default | Required | Description |
|---|---|---|---|
| `DEEPGRAM_API_KEY` | — | If `STT_MODE=cloud` or `TTS_PROVIDER=deepgram` | Deepgram API key for cloud STT and/or Aura TTS |
| `ENABLE_BARGE_IN` | `true` | No | Allow user to interrupt Kairo mid-speech. Set `false` for laptop speakers without headphones. |
| `PTT_MODE` | `false` | No | `false` = continuous VAD listening. `true` = spacebar push-to-talk (no mic open between presses). |
| `STT_ENDPOINTING_MS` | `300` | No | Milliseconds of silence before STT commits the transcript. Lower = faster, higher = fewer cut-offs. |

> [!TIP]
> If using laptop speakers (not headphones), set `ENABLE_BARGE_IN=false` **or** launch with `--no-barge-in` flag. Otherwise the assistant will hear its own TTS output and cut itself off mid-sentence.

### 1.2 Speech-to-Text (STT)

| Variable | Default | Options | Description |
|---|---|---|---|
| `STT_MODE` | `local` | `cloud`, `local`, `edge`, `auto` | STT provider mode. `local` = on-device only. `cloud` = Deepgram streaming. `auto` = local preferred, cloud fallback. |
| `STT_LOCAL_PRIMARY` | `moonshine` | `moonshine`, `sensevoice`, `whisper` | Which local STT model to load. Moonshine is fastest (~60 ms p95 on CPU). |
| `STT_DEVICE` | `cpu` | `cpu`, `cuda`, `auto` | Device for local STT inference. CPU is recommended — Laya already uses CUDA. Prevents VRAM contention. |

**Provider capabilities:**

| Provider | Latency | WER | Privacy | Cost |
|---|---|---|---|---|
| `cloud` (Deepgram Nova-2) | ~180 ms streaming | Best | ❌ Audio leaves device | Pay-per-use |
| `local` Moonshine | ~60–100 ms | Good | ✅ Fully local | Free |
| `local` SenseVoice | ~80–120 ms | Very good (multilingual) | ✅ Fully local | Free |
| `local` Whisper | ~200–400 ms | Best local | ✅ Fully local | Free |

### 1.3 Text-to-Speech (TTS)

| Variable | Default | Options | Description |
|---|---|---|---|
| `TTS_PROVIDER` | `kokoro` | `kokoro`, `deepgram_aura`, `deepgram`, `edge`, `piper`, `chat_tts` | TTS synthesis engine |
| `TTS_SPEED` | `1.0` | `0.7`–`1.5` | Playback speed multiplier |
| `TTS_VOICE` | *(auto from skin)* | — | Override voice ID. Leave unset — skins assign voices automatically (Kairo → `af_sarah`, Kooki → `af_bella`) |

**Provider comparison:**

| Provider | Latency | Quality | Privacy | Cost |
|---|---|---|---|---|
| `kokoro` | ~80 ms TTFA | Excellent | ✅ Local | Free |
| `edge` | ~120–200 ms | Good | ❌ Microsoft cloud | Free |
| `deepgram_aura` | ~150 ms | Very good | ❌ Deepgram cloud | API key |
| `piper` | ~60 ms | Decent | ✅ Local | Free |

### 1.4 Routing & LLM

| Variable | Default | Options | Description |
|---|---|---|---|
| `ENABLE_LAYA_ROUTER` | `true` | `true`, `false` | Enable Laya fast-path classification (~15–25 ms). Disable only for debugging. |
| `LLM_PROVIDER` | `cloudflare` | `cloudflare`, `local` | **Deprecated** — use `config/llm.yaml` instead. Only used if llm.yaml mode is not set. |
| `LLM_MODEL` | `@cf/meta/llama-3.1-8b-instruct` | — | **Deprecated** — see llm.yaml |
| `LOCAL_LLM_URL` | `http://localhost:11434` | — | Ollama base URL |
| `CLOUDFLARE_ACCOUNT_ID` | — | — | For BYOK mode via Cloudflare AI Gateway |
| `CLOUDFLARE_API_TOKEN` | — | — | For BYOK mode |

### 1.5 Email (Optional)

| Variable | Default | Description |
|---|---|---|
| `EMAIL_IMAP_HOST` | `imap.gmail.com` | IMAP server for reading email |
| `EMAIL_IMAP_PORT` | `993` | IMAP port (SSL) |
| `EMAIL_IMAP_SSL` | `true` | Use SSL for IMAP |
| `EMAIL_SMTP_HOST` | `smtp.gmail.com` | SMTP server for sending email |
| `EMAIL_SMTP_PORT` | `587` | SMTP port (STARTTLS) |
| `EMAIL_SMTP_STARTTLS` | `true` | Use STARTTLS for SMTP |
| `EMAIL_USERNAME` | — | Gmail address |
| `EMAIL_PASSWORD` | — | Gmail App Password (not your account password) |
| `EMAIL_FROM` | — | From address for outgoing email |

> [!NOTE]
> For Gmail, you must create an **App Password** at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). Your regular Gmail password will not work with IMAP/SMTP.

### 1.6 Storage Paths

| Variable | Default | Description |
|---|---|---|
| `MODELS_DIR` | `./models` | Root directory for local AI models (Laya, etc.) |
| `SQLITE_PATH` | `./data/poiesis.db` | Main application database |
| `CHROMA_PATH` | `./data/chroma` | ChromaDB vector store for memory |
| `SCREENSHOTS_PATH` | `./data/screenshots` | Screenshot captures directory |

### 1.7 Privacy & Security

| Variable | Default | Options | Description |
|---|---|---|---|
| `PRIVACY_MODE` | `balanced` | `privacy`, `balanced`, `intelligence` | Controls which providers are allowed (see Section 8) |
| `CREDENTIAL_BACKEND` | `env` | `env`, `keyring` | Where API keys are stored. `env` = `.env` file. `keyring` = OS keyring (more secure) |

### 1.8 System

| Variable | Default | Options | Description |
|---|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | Structlog output level |
| `DEV_MODE` | `false` | `true`, `false` | Enables additional debug traces in the voice pipeline |
| `USER_TIMEZONE` | `Asia/Kolkata` | Any IANA timezone | Used for natural time parsing and calendar display |
| `ACTIVE_MANAGER_SKIN` | `kairo` | Any skin ID | Which Manager skin to activate on startup |
| `ACTIVE_ORGANIZER_SKIN` | `kooki` | Any skin ID | Which Organizer skin to activate on startup |

---

## 2. LLM Provider Setup

Poiesis uses `config/llm.yaml` as the primary LLM configuration file. `.env` LLM variables are a fallback and deprecated for new setups.

### 2.1 `config/llm.yaml` Structure

```yaml
llm:
  # Active mode: "local" | "byok" | "cloud_subscription" | "auto"
  mode: "local"

  local:                          # Tier 1: Free, fully private
    provider_type: "openai_compat"
    base_url: "http://localhost:11434/v1"
    model: "qwen2.5:1.5b"
    api_key: "ollama"
    timeout: 30.0

  byok:                           # Tier 2: Bring Your Own Key
    provider_type: "openai_compat"
    base_url: "https://gateway.ai.cloudflare.com/v1/${CLOUDFLARE_ACCOUNT_ID}/${CLOUDFLARE_GATEWAY_SLUG}/openai"
    model: "gpt-4o-mini"
    api_key: "${USER_API_KEY}"
    timeout: 30.0

  cloud_subscription:             # Tier 3: Managed subscription
    provider_type: "openai_compat"
    base_url: "https://gateway.poiesis.ai/v1"
    model: "claude-3-5-sonnet"
    api_key: "${POIESIS_USER_SUBSCRIPTION_TOKEN}"
    timeout: 30.0

  fallback:
    enabled: true
    max_local_ttft_ms: 500.0      # Fall back to byok if local TTFT > 500ms
    fallback_to: "byok"
```

### 2.2 Choosing a Mode

| Mode | Cost | Privacy | Quality | When to Use |
|---|---|---|---|---|
| `local` | Free | ✅ Fully local | Good (1.5b) | Default — development, daily use |
| `byok` | Pay API | ❌ Key sent to provider | Excellent | When local quality is insufficient |
| `cloud_subscription` | Subscription | ❌ Managed cloud | Best | Future managed product tier |
| `auto` | Mixed | Mixed | Adaptive | Falls back automatically based on latency |

---

## 3. Ollama Setup (Local LLM)

> [!IMPORTANT]
> The Ollama **context-window fix is mandatory**. Without it, Ollama loads `qwen2.5:1.5b` at 32,768 token context (~2.1 GB RAM). Poiesis only needs 2,048 tokens. The fix cuts RAM usage to ~1.1 GB.

### 3.1 Install Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

### 3.2 Pull the Model

```bash
ollama pull qwen2.5:1.5b
```

### 3.3 Apply the Context-Window Fix (REQUIRED)

```bash
# Create a Modelfile clamping num_ctx to 2048
echo -e "FROM qwen2.5:1.5b\nPARAMETER num_ctx 2048" > /tmp/Modelfile

# Recreate the model definition with the override
ollama create qwen2.5:1.5b -f /tmp/Modelfile
```

### 3.4 Verify the Fix

```bash
# Start Ollama service (if not running)
ollama serve &

# Check the loaded model — context should show 2048
ollama ps
# Expected: qwen2.5:1.5b    ... 1.1 GB    2048
```

> [!CAUTION]
> If `ollama ps` shows context 32768 or RAM ~2.1 GB, the Modelfile fix did not apply. Re-run Step 3.3 and restart the Ollama service.

### 3.5 Alternative Models

```bash
# Larger model (installed, use for higher quality if VRAM permits)
ollama pull qwen3:4b

# To switch to qwen3:4b, update config/llm.yaml:
# model: "qwen3:4b"
# Then apply the context fix:
echo -e "FROM qwen3:4b\nPARAMETER num_ctx 2048" > /tmp/Modelfile
ollama create qwen3:4b -f /tmp/Modelfile
```

---

## 4. STT Provider Setup

### 4.1 Local (Moonshine — Default)

No API key required. The model downloads automatically on first run.

```bash
# Set in .env
STT_MODE=local
STT_LOCAL_PRIMARY=moonshine
STT_DEVICE=cpu
```

### 4.2 Cloud (Deepgram)

```bash
# Set in .env
STT_MODE=cloud
DEEPGRAM_API_KEY=your_key_here
```

Get a key at [console.deepgram.com](https://console.deepgram.com). Free tier includes 200 hours/month.

### 4.3 Auto Mode (Recommended for Production)

```bash
STT_MODE=auto
STT_LOCAL_PRIMARY=moonshine
DEEPGRAM_API_KEY=your_key_here   # Used as fallback if local fails
```

Auto mode tries local first. Falls back to cloud if the local model errors or is slow.

---

## 5. TTS Provider Setup

### 5.1 Kokoro (Default — Local, Best Quality)

No setup required. Kokoro runs locally with no internet connection needed.

```bash
TTS_PROVIDER=kokoro
```

### 5.2 Edge TTS (Cloud Free — Fallback)

No API key required. Uses Microsoft Edge's cloud TTS.

```bash
TTS_PROVIDER=edge
```

### 5.3 Deepgram Aura (Cloud Paid)

```bash
TTS_PROVIDER=deepgram_aura
DEEPGRAM_API_KEY=your_key_here
```

---

## 6. Laya Configuration (`config/laya.yaml`)

Laya is the fast-path classifier (~15–25 ms on CUDA). It decides route, intent, and direct-execution safety before the LLM sees anything.

```yaml
laya:
  enabled: false              # Master switch — overridden by ENABLE_LAYA_ROUTER env var
  model_name: "convaiinnovations/laya-typed-decisions"
  device: "cuda"              # cuda | cpu. GPU strongly recommended (~850 MB VRAM, 15-25ms)
  thresholds:
    route_confidence_min: 0.35           # Min confidence to trust route decision
    action_confidence_min: 0.35          # Min confidence to trust action decision
    direct_execute_confidence_min: 0.40  # Min confidence to skip LLM and execute directly
    speculative_execution_min: 0.45      # Threshold for pre-executing reads speculatively
    max_decision_entropy: 1.50           # Entropy ceiling; above this → fall back to LLM
  latency_budget_ms: 35.0    # If Laya exceeds this, log a warning
  policy:
    mutating_actions:         # These ALWAYS go through PolicyEngine, never direct-executed
      - "send_email"
      - "create_event"
      - "delete_task"
      - "create_task"
      - "complete_task"
    allow_speculative_reads:  # These can be pre-fetched while LLM is generating
      - "search_email"
      - "read_email"
      - "get_calendar"
      - "system_status"
      - "memory_recall"
      - "get_volume"
      - "get_brightness"
```

**After fine-tuning Laya** (see `docs/Tasks/laya-finetuning-runbook.md`), raise the thresholds:

```yaml
thresholds:
  route_confidence_min: 0.70
  action_confidence_min: 0.70
  direct_execute_confidence_min: 0.80
```

---

## 7. Credential Backend

### 7.1 `env` (Default)

API keys are read directly from `.env` or environment variables. Simple, suitable for development.

```bash
CREDENTIAL_BACKEND=env
```

### 7.2 `keyring` (Secure — Linux: GNOME Keyring / KWallet)

Keys are stored in the OS keyring. More secure — keys are never in plaintext files.

```bash
CREDENTIAL_BACKEND=keyring

# On first run, Poiesis will prompt you to store each key in the keyring.
# Or pre-populate via CLI:
python -c "import keyring; keyring.set_password('poiesis', 'DEEPGRAM_API_KEY', 'your-key')"
```

---

## 8. Privacy Mode

Privacy mode controls which providers are allowed to receive data.

| Mode | STT | LLM | TTS | Memory | Use Case |
|---|---|---|---|---|---|
| `privacy` | Local only | Local only (Ollama) | Local only (Kokoro/Piper) | Local ChromaDB only | Maximum privacy — zero network AI calls |
| `balanced` | Local preferred, cloud fallback | Local preferred, cloud if slow | Local preferred | Local ChromaDB | Default — best latency/privacy tradeoff |
| `intelligence` | Cloud preferred | Cloud preferred | Cloud preferred | Cloud-augmented | Best quality, lowest privacy |

In `privacy` mode, the app will refuse to start if it would need to make a network AI call and no local alternative is available.

---

## 9. Hardware & Memory Expectations

With the V1.1 optimizations applied (FP16 Laya + Ollama context clamp):

| Component | VRAM | RAM | Notes |
|---|---|---|---|
| Laya (FP16 CUDA) | ~850 MB | — | Was 1,607 MB FP32 before V1.1 fix |
| Ollama `qwen2.5:1.5b` (2048 ctx) | — | ~1.1 GB | Was 2.1 GB at 32k ctx before fix |
| ChromaDB | — | ~150 MB | In-process |
| **Total** | **~850 MB VRAM** | **~1.5–2 GB RAM** | Fits RTX 4050 (6 GB) comfortably |

If you disable Laya (`ENABLE_LAYA_ROUTER=false`), Laya is not loaded and VRAM drops to ~0.

---

## 10. Running the App

### All Modes

| Goal | Command |
|---|---|
| Voice mode — laptop speakers | `uv run poiesis --no-barge-in` |
| Voice mode — headphones (full duplex) | `uv run poiesis` |
| Text REPL (no mic) | `uv run poiesis --text` |
| Text REPL + debug traces | `uv run poiesis --text --debug` |
| API server + HUD backend (laptop speakers) | `uv run poiesis --api --no-barge-in` |
| API server + HUD backend (headphones) | `uv run poiesis --api` |
| API server, text-only (no mic) | `uv run poiesis --api --no-voice` |
| API on custom port | `uv run poiesis --api --port 8001` |
| Desktop HUD (Tauri) | `cargo tauri dev` |
| Browser web preview | `npm --prefix ui run dev` (then open `http://localhost:1420`) |
| Production desktop build | `cargo tauri build` |
| Verbose logging | `LOG_LEVEL=DEBUG uv run poiesis --api --debug` |

### Linux Prerequisites for Tauri HUD

```bash
sudo apt update && sudo apt install -y \
  libwebkit2gtk-4.1-dev \
  build-essential curl wget file \
  libssl-dev libgtk-3-dev \
  libayatana-appindicator3-dev \
  librsvg2-dev

npm --prefix ui install
```

---

## 11. Running the Test Suite

```bash
# Full test suite
uv run pytest

# Specific test file
uv run pytest tests/test_evaluation.py -v

# With output capture disabled (shows structlog output)
uv run pytest -s

# Run only fast tests (skip hardware-dependent tests)
uv run pytest -m "not hardware"
```

> [!NOTE]
> The test suite requires Ollama to be running with `qwen2.5:1.5b` loaded. The evaluation tests use the full `PoiesisApp` stack. Expected runtime: ~15–20 seconds for 5 evaluation tests.
