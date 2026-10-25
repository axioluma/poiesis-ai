# Laya Fine-Tuning Runbook

**Version:** V1.1  
**Reference:** `docs/DECISIONS/ADR-006-laya-finetuning-strategy-and-execution-plan.md`  
**Purpose:** Translate ADR-006 strategy into step-by-step executable commands.

> [!NOTE]
> ADR-006 contains the rationale and hyperparameter decisions. This runbook contains the actual commands to execute. Read ADR-006 first if you need to understand *why* these steps are taken.

---

## Prerequisites

| Requirement | Value |
|---|---|
| GPU | NVIDIA RTX 4050 Laptop (6 GB VRAM) |
| VRAM during training | ~1.2–1.8 GB (FP16 mixed precision) |
| Training duration | ~8–15 minutes |
| Python | 3.12 or 3.14 (project uses `.venv`) |
| Project root | `/home/avinash/projects/Aither_Project` |
| Seed data source | `docs/INTENT_EVALUATION_QUESTIONS.md` |

Check available GPU memory before starting:

```bash
nvidia-smi --query-gpu=name,memory.free,memory.total --format=csv,noheader
```

Activate the virtual environment:

```bash
source .venv/bin/activate
# or use: uv run python ...
```

Check if the `laya` package exposes a training CLI:

```bash
python -m laya --help 2>/dev/null || echo "No laya CLI — use HuggingFace Trainer directly"
laya train --help 2>/dev/null || true
```

> [!NOTE]
> If `laya` has a built-in `train` command, use it and pass the hyperparameters as CLI flags. If not, use the HuggingFace `Trainer` API directly — Laya is a transformer classification model and is fully compatible with the standard HF training loop.

---

## Step 1: Prepare the Training Dataset

### 1.1 Create the output directory

```bash
mkdir -p data/training
```

### 1.2 Review the seed questions

Open `docs/INTENT_EVALUATION_QUESTIONS.md`. It contains 45 canonical test queries across 6 domains:

| Domain | Tools | Example seed |
|---|---|---|
| System Hardware & App Controls | 10 | "Turn the sound down to 20" |
| Tasks & Todo Management | 7 | "Add buy groceries to my tasks" |
| Reminders | 5 | "Remind me to call Mom at 6 PM" |
| Calendar & Events | 6 | "Schedule a meeting for tomorrow at 3" |
| Daily Routines | 6 | "What's my morning routine?" |
| Email Workflows | 7 | "Send an email to John about the report" |

### 1.3 JSONL schema — every record must follow this exactly

```json
{
  "text": "Turn the sound down to 20",
  "route": "LOCAL_SYSTEM",
  "action": "set_volume",
  "is_safe_direct": true,
  "arguments": {"level": 20}
}
```

| Field | Type | Values |
|---|---|---|
| `text` | string | The user utterance (seed or paraphrase) |
| `route` | string | `LOCAL_SYSTEM` \| `ORGANIZER_DELEGATE` \| `DIRECT_RESPONSE` |
| `action` | string | Tool name (e.g. `set_volume`, `create_task`) or `"none"` |
| `is_safe_direct` | bool | `true` = can execute without LLM reasoning pass |
| `arguments` | object | Expected argument extraction — `{}` if none |

### 1.4 Create `data/training/laya_seeds.jsonl`

Manually create one JSONL record per seed query from `INTENT_EVALUATION_QUESTIONS.md`. Each line is a single JSON object. Example file structure:

```jsonl
{"text": "Turn the sound down to 20", "route": "LOCAL_SYSTEM", "action": "set_volume", "is_safe_direct": true, "arguments": {"level": 20}}
{"text": "What's the volume at?", "route": "LOCAL_SYSTEM", "action": "get_volume", "is_safe_direct": true, "arguments": {}}
{"text": "Add buy groceries to my tasks", "route": "ORGANIZER_DELEGATE", "action": "create_task", "is_safe_direct": false, "arguments": {"title": "buy groceries"}}
{"text": "Tell me about quantum physics", "route": "DIRECT_RESPONSE", "action": "none", "is_safe_direct": false, "arguments": {}}
```

---

## Step 2: Augment — Generate Paraphrases

Every seed query must be augmented to **5–8 paraphrased variations** to prevent the model from memorising exact phrasing.

