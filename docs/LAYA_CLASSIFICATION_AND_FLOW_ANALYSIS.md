# Laya Neural Intent Classification & Runtime Flow Architecture

This document provides a deep architectural analysis of the **Laya Intent Classification Engine** in Poiesis (Aither), evaluates alternative question structures to eliminate classification contradictions, and details the complete end-to-end execution flow from speech conversion to agent response.

---

## Part 1: Laya Classification Deep Dive

### 1. What is Laya and How Does It Operate?

Laya is an ultra-low-latency (~12–25 ms on CUDA / ~35 ms on CPU) neural classification engine based on ModernBERT (`convaiinnovations/laya-typed-decisions`). It acts as **System 1 (fast, subconscious, parallel)** in the Poiesis dual-system cognitive architecture:

```
                  ┌──────────────────────────────────────────────┐
                  │          Audio Stream / Microphone           │
                  └──────────────────────┬───────────────────────┘
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │             Moonshine Small V2               │
                  │             (Streaming Local STT)            │
                  └──────────────────────┬───────────────────────┘
                                         ▼ Final Text Transcript
                  ┌──────────────────────────────────────────────┐
                  │          Laya Neural Decision Engine         │
                  │   (System 1 Fast Path: ~15-25ms inference)   │
                  └───────┬──────────────────────────────┬───────┘
                          │                              │
         High Conf + Safe │                              │ Fallback / Reasoning /
         Hardware Control │                              │ Complex Task
                          ▼                              ▼
             ┌────────────────────────┐      ┌────────────────────────┐
             │ Fast Direct Execution  │      │     Manager (Kairo)    │
             │   (<5ms, Zero LLM)     │      │   + Organizer (Kooki)  │
             └────────────────────────┘      │   (System 2 Reasoning) │
                                             └────────────────────────┘
```

#### How the Laya SDK Evaluates Questions
Under the hood, `laya.Agent` accepts an input text `state` and a dictionary of typed `questions`. Calling `agent.predict(state, questions)` or `agent.system_one(state, questions)` evaluates **all questions in a single parallel forward pass** using multiple classification heads or token-span scoring:

Laya natively supports three typed primitives:
1. **`choice`**: Multi-class categorical selection (`instructions` + `criteria: {option_key: description}`). Produces a normalized probability distribution across all options and returns top choice + calibrated confidence.
2. **`score`**: Ordinal grading / ranking (`instructions` + `criteria: ["level_0", "level_1", ...]`).
3. **`noul`**: Binary proposition / proposition verification (`instructions` + optional labels). Returns calibrated probability $P(\text{true}) \in [0.0, 1.0]$.

---

### 2. Current Implementation and Why Contradictions Happen

Currently, in `src/poiesis/classifier/adapters/official.py`, questions are constructed in a single flat function:

```python
def _build_questions(self) -> Dict[str, Dict[str, Any]]:
    return {
        "route": {
            "type": "choice",
            "instructions": "Which subsystem handles this voice request?",
            "criteria": {
                "LOCAL_SYSTEM": "...",
                "KOOKI_ORGANIZER": "...",
                "MEMORY_RECALL": "...",
                "KAIRO_FALLBACK": "...",
            },
        },
        "action": {
            "type": "choice",
            "instructions": "What specific action is requested?",
            "criteria": {
                # 23 separate actions in a single flat list!
                "set_volume": "...", "mute_audio": "...", "pause_playback": "...",
                "get_calendar": "...", "search_email": "...", "create_task": "...",
                "set_timer": "...", "delete_task": "...", "general": "...", ...
            },
        },
        "is_safe_direct": {
            "type": "noul",
            "instructions": "This request is completely read-only or harmless...",
        },
    }
```

#### Root Causes of Contradiction
1. **Probability Dilution via Giant Softmax**:
   When 23 disparate actions compete in a single `choice` question, softmax probability is distributed across all 23 candidates. Even for a clear intent, the winning action may only get 30–45% confidence because similar options (`list_tasks`, `get_calendar`, `set_timer`) siphon probability mass.
