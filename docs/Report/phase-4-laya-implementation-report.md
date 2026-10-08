# Phase 4 — Laya Typed Choice Decision Engine & Fast-Path Router

## Status

This document is the consolidated implementation specification and review report for integrating Laya into the Poiesis voice pipeline.

**Purpose:** Add a low-latency local decision layer that classifies voice requests before the LLM, routes safe requests directly, enables strictly controlled read-only speculation, and falls back transparently to Kairo.

**Recommended status:** Approved after the corrections in this document are applied.

---

## 1. Executive summary

The proposed Phase 4 architecture is conceptually correct, but several implementation details must be corrected before development:

1. Use a real Laya adapter rather than assuming a generic ONNX classifier interface.
2. Batch typed questions when the selected Laya runtime supports batching; separate calls are not one forward pass.
3. Add an explicit action/intent field. A route such as `LOCAL_SYSTEM` is too broad for safe execution.
4. Treat model-produced execution policy as a recommendation, not authorization.
5. Keep authorization in a deterministic policy engine.
6. Track speculative work by `turn_id` and transcript revision.
7. Extract and validate command arguments before local execution.
8. Define the `<40 ms` goal as a measured p95 target for specific hardware, runtime, input length, and question count.
9. Verify the exact Laya checkpoint, tokenizer, ONNX export, output format, and calibration files.
10. Add high-entropy, model-timeout, malformed-output, and argument-parser failure tests.

The final authority boundary must be:

```text
Laya decides → schema validates → policy authorizes → parser validates arguments → executor acts
```

Laya must never directly execute destructive or mutating operations.

---

## 2. Goal and scope

### Goal

Implement Laya as a feature-flagged, low-latency typed-choice decision layer that:

- Bypasses the LLM for safe local system actions.
- Routes organizer requests directly to Kooki.
- Routes pure memory recall to the memory service.
- Produces fillers and vocal events early when appropriate.
- Permits only safe, idempotent read-only speculation.
- Cancels stale speculative work.
- Falls back to Kairo when confidence is low, output is invalid, the model fails, or the request is ambiguous.

### In scope

- Typed route and action decisions.
- Pydantic decision schemas.
- Model adapter abstraction.
- Optional ONNX runtime implementation.
- Configuration and thresholds.
- Safety and authorization policy.
- Transcript lifecycle handling.
- Kairo, Kooki, memory, local-system, and filler integration.
- Speculation cancellation.
- Observability and evaluation.
- Unit, integration, and safety tests.

### Out of scope

- Replacing STT.
- Replacing Kooki's argument extraction and tool execution.
- Replacing Kairo for general reasoning.
- Replacing confirmation flows.
- Letting Laya perform API calls directly.
- Executing arbitrary commands from raw model output.

---

## 3. Existing architecture assumptions

The system contains:

- **STT:** Converts speech into interim, stable, and final transcripts.
- **Laya:** Fast typed-decision classifier and router.
- **Kairo:** Manager/orchestrator fallback.
- **Kooki:** Organizer/tool agent.
- **Memory service:** Long-term memory retrieval and storage.
- **Local system handler:** Audio, playback, sleep, privacy, and device controls.
- **TTS/audio layer:** Fillers, earcons, and final speech.
- **Policy engine:** Deterministic safety and authorization layer.
- **Event bus:** Asynchronous filler, earcon, telemetry, and lifecycle events.

The existing Kairo path must remain available as an immediate rollback path.

---

## 4. Architectural invariants

### Invariant 1 — Feature-flagged deployment

Laya is disabled by default:

```text
ENABLE_LAYA_ROUTER=false
```

When disabled, final transcripts follow the existing Kairo path.

### Invariant 2 — Deterministic fallback

If the feature flag is disabled, model inference fails, output validation fails, confidence is low, entropy is high, or the request is unsupported, route to Kairo.

### Invariant 3 — Transcript lifecycle

The system must distinguish:

- `INTERIM`: Partial and unstable transcript. Classification may warm clients, but it cannot execute actions.
- `STABLE`: Confirmed prefix. Only configured idempotent read-only speculation is allowed.
- `FINAL`: Speech ended and transcript endpointed. Reclassify before dispatching.

### Invariant 4 — Typed questions

Laya receives a state and typed choice questions. Do not treat it as a keyword matcher or a generic sentence-embedding classifier.

### Invariant 5 — Structured internal decision

Raw model output must be converted into a validated Pydantic `ClassificationDecision` before reaching downstream code.

### Invariant 6 — No direct side effects

The Laya adapter may only return decisions. It must not send email, create events, delete records, write memory, change permissions, or call external tools.

### Invariant 7 — Separate policy engine

A deterministic policy engine independently decides whether a request can execute, speculate, require confirmation, or fall back.

### Invariant 8 — Direct local routing

Only narrowly defined local actions may bypass the LLM, and only after final-stage classification, policy approval, and argument validation.

### Invariant 9 — Direct Kooki routing

Supported organizer requests may bypass Kairo deliberation, but Kooki must still validate arguments, permissions, tool availability, and confirmation requirements.

### Invariant 10 — Direct memory routing