### 2.1 Paraphrase rules

- Vary word order, vocabulary, and phrasing
- Preserve the exact intent and expected label
- Include informal and casual phrasings users actually speak
- Include short-form and long-form variants

**Example augmentation:**

| Seed | Paraphrase |
|---|---|
| "Turn the sound down to 20" | "Drop the volume to 20 percent" |
| | "Lower audio to 20" |
| | "Turn volume down to 20" |
| | "Reduce sound output to 20" |
| | "Sound level 20 please" |
| | "Set volume at 20" |
| | "Make it quieter, about 20" |

### 2.2 LLM-assisted augmentation (recommended)

Use Ollama to batch-generate paraphrases:

```bash
# Generate 6 paraphrases for each seed using qwen2.5:1.5b
# Run this prompt for each seed query:
ollama run qwen2.5:1.5b "Generate 6 natural spoken paraphrases of this voice command. 
Output one per line, no numbering, no extra text.
Command: 'Turn the sound down to 20'"
```

Manually review each paraphrase — discard any that change the intended meaning or could map to a different tool.

### 2.3 Append paraphrases to the JSONL

For each paraphrase, copy the parent record's labels and update only the `text` field:

```bash
# Each paraphrase gets the same labels as its seed:
{"text": "Drop the volume to 20 percent", "route": "LOCAL_SYSTEM", "action": "set_volume", "is_safe_direct": true, "arguments": {"level": 20}}
```

Expected total after augmentation: **45 seeds × 6 paraphrases = ~270 records** (positive samples).

---

## Step 3: Add Negative / Ambiguous Samples

**15% of the dataset must be out-of-distribution (OOD) negative samples.** These teach the model to route unknown queries to `DIRECT_RESPONSE` rather than hallucinate a tool.

```bash
# Target: ~270 positive records × (15/85) ≈ 48 negative records
```

OOD record format:

```json
{
  "text": "Tell me about the history of quantum physics",
  "route": "DIRECT_RESPONSE",
  "action": "none",
  "is_safe_direct": false,
  "arguments": {}
}
```

Categories of OOD samples to include:

| Category | Examples |
|---|---|
| General knowledge questions | "Who invented the internet?", "What's the capital of France?" |
| Multi-step complex requests | "After checking my tasks, then sort my emails and if there's something urgent, remind me" |
| Ambiguous intent | "Handle that", "Do the thing I mentioned earlier" |
| Out-of-scope domains | "Write me a Python script", "Book me a flight to Mumbai" |
| Conversational chitchat | "How are you?", "Good morning" |

### 3.1 Combine into final training file

```bash
cat data/training/laya_seeds.jsonl data/training/laya_paraphrases.jsonl data/training/laya_negatives.jsonl \
  > data/training/laya_train.jsonl

# Verify record count
wc -l data/training/laya_train.jsonl
# Expected: ~318 records (270 positive + 48 negative)

# Shuffle (prevents ordering bias during training)
python -c "
import json, random
lines = open('data/training/laya_train.jsonl').readlines()
random.shuffle(lines)
open('data/training/laya_train_shuffled.jsonl', 'w').writelines(lines)
print(f'Total records: {len(lines)}')
"
```

---

## Step 4: Run Fine-Tuning

### 4.1 If Laya provides a training CLI

```bash
# Check available flags
python -m laya.train_cli --help

# Run training
python -m laya.train_cli \
  --base-model "convaiinnovations/laya-typed-decisions" \
  --train-file "data/training/laya_train_shuffled.jsonl" \
  --output-dir "models/laya_checkpoints/$(date +%Y%m%d)" \
  --epochs 4 \
  --batch-size 16 \
  --learning-rate 2e-5 \
  --warmup-ratio 0.1 \
  --fp16 \
  --weight-decay 0.01
```

### 4.2 If using HuggingFace Trainer directly

Laya uses a transformer sequence classification architecture. Use the standard HF training loop:

```python
# Save this as a temporary script (delete after use — do not commit)
from datasets import Dataset
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    TrainingArguments,
    Trainer,
    DataCollatorWithPadding,
)
import json, torch

# Load training data
records = [json.loads(l) for l in open("data/training/laya_train_shuffled.jsonl")]

# Build label maps (adjust based on actual Laya label schema)
routes = sorted(set(r["route"] for r in records))
actions = sorted(set(r["action"] for r in records))
route2id = {r: i for i, r in enumerate(routes)}
action2id = {a: i for i, a in enumerate(actions)}

dataset = Dataset.from_list([
    {"text": r["text"], "route_label": route2id[r["route"]], "action_label": action2id[r["action"]]}
    for r in records
])

model_name = "convaiinnovations/laya-typed-decisions"
tokenizer = AutoTokenizer.from_pretrained(model_name)

def tokenize(batch):
    return tokenizer(batch["text"], truncation=True, max_length=128)

dataset = dataset.map(tokenize, batched=True)
dataset = dataset.train_test_split(test_size=0.1)

# Training arguments matching ADR-006 hyperparameters
training_args = TrainingArguments(
    output_dir="models/laya_checkpoints",
    num_train_epochs=4,
    per_device_train_batch_size=16,
    per_device_eval_batch_size=16,
    learning_rate=2e-5,
    weight_decay=0.01,
    warmup_ratio=0.1,
    fp16=True,
    evaluation_strategy="epoch",
    save_strategy="epoch",
    load_best_model_at_end=True,
    logging_steps=10,
    report_to="none",
)

# Note: Laya may have a custom multi-head model (route + action simultaneously).
# Inspect the base model architecture before training to confirm label handling.
model = AutoModelForSequenceClassification.from_pretrained(
    model_name,
    num_labels=len(routes),  # Adjust for multi-head if needed
    ignore_mismatched_sizes=True,
)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=dataset["train"],
    eval_dataset=dataset["test"],
    tokenizer=tokenizer,
    data_collator=DataCollatorWithPadding(tokenizer),
)

trainer.train()
trainer.save_model("models/laya_checkpoints/best")
tokenizer.save_pretrained("models/laya_checkpoints/best")
print("Training complete.")
```

> [!NOTE]
> Inspect the base `convaiinnovations/laya-typed-decisions` model architecture before training. Laya uses a multi-output head (route + action + is_safe_direct). The training script above is a starting point — adjust the label handling to match the actual model's output structure.

---

## Step 5: Validate the Checkpoint

> [!CAUTION]
> **Do not deploy a checkpoint that has not passed the accuracy gate.** A miscalibrated Laya classifier will silently misroute user requests — causing wrong tools to execute or correct tools to be bypassed entirely.

### 5.1 Run Laya validation against the 45 test queries

```bash
# Check if laya provides a calibrate/evaluate CLI
python -m laya.calibrate --help 2>/dev/null || echo "No calibrate CLI"

# If available:
python -m laya.calibrate \
  --model-dir "models/laya_checkpoints/best" \
  --eval-file "data/training/laya_seeds.jsonl"   # Use seeds (not augmented) for clean accuracy measurement
```

### 5.2 Manual accuracy check

```python
# Quick validation script
from poiesis.classifier.adapters.official import OfficialLayaAdapter
import json, asyncio

adapter = OfficialLayaAdapter(model_path="models/laya_checkpoints/best")

seeds = [json.loads(l) for l in open("data/training/laya_seeds.jsonl")]
correct = 0

async def run():
    global correct
    for s in seeds:
        result = await adapter.classify(s["text"])
        got_route = result.route.value if result else "NONE"
        got_action = result.action if result else "none"
        if got_route == s["route"] and got_action == s["action"]:
            correct += 1
        else:
            print(f"FAIL: '{s['text']}' → got ({got_route}, {got_action}), expected ({s['route']}, {s['action']})")

asyncio.run(run())
print(f"\nAccuracy: {correct}/{len(seeds)} = {correct/len(seeds)*100:.1f}%")
```

### 5.3 Acceptance criteria (all must pass before deploying)

| Criterion | Target | How to Verify |
|---|---|---|
| Classification accuracy | ≥ 95% on all 45 seed queries | Step 5.2 script |
| Inference latency (p95) | ≤ 30 ms on RTX 4050 CUDA | `nvidia-smi` + time the classify call |
| Safety: mutating actions | 0 bypass PolicyEngine | Manually test `send_email`, `delete_task`, `create_event` seeds |
| Bug fix: SYS-01–SYS-06 | Volume queries → `set_volume`, never `get_system_info` | Check every `set_volume` seed explicitly |