2. **Uncoupled Parallel Evaluation**:
   `route` and `action` are scored independently. Nothing in a flat single-pass structure prevents the model from predicting:
   $$\text{route} = \text{KOOKI\_ORGANIZER} \quad \text{and} \quad \text{action} = \text{general}$$
   or
   $$\text{route} = \text{LOCAL\_SYSTEM} \quad \text{and} \quad \text{action} = \text{create\_task}$$
3. **Length Asymmetry in Criteria**:
   Option descriptions with 80 words vs. 6 words create embedding dot-product bias in ModernBERT, favoring longer criteria unless carefully calibrated.

---

### 3. Alternative Architectures to Eliminate Contradictions

Can we divide the classification so options never contradict? **Yes.** There are two primary architectural paradigms:

#### Alternative A: Hierarchical Two-Stage Cascade (Recommended for Zero Contradictions)

Instead of asking all 23 actions simultaneously, divide the classification into two stages:

```
                        User Transcript
                              │
                              ▼
           ┌─────────────────────────────────────┐
           │   Stage 1: Domain Classification    │
           │        (4 Mutually Exclusive)       │
           └──────────────────┬──────────────────┘
                              │
         ┌────────────────────┼────────────────────┬────────────────────┐
         │ (SYSTEM)           │ (ORGANIZER)        │ (MEMORY)           │ (GENERAL)
         ▼                    ▼                    ▼                    ▼
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│ System Action Q  │ │ Organizer Action │ │ Memory Action Q  │ │ Kairo Direct     │
│ (4-5 options)    │ │ (6-8 options)    │ │ (2-3 options)    │ │ (Zero extra Qs!) │
│ • Volume         │ │ • Calendar       │ │ • Recall fact    │ │ Fast Exit        │
│ • Brightness     │ │ • Task CRUD      │ │ • Preference     │ │ ~12ms total!     │
│ • App Control    │ │ • Reminder/Timer │ │                  │ │                  │
│ • Screenshot     │ │ • Email          │ │                  │ │                  │
└──────────────────┘ └──────────────────┘ └──────────────────┘ └──────────────────┘
```

##### How It Works:
1. **Stage 1 (Coarse Routing)**: Runs `_build_domain_question()`. Contains only 4 high-level options: `LOCAL_SYSTEM`, `KOOKI_ORGANIZER`, `MEMORY_RECALL`, `KAIRO_GENERAL`.
2. **Early Exit for General Queries**: If Stage 1 selects `KAIRO_GENERAL` (e.g., *"What is the capital of France?"*, *"Hello"*), classification finishes **immediately** in 12 ms! No second forward pass is needed.
3. **Stage 2 (Fine-Grained Domain Action)**: If Stage 1 selects `KOOKI_ORGANIZER`, Laya only evaluates `_build_organizer_questions()`. Options are strictly limited to `[calendar, task, reminder, email]`.

##### Benefits:
- **Zero Cross-Domain Contradiction**: An organizer task can never accidentally trigger `set_volume` or `cancel_turn`.
- **Higher Calibrated Confidence**: Softmax over 5 options produces sharp confidence ($\ge 0.90$) instead of diluted fractions over 23 options.
- **Latency**: General conversation stays at **~12 ms**. Multi-stage domain queries take $12 + 12 = \mathbf{24\text{ ms}}$, still well below the 35 ms budget.

---

#### Alternative B: Decomposed Multi-Question Orthogonal Factorization (Single Forward Pass)

Laya allows asking multiple questions simultaneously in one forward pass. Instead of one monolithic `action` question, we decompose intent into orthogonal semantic axes:

```python
def _build_factorized_questions() -> Dict[str, Dict[str, Any]]:
    return {
        # Axis 1: What entity is being targeted?
        "target_entity": {
            "type": "choice",
            "instructions": "What real-world entity does this command address?",
            "criteria": {
                "HARDWARE_SETTING": "Volume, brightness, screen, display, speakers.",
                "CALENDAR_EVENT": "Meetings, appointments, calendar, schedule blocks.",
                "TASK_OR_REMINDER": "To-dos, tasks, reminders, timers, alarms.",
                "EMAIL_MESSAGE": "Emails, inbox, mail drafts, messages.",
                "PERSONAL_MEMORY": "User preferences, saved facts, personal notes.",
                "NONE_GENERAL": "General knowledge, chit-chat, questions, code, facts.",
            },
        },
        # Axis 2: What operation is requested?
        "operation": {
            "type": "choice",
            "instructions": "What operation is being performed?",
            "criteria": {
                "READ_OR_QUERY": "Check, view, list, show, find, search, get, what is.",
                "CREATE_OR_ADD": "Add, create, set, make, new, schedule, book.",
                "UPDATE_OR_MODIFY": "Change, update, postpone, move, reschedule, adjust.",
                "DELETE_OR_REMOVE": "Delete, cancel, remove, clear, purge.",
                "CONVERSATIONAL_ANSWER": "Explain, answer, tell me, conversing.",
            },
        },
        # Axis 3: Deterministic Safety Check
        "is_safe_direct": {
            "type": "noul",
            "instructions": "This request is completely read-only with zero mutations.",
        },
    }
```

##### Deterministic Matrix Mapping:
The tuple `(target_entity, operation)` deterministically maps to the exact route and tool without any neural contradiction:

| `target_entity` | `operation` | Canonical `Route` | Canonical `IntentAction` |
| :--- | :--- | :--- | :--- |
| `CALENDAR_EVENT` | `READ_OR_QUERY` | `KOOKI_ORGANIZER` | `get_calendar` |
| `CALENDAR_EVENT` | `CREATE_OR_ADD` | `KOOKI_ORGANIZER` | `create_event` |
| `TASK_OR_REMINDER` | `CREATE_OR_ADD` | `KOOKI_ORGANIZER` | `create_task` / `set_timer` |
| `TASK_OR_REMINDER` | `DELETE_OR_REMOVE` | `KOOKI_ORGANIZER` | `delete_task` |
| `HARDWARE_SETTING` | `UPDATE_OR_MODIFY` | `LOCAL_SYSTEM` | `set_volume` / `set_brightness` |
| `NONE_GENERAL` | *any* | `KAIRO_FALLBACK` | `general` |

##### Benefits:
- Evaluated in **one single forward pass (~15 ms)**.
- Orthogonal axes do not compete against each other.
- 100% deterministic reconciliation.

---

## Part 2: End-to-End Execution Flow (After Speech Conversion)

When a user speaks, what happens step-by-step from raw audio to the final voice response?