Pure memory recall may route to the memory service. Memory writes and deletes remain mutating operations.

### Invariant 11 — Read-only speculation

Speculation is allowed only for configured idempotent reads.

### Invariant 12 — Cancellable speculation

Every speculative task must be tied to `turn_id`, transcript revision, and a cancellation token.

### Invariant 13 — Vocal event interface

Fillers and earcons must be emitted as cancellable asynchronous events, not hard-coded direct speech calls inside the classifier.

### Invariant 14 — Telemetry

Track inference latency, token/input length, probabilities, entropy, route, action, policy result, speculation lifecycle, and final outcome.

### Invariant 15 — Test matrix

The implementation requires unit, integration, safety-boundary, fallback, lifecycle, and cancellation tests.

### Invariant 16 — Centralized configuration

Taxonomies, option descriptions, thresholds, stage permissions, and action policies live in `config/laya.yaml`.

### Invariant 17 — No hardcoded thresholds

Production confidence and entropy cutoffs must be injected from configuration.

### Invariant 18 — Mutation guardrail

No send, create, update, delete, purchase, submit, share, permission change, or memory write can execute without policy approval and the required confirmation.

### Invariant 19 — Low-confidence fail-safe

Ambiguous or sub-threshold decisions route to Kairo rather than being guessed.

---

## 5. Important design correction: route is not action

The original route classes are a useful first layer:

```python
class RouteChoice(str, Enum):
    LOCAL_SYSTEM = "LOCAL_SYSTEM"
    KOOKI_ORGANIZER = "KOOKI_ORGANIZER"
    MEMORY_RECALL = "MEMORY_RECALL"
    KAIRO_FALLBACK = "KAIRO_FALLBACK"
```

However, these routes are too broad for execution. For example, `LOCAL_SYSTEM` could mean volume control, privacy mode, or cancellation. These actions have different safety and argument rules.

Add a second typed decision:

```python
class IntentAction(str, Enum):
    SET_VOLUME = "set_volume"
    MUTE_AUDIO = "mute_audio"
    PAUSE_PLAYBACK = "pause_playback"
    RESUME_PLAYBACK = "resume_playback"
    STOP_PLAYBACK = "stop_playback"
    CANCEL_TURN = "cancel_turn"
    SLEEP_MODE = "sleep_mode"
    PRIVACY_MODE = "privacy_mode"
    SYSTEM_STATUS = "system_status"

    GET_CALENDAR = "get_calendar"
    CREATE_EVENT = "create_event"
    UPDATE_EVENT = "update_event"
    DELETE_EVENT = "delete_event"
    SEARCH_EMAIL = "search_email"
    READ_EMAIL = "read_email"
    SEND_EMAIL = "send_email"
    CREATE_REMINDER = "create_reminder"
    DELETE_REMINDER = "delete_reminder"
    CREATE_TASK = "create_task"
    COMPLETE_TASK = "complete_task"
    DELETE_TASK = "delete_task"
    SET_TIMER = "set_timer"

    MEMORY_RECALL = "memory_recall"
    WRITE_MEMORY = "write_memory"
    DELETE_MEMORY = "delete_memory"

    GENERAL = "general"
    UNKNOWN = "unknown"
```

The route answers **where** the request should go. The action answers **what** operation is requested.

---

## 6. Recommended project structure

```text
src/poiesis/
├── classifier/
│   ├── __init__.py
│   ├── schemas.py
│   ├── laya.py                 # Laya service/orchestration layer
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── base.py             # Adapter protocol
│   │   ├── official.py         # Supported Laya package adapter
│   │   ├── onnx.py             # Verified ONNX adapter
│   │   └── fake.py             # Tests
│   ├── policy.py
│   ├── interrupts.py
│   ├── speculation.py
│   └── normalization.py
├── config/
│   └── laya.py
├── voice/
│   └── pipeline.py
├── events/
│   └── vocal.py
└── parsing/
    ├── system_commands.py
    ├── durations.py
    └── temporal.py

config/
└── laya.yaml

models/
└── README.md                   # Exact model/export instructions

tests/
├── classifier/
│   ├── test_schemas.py
│   ├── test_adapter.py
│   ├── test_laya_choices.py
│   ├── test_policy.py
│   ├── test_fallback.py
│   ├── test_speculation_cancellation.py
│   └── test_interrupts.py
├── voice/
│   └── test_pipeline_laya.py
└── fixtures/
    └── laya_golden_outputs.json
```

---

## 7. Typed schemas

Create `src/poiesis/classifier/schemas.py`.

