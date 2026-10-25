# Organizer Agent (Kooki) Evolution Specification

**Document Version:** 1.0  
**Status:** Living Architecture & Roadmap  
**Target Subsystem:** Organizer Agent Specialist (`src/poiesis/agents/organizer/`)  
**Related Documents:**
- [`docs/Architecture/Poiesis_Final_Architecture_Reference.md`](file:///home/avinash/projects/Aither_Project/docs/Architecture/Poiesis_Final_Architecture_Reference.md)
- [`docs/Agents/Manager_agent_evolution.md`](file:///home/avinash/projects/Aither_Project/docs/Agents/Manager_agent_evolution.md)
- [`docs/Architecture/v1.2-extension-layer-spec.md`](file:///home/avinash/projects/Aither_Project/docs/Architecture/v1.2-extension-layer-spec.md)
- [`docs/Database/schema-reference.md`](file:///home/avinash/projects/Aither_Project/docs/Database/schema-reference.md)

---

## 1. Executive Summary

> **"Kairo decides what needs to happen. Kooki figures out how to organise the user's life and workload so it actually happens."**

Kooki is the personal execution specialist of Poiesis. Rather than functioning simply as a collection of basic CRUD endpoints for to-do items, Kooki evolves into an autonomous **Personal Operations Engine**. 

Kooki understands the lifecycle connecting commitments, goals, projects, tasks, routines, calendar constraints, and workload feasibility, ensuring that schedules remain grounded in realistic availability rather than wishful thinking.

---

## 2. Staged Evolution Roadmap

```mermaid
flowchart TD
    V11["V1.1: Reliable Kooki\nZero-error Tool Calling, Robust Args & Parsing"]
    V12["V1.2: Capable Kooki\nProjects, Task Dependencies, Conflicts & Workload Engine"]
    V13["V1.3: Intelligent Kooki\nPersonal Planning, Commitments & Follow-up Engine"]
    V20["V2.0: Proactive Kooki\nContinuous Workload Supervision & Predictive Scheduling"]
    V30["V3+: Personal OS\nHolistic Life Operations & Constraint Management"]

    V11 --> V12 --> V13 --> V20 --> V30
```

### Progression Matrix

| Level / Stage | Milestone | Primary Focus / Paradigm | Technical Scope |
| :--- | :--- | :--- | :--- |
| **Reliable** | **V1.1** | *"Which tool executes this action correctly?"* | Argument extraction (`AliasChoices`), NL time resolution, explicit & implicit actions, schema resilience. |
| **Capable** | **V1.2** | *"What are the dependencies and operational conflicts?"* | Projects schema, task graph dependencies, conflict detection, deterministic workload estimation, structured event emission. |
| **Intelligent** | **V1.3** | *"How does this fit the user's planning and commitments?"* | Personal planning loop, commitment extraction, adaptive routines, follow-up loop, operational attention queue. |
| **Proactive** | **V2.0** | *"How do we continuously monitor and protect feasibility?"* | Ambient workload monitoring, predictive rescheduling, cross-agent task handoffs, background state updates. |
| **Personal OS** | **V3+** | *"I maintain your entire personal operational cadence."* | Deep commitment tracking, constraint modeling, adaptive habit tuning, autonomous life operations under user policy. |

---

## 3. Operational Model & Domain Separation

### 3.1. Kairo vs. Kooki Boundary

| Responsibility | Kairo (Manager) | Kooki (Organizer) |
| :--- | :--- | :--- |
| **Primary Domain** | High-level executive orchestration & persona lead | Personal life & workflow execution operations |
| **User Objective** | Understands & verifies full objective | Operationalizes into projects & schedules |
| **Specialist Delegation** | Selects and supervises agents | Does not delegate to other agents |
| **Tasks & To-Dos** | Coordinates progress | **Owns** tasks, dependencies & state |
| **Calendar & Events** | Coordinates context | **Owns** scheduling & conflict detection |
| **Routines & Habits** | Coordinates preferences | **Owns** execution, tracking & adaptation |
| **Reminders** | Coordinates context | **Owns** triggers, delivery & follow-ups |
| **Email Operations** | Delegates requests | **Owns** search, drafting, parsing & sending |
| **Workload Analysis** | Synthesizes advisory feedback | **Calculates** deterministic time feasibility |
| **Interruption Control**| **Decides when to interrupt the user** | Enqueues events to Attention Queue |

### 3.2. Hierarchical Goal-to-Execution Model

Users think in terms of goals and outcomes, not isolated database tables. Kooki models these connections:

```
GOAL (e.g. "Prepare and Ship Poiesis V1.1")
  │
  ├── Project ("Poiesis V1.1 Staging")
  │     ├── Task A: "Complete Laya Dataset" [DONE]
  │     ├── Task B: "Run Evaluation Benchmarks" [IN_PROGRESS, depends_on: A]
  │     └── Task C: "Deploy Checkpoint" [READY, depends_on: B]
  │
  ├── Milestone / Deadline: "Friday, 18:00 IST" (Hard Deadline)
  │
  ├── Scheduled Calendar Blocks (Deep Work: 09:00 - 11:30)
  │
  └── Reminders & Follow-ups (Follow up on benchmark metrics)
```

---

## 4. Core Subsystem Architecture

```text
                                  KAIRO (Manager)
                                         │
                                   User Objective
                                         │
                                         ▼
                                   KOOKI (Organizer)
                                         │
                   ┌─────────────────────┼─────────────────────┐
                   ▼                     ▼                     ▼
          Planning Engine         Workload Engine       Attention Queue
                   │                     │                     │
                   └─────────────────────┼─────────────────────┘
                                         │
                           Personal Operations Subsystems
                   ┌──────────────┬──────┴──────┬──────────────┐
                   ▼              ▼             ▼              ▼
                 Tasks         Calendar      Routines      Reminders
                   │              │             │              │
                   └──────────────┼─────────────┴──────────────┘
                                  ▼
                            Email & Comms
                                  │
                                  ▼
                           Follow-Up Engine
                                  │
                                  ▼
                   Structured Events (to Kairo / EventBus)
```

### 4.1. Planning & Workload Feasibility Engine
The planning engine rejects fantasy schedules:
$$\text{Feasibility} = \text{Available Free Time} - \sum (\text{Estimated Workload of Planned Tasks})$$

When $\text{Feasibility} < 0$, Kooki flags a **Schedule Overload**:
1. Identifies the shortfall (e.g. 3 hours deficit).
2. Generates deterministic proposals (e.g. postpone soft-deadline tasks, reschedule optional calendar blocks).
3. Transmits an event to Kairo to present conversational options.

### 4.2. Conflict Detection Engine
Deterministic detection of overlapping commitments:
- Overlapping calendar events.
- Deadlines falling inside existing busy blocks.
- Routines scheduled simultaneously with fixed meetings.

### 4.3. Natural Language Temporal Normalizer
Voice commands arrive as ambiguous natural language strings. Kooki maps them using a two-pass architecture:

```mermaid
flowchart LR
    NL["User Utterance\n'Remind me tomorrow morning'"] --> LLM["LLM Interpretation\n{period: 'morning', offset_days: 1}"]
    LLM --> Det["Deterministic Time Service\nResolves user timezone & morning=09:00"]
    Det --> Valid["Validated ISO8601 String\n2026-10-25T09:00:00Z"]
    Valid --> Tool["Tool Execution\ncreate_reminder(...)"]
```

### 4.4. Routine Intelligence & Adaptation
- **Tracking:** Records routine trigger times vs. actual user completion times.
- **Pattern Learning:** Detects repeated adjustments (e.g. user postpones 08:00 workout to 18:00 4 times in a week).
- **Proactive Adaptation:** Prompts the user through Kairo: *"You've moved your workout to 6 PM four times this week. Would you like me to update your routine schedule?"*

### 4.5. Follow-Up & Commitment Engine
Transitions from passive notifications to active task closure:
```
INTENTION → TASK CREATED → REMINDER FIRED → FOLLOW-UP CHECK → STATE UPDATE
```
- Tracks interpersonal commitments extracted from conversational context (e.g. *"I promised John I would send the slide deck by Thursday"*).
- Follows up on completion status after deadline passage.

---

## 5. Architectural Implementation Principles

### 5.1. The Hybrid Split: LLM vs. Deterministic Core

| Capability | Execution Engine | Rationale |
| :--- | :--- | :--- |
| **Natural Language Understanding** | LLM | Entity extraction, colloquial expressions, intention inference. |
| **Temporal Parsing (Resolution)** | Deterministic (`TimeService`) | Eliminates LLM date calculation errors, leap year/timezone bugs. |
| **Conflict & Overlap Detection** | Deterministic Code | Pure interval arithmetic ($[s_1, e_1] \cap [s_2, e_2]$); avoids LLM token waste. |
| **Task State Transitions** | Deterministic Finite State Machine | Strict transition gates: `backlog` → `ready` → `in_progress` → `done`. |
| **Permission Validation** | Deterministic (`PolicyEngine`) | Hardcoded safety rules and scope escalation. |
| **Decomposition & Synthesis** | LLM | Complex goal breakdown, multi-step schedule summarization. |

### 5.2. Task State State Machine
Tasks move beyond binary `todo` / `done`:

```mermaid
stateDiagram-v2
    [*] --> Backlog
    Backlog --> Ready : Dependencies resolved
    Ready --> InProgress : Started
    InProgress --> Blocked : Waiting on external artifact / user
    Blocked --> InProgress : Blocker cleared
    InProgress --> Completed : Finished & verified
    InProgress --> Cancelled : Abandoned
    InProgress --> Deferred : Rescheduled
```

### 5.3. Attention Queue (Proactive Gatekeeping)
Kooki does not arbitrarily speak aloud or disrupt the audio pipeline. Instead, it pushes priority items to an **Attention Queue**:

```text
Attention Queue Priorities:
├── 🔴 CRITICAL (P0): Imminent hard deadline breach (< 60 min), severe schedule collision.
├── 🟠 HIGH (P1): Blocked priority task, unconfirmed high-stakes follow-up.
├── 🟡 MEDIUM (P2): Routine deviation, upcoming soft deadline.
└── 🟢 LOW (P3): Low-priority task backlog reminders.
```

Kairo evaluates this queue at opportune turn transitions or background ticks to decide whether to speak or notify.

### 5.4. Cross-Agent Event Emission
Kooki communicates operational status to Kairo via structured events (`OrganizerResultEvent`):

```json
{
  "event_type": "SCHEDULE_CONFLICT_DETECTED",
  "severity": "high",
  "conflict": {
    "conflicting_ids": ["event_cal_492", "task_831"],
    "overlap_start": "2026-10-25T14:00:00Z",
    "overlap_end": "2026-10-25T15:30:00Z",
    "summary": "Meeting with Lead Architect overlaps with 90-minute Deep Work block"
  }
}
```

---

## 6. Implementation Guardrails (V1.1 & V1.2 Scope)

> [!IMPORTANT]
> **Maintain Focus on Current Milestones:**
> - **V1.1 Scope:** Ensure 100% test pass on existing 12 tools (Tasks, Routines, Calendar, Reminders, Email). Solidify `AliasChoices`, error formatting, and natural language relative time parsing.
> - **V1.2 Scope:** Implement Task Dependencies, Projects table, Conflict Detection, and Workload feasibility tools as outlined in [`docs/Tasks/Poiesis_V1.2_Tasks.md`](file:///home/avinash/projects/Aither_Project/docs/Tasks/Poiesis_V1.2_Tasks.md).
> - **Do Not Pre-implement V1.3+:** Keep Follow-Up and Adaptive Habits deferred until V1.2 stability criteria are satisfied.