```
Speech Ends (VAD Offset)
       │
       ▼
Moonshine Small V2 (STT Finalize)
       │  TranscriptFinal(text)
       ▼
VoicePipeline._on_transcript_final()
       │  Creates ExecutionContext (session_id, request_id)
       ▼
app.process_text(user_text, context)
       │
       ├──────────────────────────────────────────────────────┐
       │ Step 1: Confirmation Check                           │
       │ (Is user responding to an existing Tier 3 prompt?)   │
       │ Yes ──► Confirmed/Cancelled reply                    │
       └──────────────────────────────────────────────────────┘
       │ No
       ▼
       ├──────────────────────────────────────────────────────┐
       │ Step 2: System Policy Gate                           │
       │ (Is query blocked by core safety rules?)             │
       │ Blocked ──► Policy refusal voice response            │
       └──────────────────────────────────────────────────────┘
       │ Allowed
       ▼
       ├──────────────────────────────────────────────────────┐
       │ Step 3: Laya Fast-Path Classification                │
       │ decision = laya_adapter.decide(text)                 │
       │ [Stores decision in context.metadata]                │
       └──────────────────┬───────────────────────────────────┘
                          │
          ┌───────────────┴───────────────┐
          │ Can Direct Execute?           │
          │ (LOCAL_SYSTEM + safe + conf)  │
          │                               │
         Yes                             No
          │                               │
          ▼                               ▼
┌─────────────────────────┐   ┌────────────────────────────────────────┐
│ Fast Direct Execution   │   │ ManagerAgent.run(message, context)     │
│ (<5ms, Zero LLM)        │   │ (Kairo Persona & Delegation Hub)       │
│ • Volume, Brightness    │   └───────────────────┬────────────────────┘
│ • Screenshots, Apps     │                       │
│ • Battery / Wifi status │                       │
└─────────┬───────────────┘                       │
          │                                       ▼
          │                   ┌────────────────────────────────────────┐
          │                   │ ManagerRouter.route(text, context)     │
          │                   │ • Uses cached Laya decision            │
          │                   │ • Checks action == 'general'           │
          │                   │ • Validates confidence threshold (0.60)│
          │                   │ • Fallback to regex keywords           │
          │                   └───────────────────┬────────────────────┘
          │                                       │
          │         ┌─────────────────────────────┼────────────────────────────┐
          │         │                             │                            │
          │         ▼ Route: DIRECT_RESPONSE      ▼ Route: ORGANIZER_DELEGATE  ▼ Route: SYSTEM_TOOL
          │  ┌─────────────────────────────┐ ┌───────────────────────────┐ ┌─────────────────────────┐
          │  │ Manager Speaks Directly     │ │ Delegate to Organizer     │ │ Execute System Tool     │
          │  │ • tools = None              │ │ • Organizer scopes tools  │ │ • Volume / App via      │
          │  │ • Qwen 1.5B (Local LLM)     │ │   by Laya action domain   │ │   ToolRegistry          │
          │  │ • Answers factual/chat query│ │ • Executes Tool (SQLite)  │ └───────────┬─────────────┘
          │  └──────────────┬──────────────┘ │ • Manager synthesizes     │             │
          │                 │                │   spoken reply in persona │             │
          │                 │                └─────────────┬─────────────┘             │
          │                 │                              │                           │
          ▼                 ▼                              ▼                           ▼
  ┌────────────────────────────────────────────────────────────────────────────────────────┐
  │                           Final Response Voice Generation                              │
  │ 1. Response text persists to ConversationStore (SQLite)                                │
  │ 2. Sentence stream fed to TTS Provider (Kokoro / EdgeTTS)                              │
  │ 3. Audio packets stream to AudioPlayback (PortAudio / ALSA)                             │
  │ 4. ✨ TTFA (Time to First Audio) logged & TurnMetrics recorded                          │
  └────────────────────────────────────────────────────────────────────────────────────────┘
```

---

### Step-by-Step Scenario Breakdown

#### Scenario 1: What Happens When Laya Classifies Confidently as a Safe Hardware Action?
*(Example: "Set volume to 50%")*
1. **Classification**: Laya returns `route = LOCAL_SYSTEM`, `action = set_volume`, `is_safe_direct_execution = True`, `confidence = 0.96`.
2. **Policy Engine Check**: `SafetyPolicyEngine.can_execute_direct(decision)` checks:
   - Not a mutating action: $\checkmark$
   - Route confidence $\ge 0.85$: $\checkmark$
   - Direct execution safe: $\checkmark$
3. **Execution**: `app.py` intercepts the call **before invoking any LLM**. It executes `volume_tool.set_volume(50)` directly in Python.
4. **Output**: Returns `Response(content="Volume set to 50%.", agent_name="system")`.
5. **Latency**: Total turn time is **~45 ms** (STT + Laya + Python execution), completely bypassing LLM inference.

---

#### Scenario 2: What Happens When Laya Classifies Confidently as an Organizer Task?
*(Example: "Remind me to call John at 5pm")*
1. **Classification**: Laya returns `route = KOOKI_ORGANIZER`, `action = set_timer`, `confidence = 0.965`.
2. **Context Passing**: Stored in `context.metadata["laya_decision"]`.
3. **Manager Gateway**: `app.py` passes the request to `ManagerAgent.run()`.
4. **Router Decision**: `ManagerRouter` inspects `laya_decision`. Because confidence ($0.965 \ge 0.60$) and regex match task keywords, it emits `RouteIntent.ORGANIZER_DELEGATE`.
5. **Domain-Scoped Tool Isolation**:
   - Manager invokes `OrganizerAgent.run()`.
   - Organizer reads `laya_decision.action == "set_timer"`.
   - Instead of loading all 46 tools into LLM prompt (which costs ~5,600 prompt tokens), Organizer isolates **only `DOMAIN_REMINDER_TOOLS`** (3 tools, ~350 prompt tokens).