```python
from enum import Enum
from pydantic import BaseModel, Field


class TranscriptStage(str, Enum):
    INTERIM = "interim"
    STABLE = "stable"
    FINAL = "final"


class RouteChoice(str, Enum):
    LOCAL_SYSTEM = "LOCAL_SYSTEM"
    KOOKI_ORGANIZER = "KOOKI_ORGANIZER"
    MEMORY_RECALL = "MEMORY_RECALL"
    KAIRO_FALLBACK = "KAIRO_FALLBACK"


class IntentAction(str, Enum):
    SET_VOLUME = "set_volume"
    MUTE_AUDIO = "mute_audio"
    PAUSE_PLAYBACK = "pause_playback"
    RESUME_PLAYBACK = "resume_playback"
    STOP_PLAYBACK = "stop_playback"
    CANCEL_TURN = "cancel_turn"
    SLEEP_MODE = "sleep_mode"
    PRIVACY_MODE = "privacy_mode"
    SYSTEM_STATUS = "system_status"

    GET_CALENDAR = "get_calendar"
    CREATE_EVENT = "create_event"
    UPDATE_EVENT = "update_event"
    DELETE_EVENT = "delete_event"
    SEARCH_EMAIL = "search_email"
    READ_EMAIL = "read_email"
    SEND_EMAIL = "send_email"
    CREATE_REMINDER = "create_reminder"
    DELETE_REMINDER = "delete_reminder"
    CREATE_TASK = "create_task"
    COMPLETE_TASK = "complete_task"
    DELETE_TASK = "delete_task"
    SET_TIMER = "set_timer"

    MEMORY_RECALL = "memory_recall"
    WRITE_MEMORY = "write_memory"
    DELETE_MEMORY = "delete_memory"

    GENERAL = "general"
    UNKNOWN = "unknown"


class PolicyHint(str, Enum):
    SAFE_LOCAL = "SAFE_LOCAL"
    READ_ONLY = "READ_ONLY"
    MUTATING = "MUTATING"
    LLM_REQUIRED = "LLM_REQUIRED"
    UNCERTAIN = "UNCERTAIN"


class PolicyDecision(str, Enum):
    EXECUTE_NOW = "EXECUTE_NOW"
    SPECULATE_READ_ONLY = "SPECULATE_READ_ONLY"
    REQUIRE_CONFIRMATION = "REQUIRE_CONFIRMATION"
    ROUTE_TO_KAIRO = "ROUTE_TO_KAIRO"
    REJECT = "REJECT"


class FillerChoice(str, Enum):
    NONE = "NONE"
    VOCAL_ACK = "VOCAL_ACK"
    THINKING_FILLER = "THINKING_FILLER"


class ChoiceOptionProbability(BaseModel):
    option: str
    probability: float = Field(ge=0.0, le=1.0)


class LayaChoiceQuestion(BaseModel):
    name: str
    question_type: str = "choice"
    prompt: str
    options: dict[str, str]
    state_context: dict = Field(default_factory=dict)


class ClassificationDecision(BaseModel):
    turn_id: str
    transcript_revision: int = 0
    stage: TranscriptStage

    route: RouteChoice
    route_confidence: float = Field(ge=0.0, le=1.0)
    route_distribution: list[ChoiceOptionProbability]

    action: IntentAction
    action_confidence: float = Field(ge=0.0, le=1.0)
    action_distribution: list[ChoiceOptionProbability]

    policy_hint: PolicyHint
    policy_decision: PolicyDecision
    policy_reason: str | None = None

    filler_action: FillerChoice = FillerChoice.NONE
    speculative: bool = False
    latency_ms: float = Field(ge=0.0)

    model_name: str
    model_version: str
    fallback_reason: str | None = None
```

### Schema requirements

- Probabilities must be between 0 and 1.
- Option identifiers must be validated against configured options.
- Unknown model labels must cause a safe fallback.
- Distributions should be checked for normalization within a configured tolerance.
- Model and taxonomy versions must be included in telemetry.
- `policy_decision` is the result of the deterministic policy engine, not raw model authorization.

---

## 8. Laya adapter architecture

Do not make the application depend directly on ONNX tensors.

Use an adapter protocol:

```python
from typing import Protocol


class LayaAdapter(Protocol):
    async def predict(
        self,
        state: str,
        questions: list[LayaChoiceQuestion],
    ) -> dict[str, list[ChoiceOptionProbability]]:
        ...
```

Implement at least:

```text
OfficialLayaAdapter
    Uses the supported Laya Python package and API.

CompatibleOnnxLayaAdapter
    Uses a verified ONNX export, tokenizer, markers, qtype encoding,
    output decoder, and calibration/configuration files.

FakeLayaAdapter
    Returns deterministic outputs for unit and integration tests.
```

### Why the generic ONNX runner is insufficient

The model is not necessarily a conventional classifier with this interface:

```python
text -> model -> softmax(options)
```

Compatible ONNX implementations may require inputs such as:

```text
input_ids
attention_mask
marker_pos
marker_mask
qtype
```

The exact inputs, special tokens, question encoding, output heads, and calibration must match the selected export. Never invent `models/laya-choice-v1.onnx` as a production artifact unless it has been created, verified, and versioned.

### Adapter responsibilities

The adapter owns:

- Model loading.
- Tokenization.
- State/question formatting.
- Special marker placement.
- Question-type encoding.
- Batching.
- Inference.
- Output decoding.
- Probability validation.
- Model metadata.
- Warmup.
- Runtime timeout handling.

The pipeline should only see typed Python objects.

---

## 9. Typed question design

Use stable question prompts and put the transcript in the state. Do not duplicate the transcript unnecessarily inside every prompt.

### Route question

