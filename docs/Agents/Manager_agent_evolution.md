# Manager Agent (Kairo) Evolution Specification

**Document Version:** 1.0  
**Status:** Living Architecture & Roadmap  
**Target Subsystem:** Manager Agent Core (`src/poiesis/manager/`)  
**Related Documents:**
- [`docs/Architecture/Poiesis_Final_Architecture_Reference.md`](file:///home/avinash/projects/Aither_Project/docs/Architecture/Poiesis_Final_Architecture_Reference.md)
- [`docs/Agents/prompt-specification.md`](file:///home/avinash/projects/Aither_Project/docs/Agents/prompt-specification.md)
- [`docs/Architecture/v1.2-extension-layer-spec.md`](file:///home/avinash/projects/Aither_Project/docs/Architecture/v1.2-extension-layer-spec.md)

---

## 1. Executive Summary

> **"Kairo is not the agent that does everything; Kairo is the executive agent responsible for making sure the right thing gets done by the right agent, safely, correctly, and completely."**

In early iterations, Kairo acted primarily as an intent classifier, direct conversational fallback, and rudimentary router. The architectural target for Kairo is a full **Executive Supervisor and Orchestrator**. 

Rather than inflating prompts or using brute-force large language models, Kairo's evolution focuses on structured systemic capabilities: formal agent contracts, an objective decomposition engine, bidirectional peer-agent collaboration, verification loops, and goal-oriented memory.

---

## 2. Staged Evolution Roadmap

```mermaid
flowchart TD
    L1["Level 1 (V1.0)\nBasic Classification\nLaya → Direct/Organizer"]
    L2["Level 2 (V1.1)\nReliable Orchestration\nSchema Alignment & Zero Fallback Failures"]
    L3["Level 3 (V1.2)\nCapability System\nMCP + Skills + Permissions + AgentRegistry"]
    L4["Level 4 (V1.3)\nResearcher Integration\nFirst Specialist Delegation & Report Synthesis"]
    L5["Level 5 (V1.4)\nCoder Integration\nRepo Auditing, Sandbox Exec & Diff Verification"]
    L6["Level 6 (V2.0)\nObjective Engine\nMulti-step Planning, Verification & Persistent Jobs"]
    L7["Level 7 (V3+)\nProactive Supervision\nAutonomous Supervision & Long-running Objectives"]

    L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7
```

### Progression Matrix

| Level | Milestone | Primary Question / Behavior | Technical Scope |
| :--- | :--- | :--- | :--- |
| **Level 1** | **V1.0** | *"What does the user want?"* | Basic Laya intent gating; text classification fallback. |
| **Level 2** | **V1.1** | *"Which agent or tool should handle this?"* | Deterministic routing, robust schema parsing (`AliasChoices`), zero hallucination. |
| **Level 3** | **V1.2** | *"What capability is needed to achieve this?"* | Capability Registry, unified Agent Registry, Skills, MCP interface. |
| **Level 4** | **V1.3** | *"Delegate research objective and synthesize results."* | Specialist delegation to Researcher, source citation & uncertainty grading. |
| **Level 5** | **V1.4** | *"Delegate technical build/debug workflow."* | Specialist delegation to Coder, diff inspection, sandboxed tests. |
| **Level 6** | **V2.0** | *"Decompose objective, assign parts, verify outcomes."* | Tree Agent Engine, stateful Job DAGs, verification loops. |
| **Level 7** | **V3+** | *"Anticipate next action, monitor goals proactively."* | Ambient goal supervision, peer-to-peer delegation, user state modeling. |

---

## 3. Core Architectural Upgrades

### 3.1. Objective Engine & Tree Decomposition
Moving from flat single-turn routing to hierarchical objective tracking:

```
OBJECTIVE: "Prepare user for technical interview next Friday"
├── [Researcher Specialist]
│   ├── Analyze company tech stack & recent engineering blogs
│   └── Synthesize frequent system design & domain questions
├── [Organizer Specialist]
│   ├── Schedule daily 90-minute preparation blocks
│   └── Configure deadline reminders
└── [Coder Specialist]
    ├── Curate focused algorithm practice problems
    └── Verify solution test harnesses locally
```

### 3.2. Closed-Loop Planning & Verification
Delegation must be treated as a managed job rather than an unmonitored function call:

```mermaid
flowchart TD
    Understand["1. Understand Objective"] --> Plan["2. Construct Action DAG"]
    Plan --> Delegate["3. Delegate to Specialist"]
    Delegate --> Execute["4. Specialist Executes"]
    Execute --> Observe["5. Ingest Result Artifacts"]
    Observe --> Verify{"6. Verify Contract"}
    Verify -- Passed --> Report["7. Synthesize & Report to User"]
    Verify -- Failed --> Replan["8. Refine Directive & Re-delegate"]
    Replan --> Delegate
```

**Verification Invariant:** An agent reporting "done" is insufficient. Kairo verifies the artifact against domain criteria:
- **Organizer Verification:** Verify database rows exist in `tasks`, `calendar_events`, or `reminders`.
- **Researcher Verification:** Inspect citation count, primary source verification, and recency timestamps.
- **Coder Verification:** Audit git diffs, ensure test suites pass (e.g. 14/14 tests green), and check error exit codes.

### 3.3. Agent Contracts
Before introducing multiple specialists, every agent must publish a formal typed capability contract:

```yaml
agent:
  id: researcher
  purpose:
    - web_research
    - document_analysis
    - evidence_collection
  capabilities:
    - web_search
    - webpage_reader
    - pdf_reader
  constraints:
    - cannot: send_email
    - cannot: modify_database
    - cannot: execute_shell
  input_schema:
    objective: string
    depth: "quick" | "deep"
  output_schema:
    summary: string
    sources: list[SourceRecord]
    confidence: float
    unresolved_questions: list[string]
```

### 3.4. Dynamic Capability Registry
Kairo decouples routing from hardcoded agent names. Instead, routing resolves through capability domains:

```
Capability Registry:
  calendar.read       → Organizer
  calendar.write      → Organizer
  web.research        → Researcher
  document.analyze    → Researcher
  repository.read     → Coder
  code.modify         → Coder
  test.execute        → Coder
```

---

## 4. Multi-Agent Coordination & Supervision

### 4.1. Cross-Agent Workflow Pipeline
Specialists can consume outputs produced by peer agents, moderated and verified by Kairo:

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Kairo as Manager (Kairo)
    participant Researcher as Specialist (Researcher)
    participant Sales as Specialist (Sales)
    
    User->>Kairo: "Find 20 matching software companies and prepare outreach."
    Kairo->>Researcher: Formulate target search & evaluate decision makers
    Researcher-->>Kairo: Return verified company dataset & profiles
    Kairo->>Kairo: Verify dataset meets quality threshold
    Kairo->>Sales: Generate personalized drafts using verified data
    Sales-->>Kairo: Return email draft batch
    Kairo->>User: "Drafted 20 outreach emails. Ready for review."
```

### 4.2. Persistent Job Engine
To support long-running workflows across turns and background ticks:

```text
Job Record:
├── id: UUID
├── objective: string
├── status: pending | active | blocked | completed | failed
├── priority: low | medium | high | critical
├── assigned_specialist: string
├── dependencies: list[UUID]
├── permission_tier: int
├── artifacts: dict[string, any]
└── verification_result: VerificationStatus
```

### 4.3. Shared Workspace (Blackboard Architecture)
Prevents context-window bloat by storing execution state outside prompt history:

| Workspace Partition | Content Stored | Access Pattern |
| :--- | :--- | :--- |
| **`objective`** | Current top-level user goal | Read by all agents |
| **`findings`** | Extracted facts, documentation references | Written by Researcher |
| **`artifacts`** | Code diffs, file trees, test reports | Written by Coder |
| **`decisions`** | Approvals, user confirmations | Managed by Policy / Kairo |
| **`context_summary`** | Rolling distillation for conversational LLM | Managed by MemoryService |

---

## 5. Intelligence, Memory & Safety Governance

### 5.1. Goal & Preference Modeling
Expands short-term episodic memory into a hierarchical user model:

```text
USER GOALS (Persistent)
├── Career & Technical Growth
│   ├── Master Distributed Systems
│   └── Complete AI Engineering Roadmap
└── Projects
    ├── Ship Poiesis V1.1
    └── Deploy Local-First Voice Pipeline
```

### 5.2. Calibrated Uncertainty ("Don't Know" State)
Kairo explicitly handles ambiguity and uncertainty instead of hallucinating:

```text
Decision Matrix:
├── Confident + Safe             → Execute immediately (Tier 1/2)
├── Confident + High Impact      → Request explicit user confirmation (Tier 3/4)
├── Incomplete Information       → Delegate sub-task to Researcher
├── Conflicting Information      → Surface conflict to user; ask targeted clarification
└── Low Confidence               → Graceful conversational fallback
```

### 5.3. Proactive Interaction Principles
Proactivity is strictly bounded to prevent intrusive or repetitive interruptions:
- **Observation First:** Kairo monitors pending jobs, deadlines, and schedule conflicts in background ticks.
- **Proposal, Not Unsolicited Execution:** Proactive events propose actions rather than executing mutations without permission.
- **Context-Aware Cadence:** Check user state (e.g. active deep work vs. idle) before initiating proactive audio prompts.

---

## 6. Implementation Guardrails

> [!IMPORTANT]
> **Adhere Strictly to the Staged Roadmap.**
> Do not introduce Level 6 (Objective Engine / DAGs) into V1.1. Level 2 (Reliable Orchestration) must be completed and validated against test suites first:
> - Fix argument & schema mismatches.
> - Ensure 100% correct tool dispatch on baseline domains (Tasks, Calendar, Routines, Reminders, Email, System).
> - Stabilize Laya classification and low-latency fast-paths.
