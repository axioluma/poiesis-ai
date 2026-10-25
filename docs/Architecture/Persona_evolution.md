# Persona & Identity Engine Evolution Specification

**Document Version:** 1.0  
**Status:** Living Architecture & Roadmap  
**Target Subsystems:** Skin & Persona Engine (`src/poiesis/skins/`), Presentation & HUD Layers  
**Related Documents:**
- [`docs/Architecture/skin-persona-system.md`](file:///home/avinash/projects/Aither_Project/docs/Architecture/skin-persona-system.md)
- [`docs/Agents/Manager_agent_evolution.md`](file:///home/avinash/projects/Aither_Project/docs/Agents/Manager_agent_evolution.md)
- [`docs/Agents/prompt-specification.md`](file:///home/avinash/projects/Aither_Project/docs/Agents/prompt-specification.md)
- [`docs/Architecture/Poiesis_Final_Architecture_Reference.md`](file:///home/avinash/projects/Aither_Project/docs/Architecture/Poiesis_Final_Architecture_Reference.md)

---

## 1. Executive Summary

> **"You do not create a convincing, JARVIS-grade companion by engineering a longer system prompt. You create it by engineering a persistent behavioral system around the model."**

In Poiesis V1.0–V1.1, a **Skin** is primarily a presentation wrapper: it pairs a name, avatar, and static TTS `voice_id` with a raw text prompt prepended to the system context (`apply_skin_to_prompt()`).

While sufficient to give Kairo an executive tone and Kooki a helpful demeanor, this baseline lacks persistent identity, continuous relationship history, and behavioral agency. This specification defines the long-term evolution from a superficial **Visual/Voice Skin** to a full-fledged **Persona Runtime & Behavioral Engine**.

---

## 2. The Architectural Paradigm Shift

```mermaid
flowchart TD
    subgraph V1 ["V1.x Static Skin Layer"]
        S1["Skin Model\n(Name, Voice ID, Accent, Avatar)"]
        S2["Single Persona Text String\n(personality_description)"]
        S1 --> S3["Prompt Prepend\napply_skin_to_prompt()"]
        S2 --> S3
    end

    subgraph Target ["Target Persona Runtime Engine"]
        P1["Persona Constitution\n(Archetype, Behavioral Rules, Decision Policy)"]
        P2["User Model\n(Work Habits, Friction Points, Technical Profile)"]
        P3["Relationship Memory\n(Shared History, Past Regrets, Promises)"]
        P4["Initiative & Interruption Engine\n(Utility vs. Annoyance Scoring)"]
        
        P1 --> Runtime["Persona Runtime"]
        P2 --> Runtime
        P3 --> Runtime
        P4 --> Runtime
        
        Runtime --> AgentLoop["Agent Reasoning Core"]
        AgentLoop --> Expression["Expression Engine\n(Prosody, Cadence, Emotion)"]
        Expression --> Audio["Speech & Avatar State"]
    end
```

---

## 3. Core Persona Subsystems

### 3.1. Persona Constitution
Replaces unconstrained prompt paragraphs with structured, typed behavioral constraints:

```yaml
persona:
  identity:
    name: Kairo
    role: Executive AI
    archetype: strategic_partner

  relationship:
    user_role: principal
    agent_role: subordinate_advisor

  traits:
    - calm
    - decisive
    - observant
    - protective
    - intellectually_honest

  communication:
    verbosity: adaptive
    directness: high
    humor: dry
    warmth: medium
    formality: medium

  behavioral_principles:
    - challenge_irrational_decisions: true
    - protect_user_attention: true
    - prioritize_long_term_goals: true
    - admit_uncertainty: true
    - never_claim_unverified_work: true

  initiative:
    proactive_level: high
    interruption_threshold: medium
    suggestion_frequency: adaptive

  decision_style:
    risk_tolerance: medium
    default_mode: analytical
```

### 3.2. User Model & Pattern Inference
The assistant must maintain a verified model of the user rather than re-reading generic transcripts:

```text
USER MODEL (Persistent Profile)
├── Communication Preferences
│   ├── Prefers direct 1-2 sentence answers
│   └── Dislikes superficial conversational filler
├── Work & Execution Patterns
│   ├── High task creation, prone to project drift
│   └── Peak deep work: 09:00 - 11:30 IST
├── Technical Preferences
│   ├── Python 3.11+, Pydantic v2, Asyncio, Fast-path Caching
│   └── Local-first / privacy-prioritized architecture
└── Long-Term Commitments
    └── Poiesis milestone delivery, interview readiness
```

> [!IMPORTANT]
> **Memory Extraction Gate:** LLMs must never write directly into the permanent User Model. Memory candidates pass through an extraction pipeline with confidence scoring, temporal decay, and contradiction resolution.

### 3.3. Relationship & Shared History Memory
A companion AI remembers shared triumphs, past failures, and architectural decisions made together:

| Memory Category | Example Context | Operational Impact |
| :--- | :--- | :--- |
| **Past Regrets** | *"User regretted introducing abstractions too early in V1."* | Kairo actively challenges premature abstractions. |
| **Shared Milestones** | *"Successfully deployed FP16 Laya on RTX 4050."* | Grounded reference point for hardware benchmarks. |
| **Interpersonal Commitments**| *"Promised lead engineer to send code diff by Thursday."* | Kooki highlights the commitment in daily briefings. |

### 3.4. State of Mind (Operational State)
Simulates an operational cognitive context per turn without attempting artificial consciousness:

```python
@dataclass
class AgentOperationalState:
    current_focus: str              # Active objective / domain
    pending_task_count: int         # Task load pressure
    relationship_familiarity: float # 0.0 to 1.0 (scales conversational warmth)
    urgency_level: float            # Scaled by approaching hard deadlines
    proactive_score: float          # Likelihood of suggesting unprompted actions
```

When deadlines breach or drift occurs, `urgency_level` rises, shifting Kairo's speech register from relaxed executive coordination to concise, urgent directives.

---

## 4. Initiative & Proactive Interruption Engine

A true assistant does not speak solely when spoken to; it anticipates. However, unsolicited audio is high-risk.

### Interruption Scoring Formula
$$\text{Score} = \frac{\text{Importance} \times \text{Urgency} \times \text{Confidence}}{\text{User Busy Factor} \times \text{Annoyance Probability}}$$

```text
Decision Matrix:
├── Score ≥ 0.85       → Speak immediately (Barge-in / Audio Alert)
├── 0.50 ≤ Score < 0.85 → Enqueue into HUD visual notification queue (Silent)
└── Score < 0.50       → Log to background state; do not interrupt
```

---

## 5. Expression & Presentation Layer

### 5.1. Voice Prosody & Speech Performance
Beyond static TTS voices, output strings receive structured expressive markers prior to audio synthesis:

```json
{
  "speech_text": "We are drifting. You committed to finishing this milestone yesterday.",
  "performance": {
    "speed": 0.95,
    "pause_ms_before": 250,
    "pitch_shift": -1.0,
    "emphasis_tokens": ["drifting", "yesterday"]
  }
}
```

### 5.2. Behavioral Avatar Controller (Hexagonal HUD)
The avatar state changes deterministically based on pipeline events:

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Listening : Silero VAD Voice Detected
    Listening --> Thinking : Transcript Final / Laya Classification
    Thinking --> Speaking : TTS First Audio Packet Streamed
    Speaking --> Idle : Audio Playback Completed
    Thinking --> Warning : Schedule Overload / Risk Escalation
    Warning --> Speaking : Present Options
```

---

## 6. Staged Implementation Roadmap

```
V1.1 (Current):
  - Presentation Skin: name, voice_id (Aura/Kokoro), static personality_description, accent color.
  - Basic mode switching via SkinManager.

V1.2 / V1.3:
  - Phase 1: Structured Persona Constitution (YAML-based schemas).
  - Phase 2: User Model & extraction pipeline (semantic Chroma + SQLite).
  - Phase 3: Relationship & commitment memory records.
  - Phase 4: Proactive Interruption Engine (HUD silent-queue vs voice).

V2.0+:
  - Dynamic speech prosody markup.
  - Fully reactive hexagonal HUD state machine (WebGL / Canvas).
  - Cross-agent persona synchronization.
```