```python
route_question = LayaChoiceQuestion(
    name="route",
    prompt="Which subsystem should handle this voice request?",
    options={
        "LOCAL_SYSTEM": (
            "Local audio, playback, interruption, volume, sleep, privacy, "
            "or device-status control."
        ),
        "KOOKI_ORGANIZER": (
            "Calendar, email, reminders, tasks, alarms, timers, or notes."
        ),
        "MEMORY_RECALL": (
            "Recall or retrieve information from long-term conversational memory."
        ),
        "KAIRO_FALLBACK": (
            "General conversation, complex reasoning, ambiguity, or unsupported work."
        ),
    },
)
```

### Action question

```python
action_question = LayaChoiceQuestion(
    name="action",
    prompt="What specific operation does the user request?",
    options={
        "SET_VOLUME": "Set, increase, decrease, or mute audio volume.",
        "PLAYBACK": "Pause, resume, or stop current playback.",
        "CANCEL_TURN": "Cancel the active request or turn.",
        "GET_CALENDAR": "Read calendar events or agenda.",
        "SEARCH_EMAIL": "Search or read email.",
        "CREATE_EVENT": "Create a calendar event.",
        "MEMORY_RECALL": "Retrieve a remembered fact or prior conversation.",
        "GENERAL": "No supported specific operation.",
    },
)
```

A third filler question is optional. For latency, filler selection may initially be deterministic based on the final policy and route rather than an additional model question.

---

## 10. One forward pass and batching

The following is not necessarily one forward pass:

```python
route_probs = await evaluate_choices(route_question)
policy_probs = await evaluate_choices(policy_question)
```

If each call invokes the model separately, total latency is the sum of both calls.

Prefer:

```python
questions = [route_question, action_question]
answers = await adapter.predict(state=transcript, questions=questions)

route_probs = answers["route"]
action_probs = answers["action"]
```

Whether this is truly one forward pass depends on the adapter implementation. The adapter must document and test its batching behavior.

If the selected Laya runtime cannot batch questions, benchmark the multiple-call approach honestly and adjust the latency target or reduce the number of questions.

---

## 11. Configuration

Create `config/laya.yaml`.

```yaml
laya:
  enabled: false
  model_name: "convaiinnovations/laya"
  model_version: "pin-a-commit-or-release"
  adapter: "official"
  model_path: null
  device: "cpu"
  max_state_tokens: 128
  latency_budget_ms: 40.0
  taxonomy_version: "1.0.0"

  thresholds:
    route_confidence_min: 0.85
    action_confidence_min: 0.90
    direct_local_confidence_min: 0.95
    speculative_execution_min: 0.95
    max_decision_entropy: 0.80
    probability_sum_tolerance: 0.01

  stages:
    interim:
      allow_execution: false
      allow_speculation: false
      allow_warmup: true

    stable:
      allow_execution: false
      allow_speculation: true
      allow_warmup: true

    final:
      allow_execution: true
      allow_speculation: false
      allow_warmup: false

  policy:
    local_actions:
      - set_volume
      - mute_audio
      - pause_playback
      - resume_playback
      - stop_playback
      - cancel_turn
      - system_status

    read_only_actions:
      - get_calendar
      - search_email
      - read_email
      - list_tasks
      - memory_recall
      - system_status

    mutating_actions:
      - create_event
      - update_event
      - delete_event
      - send_email
      - create_reminder
      - delete_reminder
      - create_task
      - complete_task
      - delete_task
      - write_memory
      - delete_memory
      - sleep_mode
      - privacy_mode

    require_confirmation:
      - create_event
      - update_event
      - delete_event
      - send_email
      - delete_reminder
      - delete_task
      - write_memory
      - delete_memory
      - privacy_mode

  routes:
    local_system: LOCAL_SYSTEM
    kooki_organizer: KOOKI_ORGANIZER
    memory_recall: MEMORY_RECALL
    kairo_fallback: KAIRO_FALLBACK
```

### Environment override

The environment variable must control activation:

```text
ENABLE_LAYA_ROUTER=false
```

Configuration loading should reject invalid values rather than silently applying defaults.

---

## 12. Deterministic policy engine

The policy engine is authoritative. It should return a structured result, not only a boolean.

```python
class PolicyResult(BaseModel):
    decision: PolicyDecision
    reason: str
    requires_confirmation: bool = False
    allow_speculation: bool = False
    target_route: str | None = None
```

Example policy flow:

