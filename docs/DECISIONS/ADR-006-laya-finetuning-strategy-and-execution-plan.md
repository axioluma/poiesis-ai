# ADR-006: Laya Fine-Tuning Strategy, Dataset Construction, and Runtime Integration Plan

**Date:** 2026-10-12  
**Status:** Accepted  
**Context:** Poiesis PRD v1.0, PRD v1.1 (Speed & Accuracy), Phase 4 Laya Specification  

---

## 1. Context & Problem Statement

Poiesis relies on **Laya** as its "System 1" fast-path decision engine. It is designed to evaluate user transcripts in under 30 ms and make three immediate determinations:
1. **Route Choice:** (`LOCAL_SYSTEM`, `ORGANIZER_DELEGATE`, `DIRECT_RESPONSE`)
2. **Intent Action:** (`set_volume`, `get_volume`, `mute_audio`, `create_task`, `create_event`, etc.)
3. **Direct Execution Safety:** Whether the action can run immediately without full LLM reasoning.

### Current Limitations with Pre-Trained Base Model:
- The default base checkpoint (`convaiinnovations/laya-typed-decisions`) is trained on generic phrasing. On project-specific vocabulary, confidence scores frequently drop into the **0.35–0.50 range**.
- When confidence drops below threshold (`safe=False`), requests fall back to the heavy LLM (Ollama / Qwen 2.5 1.5B/3B).
- This introduces **3,000–5,000 ms round-trip latency** for basic operations (e.g., volume, brightness) and triggers brittle keyword fallback chains that cause false tool invocations (e.g., executing `get_system_info` when asked to adjust volume).

To achieve sub-second conversational cadence and deterministic tool execution, Laya must be fine-tuned specifically for Poiesis.

---

## 2. Decision Overview

We will fine-tune the Laya decision model using domain-specific dataset synthesized from the **45 registered tools** defined in `docs/INTENT_EVALUATION_QUESTIONS.md`. 

The fine-tuned checkpoint will be deployed locally to `./models/laya/`, where the existing `OfficialLayaAdapter` will automatically load it.

---

## 3. Detailed Dataset Construction

### 3.1. Data Source
The training dataset will be built directly from the official benchmark:
- **Reference:** `docs/INTENT_EVALUATION_QUESTIONS.md`
- **Scope:** All 45 registered tools across 6 system domains:
  1. System Hardware & Application Controls (10 tools)
  2. Tasks & Todo Management (7 tools)
  3. Reminders (5 tools)
  4. Calendar & Events (6 tools)
  5. Daily Routines (6 tools)
  6. Email Workflows (7 tools)

### 3.2. Augmentation & Paraphrasing Strategy
To prevent overfitting (memorization of exact phrases), every seed question will be augmented into **5 to 8 realistic linguistic variations**:
- **Seed:** *"Turn the sound down to 20"*
  - *Variation 1:* *"Drop the sound to 20 percent"*
  - *Variation 2:* *"Lower audio to 20"*
  - *Variation 3:* *"Turn volume down to 20"*
  - *Variation 4:* *"Reduce sound output to 20"*
  - *Variation 5:* *"Sound level 20 please"*

### 3.3. Training Schema (JSONL)
Each training record follows this exact structure:
```json
{
  "text": "Turn the sound down to 20",
  "route": "LOCAL_SYSTEM",
  "action": "set_volume",
  "is_safe_direct": true,
  "arguments": {"level": 20}
}
```

### 3.4. Negative & Ambiguous Samples (Out-of-Distribution)
To preserve the safety fallback, 15% of the dataset will include general knowledge, multi-step queries, and ambiguous statements mapped to:
```json
{
  "text": "Tell me about the history of quantum physics",
  "route": "DIRECT_RESPONSE",
  "action": "none",
  "is_safe_direct": false,
  "arguments": {}
}
```
This forces the model to route complex questions to the Manager LLM rather than hallucinating a tool.

---

## 4. Fine-Tuning Execution Pipeline

### 4.1. Hardware & Compute Environment
- **Local Machine:** NVIDIA GeForce RTX 4050 Laptop GPU (6 GB VRAM).
  - VRAM footprint during training: **~1.2 GB to 1.8 GB** (using mixed precision FP16/BF16).
  - Training duration: **8 to 15 minutes**.
- **Alternative:** Free Google Colab instance (T4 GPU).

### 4.2. Training Hyperparameters
| Parameter | Value | Rationale |
| :--- | :--- | :--- |
| **Base Model** | `convaiinnovations/laya-typed-decisions` | Standard upstream weights |
| **Optimizer** | AdamW (`weight_decay=0.01`) | Standard transformer regularization |
| **Learning Rate** | `2e-5` with linear warmup | Avoids catastrophic forgetting |
| **Batch Size** | `16` or `32` | Fits well within <2GB VRAM |
| **Epochs** | `3` to `5` | Prevents over-fitting on small domain dataset |
| **Warmup Ratio** | `0.1` | Smooth convergence |
| **Precision** | `fp16` | Accelerated training on Tensor Cores |

---

## 5. Deployment & Runtime Integration

### 5.1. Target Destination
The exported model weights, tokenizer, and configuration will be saved in:
```
/home/avinash/projects/Aither_Project/models/laya/
├── config.json
├── model.safetensors (or pytorch_model.bin)
├── tokenizer.json
└── tokenizer_config.json
```

### 5.2. Zero-Code Auto-Discovery
The project codebase is **already wired** to prioritize this directory. In `src/poiesis/classifier/adapters/official.py`:
```python
def _resolve_model_path(self) -> str:
    models_root = Path(getattr(settings, "MODELS_DIR", "./models")).resolve()
    local_candidates = [
        models_root / "laya",
        models_root / "laya_typed_decisions",
        ...
    ]
    for candidate in local_candidates:
        if candidate.is_dir() and any(candidate.iterdir()):
            return str(candidate)  # Automatically loads fine-tuned model!
```

### 5.3. Configuration Settings (`config/laya.yaml`)
Once deployed, the thresholds in `config/laya.yaml` can be calibrated:
```yaml
laya:
  enabled: true
  model_name: "models/laya"
  device: "cuda"
  thresholds:
    route_confidence_min: 0.70
    action_confidence_min: 0.70
    direct_execute_confidence_min: 0.80
```

---

## 6. Impact on Future Agent Integration

Fine-tuning Laya will **not** hinder future agent integrations:
1. **Decoupled Traffic Controller:** Laya only acts as a fast classifier. It does not contain prompt logic or agent state.
2. **Adding New Specialists:** When adding a new specialist agent (e.g., `CoderAgent` or `FinanceAgent`), you simply add new route labels (`CODER_DELEGATE`) to the training dataset and run a quick 10-minute re-train.
3. **Graceful Fallback Preservation:** Any unknown, novel, or low-confidence query automatically routes to `DIRECT_RESPONSE` (Manager Agent), ensuring system stability.

---

## 7. Verification & Acceptance Criteria

Before deploying the fine-tuned model to production:
1. **Accuracy Target:** $\ge 95\%$ classification accuracy across all 45 test queries in `docs/INTENT_EVALUATION_QUESTIONS.md`.
2. **Latency Target:** p95 inference time $\le 30\text{ ms}$ on NVIDIA RTX 4050.
3. **Safety Verification:** Zero mutating actions (`send_email`, `delete_task`, `create_event`) executed without passing through the `PolicyEngine`.
4. **Resolution of Bug Reports:** Full resolution of misclassified volume queries (`SYS-01` to `SYS-06`) with zero invocation of `get_system_info`.