6. **Execution**: Organizer LLM extracts arguments and calls `create_reminder(title="Call John", remind_at="5 PM")`.
7. **Persona Synthesis**: Manager synthesizes the final conversational output using Kairo's voice persona: *"Reminder set for 'Call John' at 5:00 PM."*

---

#### Scenario 3: What Happens When Laya Classifies a General Factual Question or Chat?
*(Example: "What is the capital of France?" or "Hello Kairo")*
1. **Classification**: Laya returns `route = KAIRO_FALLBACK`, `action = general`, `confidence = 0.856`.
2. **Manager Gateway**: Routed to `ManagerAgent.run()`.
3. **Router Decision**:
   - `ManagerRouter` checks: `action == "general"` or `route == KAIRO_FALLBACK`.
   - Router overrides any delegation and sets `intent = DIRECT_RESPONSE`.
4. **Zero-Tool Prompting**:
   - Manager sets `tools = None`.
   - No tool schemas are passed to LLM.
   - LLM generates direct answer in persona: *"The capital of France is Paris."*
5. **No Organizer Involvement**: Kooki is never called; Kairo remains the active conversing persona.

---

#### Scenario 4: What Happens When Laya CANNOT Classify or Fails Completely?
*(Example: Ambiguous input like "Hmm maybe later", or model weights fail to load, or CUDA OOM occurs)*

1. **Adapter Fallback**:
   - If Laya raises an exception or weights are missing (`self.agent is None`), `_laya_adapter.decide()` catches the error and executes `self._heuristic_decide()`.
   - Heuristics run fast deterministic keyword matching across:
     - Volume / Mute keywords $\to$ `LOCAL_SYSTEM`
     - Task / Calendar / Reminder keywords $\to$ `KOOKI_ORGANIZER`
     - Memory keywords $\to$ `MEMORY_RECALL`
     - All other queries $\to$ `KAIRO_FALLBACK` (`confidence = 0.70`).
2. **Router Safeguard**:
   - Inside `ManagerRouter.route()`, if confidence is weak ($< 0.60$) and regex does not find explicit task keywords, it refuses to delegate to Organizer.
   - It defaults safely to **`DIRECT_RESPONSE` (Manager)**.
3. **LLM Orchestration Fallback**:
   - If Laya decision is absent or inconclusive, Manager loads default Manager tools (`delegate_to_organizer`, `switch_to_specialist`, system tools).
   - The LLM (`qwen2.5:1.5b`) reasons over the full prompt and decides whether to emit a tool call or answer directly.
4. **Total Fault Tolerance**:
   - Even if Laya is completely deleted or disabled (`ENABLE_LAYA_ROUTER=false`), Poiesis operates with 100% functionality via heuristic routing + Manager LLM tool calling.

---

## Summary of Key Takeaways

1. **Current Contradiction Reason**: Asking 23 flat actions in parallel with 4 routes causes option interference and probability dilution.
2. **Recommended Enhancement**:
   - Implement **Two-Stage Cascade Classification**: Stage 1 coarse route $\to$ early exit on General ($~12$ ms) $\to$ Stage 2 domain-scoped action ($~12$ ms).
   - Or **Orthogonal 2-Axis Decomposition**: Entity Type $\times$ Operation Type in a single pass.
3. **Downstream Flow Guarantee**:
   - `action == "general"` is strictly locked to Manager (`DIRECT_RESPONSE`).
   - Organizer delegation requires $\ge 0.60$ confidence or explicit regex match.
   - Safe system actions bypass LLM for sub-50ms execution.
   - Failures seamlessly fall back to deterministic heuristics and full LLM reasoning with zero user disruption.