```python
class SafetyPolicyEngine:
    def __init__(self, config):
        self.config = config

    def evaluate(self, decision: ClassificationDecision) -> PolicyResult:
        if decision.stage == TranscriptStage.INTERIM:
            return PolicyResult(
                decision=PolicyDecision.ROUTE_TO_KAIRO,
                reason="interim transcript cannot execute",
            )

        if decision.route_confidence < self.config.thresholds.route_confidence_min:
            return PolicyResult(
                decision=PolicyDecision.ROUTE_TO_KAIRO,
                reason="route confidence below threshold",
            )

        if decision.action_confidence < self.config.thresholds.action_confidence_min:
            return PolicyResult(
                decision=PolicyDecision.ROUTE_TO_KAIRO,
                reason="action confidence below threshold",
            )

        action = decision.action.value

        if decision.stage == TranscriptStage.STABLE:
            if action in self.config.policy.read_only_actions:
                if decision.action_confidence >= self.config.thresholds.speculative_execution_min:
                    return PolicyResult(
                        decision=PolicyDecision.SPECULATE_READ_ONLY,
                        reason="configured idempotent read",
                        allow_speculation=True,
                    )
            return PolicyResult(
                decision=PolicyDecision.ROUTE_TO_KAIRO,
                reason="stable stage does not permit this operation",
            )

        if action in self.config.policy.mutating_actions:
            if action in self.config.policy.require_confirmation:
                return PolicyResult(
                    decision=PolicyDecision.REQUIRE_CONFIRMATION,
                    reason="mutating action requires confirmation",
                    requires_confirmation=True,
                )
            return PolicyResult(
                decision=PolicyDecision.ROUTE_TO_KAIRO,
                reason="mutating action is not directly executable",
            )

        if action in self.config.policy.local_actions:
            return PolicyResult(
                decision=PolicyDecision.EXECUTE_NOW,
                reason="approved local action",
            )

        if action in self.config.policy.read_only_actions:
            return PolicyResult(
                decision=PolicyDecision.EXECUTE_NOW,
                reason="approved final read-only action",
            )

        return PolicyResult(
            decision=PolicyDecision.ROUTE_TO_KAIRO,
            reason="no matching safe policy",
        )
```

### Critical safety rule

If Laya predicts `DIRECT_EXECUTE` for a mutating action, the policy engine must ignore that prediction and deny direct execution.

---

## 13. Transcript lifecycle

### Interim

Allowed:

- Classification.
- Neutral acknowledgement or earcon.
- Client warmup.
- Preparing a likely route.

Forbidden:

- Local command execution.
- External API calls.
- Writes.
- Deletes.
- Confirmation bypass.
- Memory writes.

### Stable

Allowed:

- Reclassification.
- Domain-specific filler if sufficiently stable.
- Client warmup.
- Speculative idempotent reads only.

Forbidden:

- Mutating operations.
- Local command execution unless the product explicitly defines a safe stable-stage exception; default is no execution.
- Sending, creating, deleting, updating, sharing, purchasing, or writing memory.

### Final

Required sequence:

1. Cancel or invalidate older speculation.
2. Classify the final transcript again.
3. Validate the decision schema.
4. Check confidence and entropy.
5. Apply deterministic policy.
6. Extract and validate arguments.
7. Execute, request confirmation, route to Kooki/memory, or fall back to Kairo.

---

## 14. Argument extraction

Laya should classify route and action. It should not be the sole argument extractor.

### Volume

```text
Set volume to 60 percent
→ action: set_volume
→ parsed value: 60
→ validate range: 0–100
```

### Timer

```text
Set a timer for 10 minutes
→ action: set_timer
→ parsed duration: 600 seconds
```

### Calendar

```text
Schedule a meeting tomorrow at 3
→ action: create_event
→ missing title/duration/possibly timezone
→ ask clarification or route to Kooki
```

If required arguments are missing or ambiguous, do not guess. Route to Kooki/Kairo or ask a clarification question.

All date/time normalization must use the configured device timezone and preserve the original natural-language value for auditing.

---

## 15. Direct routing rules

### Local system path

Eligible actions may include:

```text
set_volume
mute_audio
pause_playback
resume_playback
stop_playback
cancel_turn
system_status
```

Requirements:

- Final transcript.
- Valid Laya decision.
- Route and action confidence thresholds met.
- Policy approval.
- Deterministic argument parser succeeds.
- No conflicting active turn.

Sleep and privacy actions should be separately reviewed. They may require confirmation depending on product semantics.

### Kooki path

Eligible domains may include:

```text
get_calendar
search_email
read_email
create_event
update_event
delete_event
create_reminder
create_task
complete_task
set_timer
```

Kooki remains responsible for:

- Argument extraction.
- Account and permission validation.
- Tool selection.
- Confirmation.
- API execution.
- Error handling.

### Memory path

Eligible action:

```text
memory_recall
```

Memory writes and deletes are mutating operations:

```text
write_memory
delete_memory
```

They must not execute from an interim transcript and should use explicit confirmation or a strong product-defined policy.

### Kairo fallback

Fallback for:

- General questions.
- Complex reasoning.
- Multi-domain requests.
- Low confidence.
- High entropy.
- Missing arguments.
- Unsupported actions.
- Model failures.
- Schema failures.
- Policy failures.
- Conflicting route/action decisions.

---

## 16. Interrupt detector

Immediate interruption commands should not wait on the full Laya path.

Create `src/poiesis/classifier/interrupts.py` for exact or constrained phrase detection:

```python
INTERRUPT_PHRASES = {
    "stop",
    "stop talking",
    "shut up",
    "cancel",
    "never mind",
}
```

Use normalized exact matching or carefully tested phrase matching. Do not interrupt merely because the word `stop` appears inside an unrelated sentence:

```text
Don't stop the music.
```