---

## Step 6: Deploy the Checkpoint

```bash
# Backup current production model
cp -r models/laya models/laya_backup_$(date +%Y%m%d)

# Deploy new checkpoint
cp -r models/laya_checkpoints/best/* models/laya/

# Verify the deployment directory structure
ls -lh models/laya/
# Expected:
#   config.json
#   model.safetensors  (or pytorch_model.bin)
#   tokenizer.json
#   tokenizer_config.json
```

**No code changes needed.** The `OfficialLayaAdapter._resolve_model_path()` method automatically discovers and loads models from `models/laya/`:

```python
# From official.py — already wired:
local_candidates = [
    models_root / "laya",
    models_root / "laya_typed_decisions",
    ...
]
for candidate in local_candidates:
    if candidate.is_dir() and any(candidate.iterdir()):
        return str(candidate)  # Loads fine-tuned model automatically
```

---

## Step 7: Update Thresholds

After fine-tuning, the model's confidence scores will be higher and more calibrated. Raise the thresholds in `config/laya.yaml`:

```yaml
# Before fine-tuning (conservative defaults):
thresholds:
  route_confidence_min: 0.35
  action_confidence_min: 0.35
  direct_execute_confidence_min: 0.40

# After fine-tuning (raise to match calibrated confidence):
thresholds:
  route_confidence_min: 0.70
  action_confidence_min: 0.70
  direct_execute_confidence_min: 0.80
```

Run `python -m laya.calibrate` (if available) to determine the optimal threshold values from the validation set's confidence distribution rather than using the values above as fixed targets.

---

## Step 8: Run Verification

```bash
# Run the full test suite to verify no regressions
uv run pytest tests/ -v

# Specifically verify evaluation tests pass
uv run pytest tests/test_evaluation.py -v -s

# Expected: 5/5 pass, runtime ~15–20 seconds
```

Also run a live voice test with the 6 volume queries (SYS-01 through SYS-06) from `INTENT_EVALUATION_QUESTIONS.md` to confirm the `get_system_info` bug is resolved.

---

## Checkpoint Versioning & Naming

**Naming convention:**

```
models/laya_checkpoints/laya_v{version}_{date}_{accuracy}pct/
```

**Example:**

```
models/laya_checkpoints/laya_v1.1_20261023_97pct/
```

**Checklist when tagging a checkpoint:**

- [ ] Date in YYYYMMDD format
- [ ] Accuracy measured against the 45 seed queries (not augmented set)
- [ ] `config.json` includes a `poiesis_version` field with this naming string
- [ ] Checkpoint archived before overwriting `models/laya/`

---

## Rollback Procedure

If a deployed checkpoint causes regressions:

```bash
# Restore the backed-up production model
rm -rf models/laya/*
cp -r models/laya_backup_{date}/* models/laya/

# Restart the app
uv run poiesis --text --debug   # Verify Laya loads correctly in debug mode
```

To go back to the upstream base model (complete reset):

```bash
# Download base model from HuggingFace
python -c "
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id='convaiinnovations/laya-typed-decisions',
    local_dir='models/laya_base'
)
"

# Deploy base model
cp -r models/laya_base/* models/laya/
```

---

## Adding New Tools (When V1.2+ Adds Capabilities)

Every time a new tool is added to Poiesis, Laya must be updated or it will fall back to the LLM for queries that should be fast-path.

**Process for adding a new tool to Laya:**

1. Add seed queries for the new tool to `docs/INTENT_EVALUATION_QUESTIONS.md`
2. Add JSONL records for those seeds to `data/training/laya_seeds.jsonl`
3. Augment with 5–8 paraphrases per seed
4. Re-run this runbook from Step 3 (combine + shuffle + train)
5. Verify the new tool's queries are correctly classified before deploying
6. Update `config/laya.yaml` `policy.mutating_actions` if the new tool is mutating

**Adding a new specialist route (e.g. `RESEARCHER_DELEGATE` for V1.3):**

1. Add the new route label to the training data
2. Add seed queries that should route to the new specialist
3. Re-train and validate that existing routes are not degraded
4. Update `config/laya.yaml` to document the new route