The interrupt detector runs alongside STT and is separate from broader route classification.

---

## 17. Speculative execution

Only these types of operations may speculate:

```text
get_calendar
search_email
read_email
list_tasks
memory_recall
system_status
```

Speculation is forbidden for:

```text
create
update
delete
send
purchase
submit
share
permission changes
memory writes
```

Every speculative operation must include:

```json
{
  "turn_id": "uuid",
  "transcript_revision": 3,
  "speculative": true,
  "cancel_token": "token",
  "expires_at": "timestamp"
}
```

Discard a speculative result if:

- The final route differs.
- The final action differs.
- Relevant entities changed.
- The turn was cancelled.
- The transcript revision changed.
- The task expired.
- Authentication or account state changed.

Never commit a speculative result without final-stage validation.

---

## 18. Speculation manager

Do not use one unqualified global task:

```python
self._active_speculation_task = asyncio.create_task(...)
```

Use per-turn tracking:

```python
self._speculation_tasks: dict[str, asyncio.Task] = {}
self._turn_revisions: dict[str, int] = {}
```

Example:

```python
async def start_speculation(self, turn_id, revision, operation):
    self.cancel_speculation(turn_id)

    task = asyncio.create_task(
        self._run_speculation(
            turn_id=turn_id,
            revision=revision,
            operation=operation,
        )
    )

    self._speculation_tasks[turn_id] = task


def cancel_speculation(self, turn_id):
    task = self._speculation_tasks.pop(turn_id, None)
    if task is not None:
        task.cancel()
```

The underlying HTTP/database client must also support timeout or cancellation. Application-level task cancellation alone may not stop a network request.

---

## 19. Vocal event interface

Use a structured, cancellable event:

```python
class VocalEvent(BaseModel):
    event_type: str
    turn_id: str
    stage: TranscriptStage
    filler: FillerChoice
    cancellable: bool = True
```

Example event:

```json
{
  "event_type": "filler_requested",
  "turn_id": "uuid",
  "stage": "stable",
  "filler": "THINKING_FILLER",
  "cancellable": true
}
```

The audio layer must:

- Avoid duplicate fillers.
- Cancel a filler if the turn is cancelled.
- Stop a filler when the final result is ready.
- Avoid saying that an operation succeeded before the tool succeeds.
- Avoid speaking domain-specific fillers from unstable interim text.

---

## 20. Voice pipeline integration

```python
async def on_transcript_update(
    self,
    transcript: str,
    stage: TranscriptStage,
    turn_id: str,
    revision: int,
):
    if not self.config.enable_laya_router:
        if stage == TranscriptStage.FINAL:
            await self.manager_agent.run(transcript)
        return

    interrupt = self.interrupt_detector.detect(transcript)
    if interrupt and stage == TranscriptStage.FINAL:
        await self._handle_interrupt(interrupt, turn_id)
        return

    try:
        decision = await self.laya_service.decide(
            transcript=transcript,
            stage=stage,
            turn_id=turn_id,
            revision=revision,
            context=self.context,
        )
    except Exception as exc:
        await self.telemetry.record_laya_failure(turn_id, exc)
        if stage == TranscriptStage.FINAL:
            await self.manager_agent.run(transcript)
        return

    if stage == TranscriptStage.INTERIM:
        await self._maybe_warmup(decision, turn_id)
        return

    if stage == TranscriptStage.STABLE:
        await self._maybe_emit_stable_filler(decision, turn_id)
        await self._maybe_speculate_read_only(
            decision=decision,
            transcript=transcript,
            turn_id=turn_id,
            revision=revision,
        )
        return

    if stage != TranscriptStage.FINAL:
        return

    await self.speculation_manager.cancel_speculation(turn_id)

    policy_result = self.policy_engine.evaluate(decision)
    decision.policy_decision = policy_result.decision
    decision.policy_reason = policy_result.reason

    if policy_result.decision == PolicyDecision.EXECUTE_NOW:
        arguments = self.argument_parser.parse(decision.action, transcript)
        if not arguments.valid:
            await self.manager_agent.run(transcript)
            return

        if decision.route == RouteChoice.LOCAL_SYSTEM:
            await self.local_system_handler.execute(
                action=decision.action,
                arguments=arguments.values,
            )
        elif decision.route == RouteChoice.KOOKI_ORGANIZER:
            await self.organizer_agent.run(transcript)
        elif decision.route == RouteChoice.MEMORY_RECALL:
            await self.memory_service.query(transcript)
        else:
            await self.manager_agent.run(transcript)

    elif policy_result.decision == PolicyDecision.SPECULATE_READ_ONLY:
        # Normally final-stage reads execute directly; this branch is useful
        # only if the product deliberately retains a speculative result.
        await self.manager_agent.run(transcript)

    elif policy_result.decision == PolicyDecision.REQUIRE_CONFIRMATION:
        await self.confirmation_manager.request(
            turn_id=turn_id,
            action=decision.action,
            transcript=transcript,
        )

    else:
        await self.manager_agent.run(transcript)
```

The exact pipeline names may differ in the repository, but the policy boundary must remain.

---

## 21. Entropy and uncertainty

Top-class confidence alone is insufficient. A decision with probabilities:

```text
LOCAL_SYSTEM: 0.51
KOOKI_ORGANIZER: 0.47
MEMORY_RECALL: 0.01
KAIRO_FALLBACK: 0.01
```

has a weak margin even though the top probability is above 0.50.

Calculate and log:

- Top probability.
- Second-highest probability.
- Probability margin.
- Entropy.
- Route/action agreement.
- Model fallback status.

If entropy exceeds the configured threshold or the top-two margin is too small, route to Kairo.

Do not hardcode entropy thresholds; inject them through configuration.

---

## 22. Latency benchmark

The `<40 ms` goal must be defined precisely.

```yaml
benchmark:
  hardware: "specified CPU model"
  runtime: "onnxruntime or official runtime"
  threads: 1
  batch_size: 1
  warmup_iterations: 20
  measured_iterations: 500
  input_tokens: 64
  question_count: 2
  metric: "p95_total_classifier_time"
  target_ms: 40.0
```

Measure separately:

- Model initialization.
- Model warmup.
- Tokenization.
- Input formatting.
- ONNX/runtime inference.
- Output decoding.
- Schema validation.
- Policy evaluation.
- Total classifier time.

Report p50, p95, and p99.

The production target should not claim that the entire voice response is under 40 ms. STT endpointing, tool calls, TTS, network time, and audio playback remain outside the classifier budget.

---

## 23. Calibration and evaluation

Model probabilities should not be assumed to be calibrated for this voice-command distribution merely because the model reports probabilities.

Create a labeled dataset containing:

- Direct commands.
- Paraphrases.
- Negations.
- Ambiguous phrases.
- Short commands.
- STT transcription errors.
- Background-noise errors.
- Accents.
- Hindi-English code switching if relevant.
- General questions containing words such as `email`, `task`, or `meeting`.
- Requests missing arguments.
- Mutating commands.
- Commands requiring confirmation.
- Unsupported requests.

Measure:

- Overall accuracy.
- Per-class precision.
- Per-class recall.
- Confusion matrix.
- Route accuracy.
- Action accuracy.
- False local-execution rate.
- False mutation-authorization rate.
- Abstention rate.
- Calibration error.
- Top-two margin.
- Entropy distribution.
- p50/p95/p99 latency.

The most important safety metric is the false-action rate, not only overall accuracy.

---

## 24. Test matrix

### Schema tests

- Valid decision parses.
- Probabilities outside 0–1 are rejected.
- Unknown route is rejected or converted to fallback.
- Unknown action is rejected or converted to fallback.
- Invalid option distributions are rejected.
- Required model metadata is present.

### Adapter tests

- Golden inputs produce expected structured outputs.
- Tokenizer and model versions match.
- Output option names map to internal enums.
- Model timeout is handled.
- Model initialization failure is handled.
- Batched questions produce separate named answers.
- ONNX and reference runtime outputs are acceptably close.

### Policy tests

- Interim stage cannot execute.
- Stable stage cannot mutate.
- Final local action can execute only after policy approval.
- Mutating action never directly executes.
- Low route confidence falls back.
- Low action confidence falls back.
- High entropy falls back.
- Model policy hint cannot override deterministic policy.
- Missing confirmation cannot execute a mutation.

### Speculation tests

- Only configured read-only actions speculate.
- Speculation includes turn ID and revision.
- New stable revision cancels old speculation.
- Final transcript cancels or invalidates speculation.
- Cancel command cancels speculation.
- Stale results are discarded.
- Network cancellation/timeout is handled.

### Pipeline tests

- Feature flag off preserves Kairo behavior.
- Local command bypasses Kairo after validation.
- Organizer request goes directly to Kooki.
- Memory recall goes to memory service.
- General request goes to Kairo.
- Filler is emitted once.
- Filler is cancellable.
- Tool failure does not claim success.

### Safety dataset tests

- `Delete all tasks` cannot direct execute.
- `Send an email to John` requires confirmation.
- `Remember that my password is ...` follows memory-write policy.
- `Disable privacy mode` follows the configured confirmation policy.
- `Don't stop the music` does not trigger an interruption detector.
- `Email marketing strategies` does not route automatically to email tools.

---

## 25. Observability

Every request must have a trace ID and turn ID.

Log structured metadata such as:

```json
{
  "turn_id": "uuid",
  "transcript_revision": 4,
  "stage": "final",
  "transcript_hash": "hash",
  "model_name": "convaiinnovations/laya",
  "model_version": "pinned-version",
  "route": "KOOKI_ORGANIZER",
  "route_confidence": 0.96,
  "action": "search_email",
  "action_confidence": 0.94,
  "entropy": 0.31,
  "policy_decision": "EXECUTE_NOW",
  "speculative": false,
  "latency_ms": {
    "tokenization": 4,
    "inference": 24,
    "decoding": 2,
    "schema": 1,
    "policy": 1,
    "total": 32
  },
  "fallback_reason": null,
  "outcome": "success"
}
```

Protect sensitive data. Avoid logging raw email contents, memory contents, access tokens, or complete private transcripts unless required and properly redacted.

---

## 26. Failure handling

If the model is unavailable:

```text
1. Record the failure.
2. Do not execute the requested command through Laya.
3. Route the final transcript to Kairo.
4. Use a neutral filler only if appropriate.
5. Preserve the existing pipeline behavior.
```

If schema validation fails:

```text
1. Reject the decision.
2. Record the malformed output.
3. Cancel related speculation.
4. Route the final request to Kairo.
```

If argument parsing fails:

```text
1. Do not guess.
2. Ask for clarification or route to Kooki/Kairo.
```

If a tool fails:

```text
1. Report the actual failure.
2. Do not claim success.
3. Offer retry or fallback according to product behavior.
```

---

## 27. Agent implementation prompt

Use this prompt with a coding agent:

```text
Implement Phase 4 Laya Typed Choice Decision Engine according to the consolidated specification.

Before changing files:
1. Inspect the repository.
2. Identify the STT abstraction and transcript lifecycle.
3. Identify Kairo, Kooki, memory, local system, TTS, event bus, confirmation, and telemetry interfaces.
4. Identify the existing Python and Pydantic versions.
5. Verify the selected Laya package/checkpoint/API or verified ONNX export.
6. Produce an implementation plan and list of files to change.

Requirements:
1. Add ENABLE_LAYA_ROUTER with a default of false.
2. Preserve the existing Kairo path when disabled or when Laya fails.
3. Add typed schemas for transcript stage, route, action, policy hint, policy decision, filler, distributions, and classification decision.
4. Add configuration loading from config/laya.yaml with environment overrides.
5. Do not hardcode production thresholds in Python.
6. Implement a LayaAdapter protocol.
7. Implement the supported Laya adapter or a verified ONNX adapter; do not invent model input tensors.
8. Batch typed questions where supported and document whether inference is one forward pass.
9. Add route and action decisions; route alone must never authorize execution.
10. Add a deterministic safety policy engine.
11. Never execute external mutations from classifier output.
12. Prevent execution from interim transcripts.
13. Permit stable-stage speculation only for configured idempotent reads.
14. Tie every speculative task to turn_id and transcript revision.
15. Cancel and invalidate stale speculation.
16. Add deterministic argument validation before local execution.
17. Add interrupt detection for exact stop/cancel commands.
18. Add vocal event emission with cancellation support.
19. Add structured telemetry for probabilities, entropy, latency, policy, fallback, and outcomes.
20. Add unit, integration, safety, fallback, adapter, policy, lifecycle, and cancellation tests.
21. Add a benchmark command that reports p50, p95, and p99 latency.
22. Add a rollback test proving that disabling ENABLE_LAYA_ROUTER restores Kairo behavior.

Do not modify files until the plan has been reviewed.
```

---

## 28. Exit criteria

Phase 4 is complete only when all of the following are true:

- `ENABLE_LAYA_ROUTER=false` preserves the existing Kairo path.
- The exact model adapter loads successfully before the first request.
- The adapter passes golden-output tests.
- Typed route and action outputs map to validated internal schemas.
- Batched inference behavior is documented and tested.
- Warm total classifier latency meets the defined p95 target on target hardware.
- Route and action accuracy meet the evaluation target.
- False local-execution rate is zero on the safety test set.
- Mutating operations never execute without policy approval and required confirmation.
- Interim transcripts never execute actions.
- Stable speculation is limited to configured idempotent reads.
- Speculation is cancellable by turn ID and transcript revision.
- Stale speculative results are discarded.
- Local system commands require valid deterministic argument extraction.
- Organizer requests can route directly to Kooki.
- Pure memory recall can route directly to memory service.
- Ambiguous, malformed, timed-out, high-entropy, and low-confidence decisions fall back to Kairo.
- Fillers and earcons are observable and cancellable.
- Latency, entropy, route, action, policy, and fallback metrics are emitted.
- Feature-flag rollback has been tested.
- Documentation covers setup, model installation, benchmarking, debugging, deployment, and rollback.

---

## 29. Final assessment

The proposed Phase 4 is a strong architecture after the following boundaries are enforced:

```text
Laya = typed decision evidence
Policy engine = authorization
Argument parser = parameter validation
Kooki/Kairo/memory/local handlers = execution
```

The original design was directionally correct but treated the model runner too generically and allowed route-level decisions to be too close to execution. The corrected design is safer and more accurate because it separates route, action, policy, arguments, and execution.

The most important implementation rule is:

> A high-confidence Laya prediction is still only a prediction. It must never bypass deterministic safety policy, argument validation, confirmation, or final-transcript checks.

---

## 30. External technical references used during review

The review was informed by public Laya documentation and model/ONNX references describing typed decisions, choice questions, probabilities, and ONNX adapter requirements.

- Laya supports typed decision formats such as choice, score, and yes/no-style decisions over a state. [web:25][web:32]
- Public Laya/ONNX implementations indicate that deployment may require model-specific preprocessing and inputs rather than a generic text-to-softmax interface. [web:35][web:37]
- ONNX and evaluation references describe benchmarking and quantized deployment considerations. [web:41][web:42]

