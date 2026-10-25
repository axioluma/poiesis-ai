---
last_updated: 2026-10-24
status: Target / Long-Term Architecture
title: Poiesis --- Final System Architecture Reference
version: 1.0
---

# Poiesis --- Final System Architecture Reference

> **Poiesis is a local-first, voice-first personal execution layer that
> turns thoughts into actions without breaking the user's workflow.**

This document is the **long-term architectural reference** for the
complete Poiesis project.

It defines:

-   the product architecture
-   the agent hierarchy
-   the voice pipeline
-   routing and orchestration
-   memory
-   tools, MCP, and skills
-   permissions and safety
-   proactive behavior
-   specialist agents
-   skin/personality architecture
-   marketplace and points economy
-   local/BYOK/subscription execution
-   desktop and cloud boundaries
-   data and storage
-   observability and testing
-   deployment
-   security and privacy
-   the staged path from V1.1 to the final system

It is intentionally broader than the current implementation. **Future
components described here are architectural targets, not claims that
they already exist.**

------------------------------------------------------------------------

# 1. Product Vision

Poiesis should not become another chatbot, another voice assistant, or
merely another multi-agent framework.

The final product is a **personal AI operating layer**.

The user should be able to speak naturally:

> "I need to finish this project by Friday."

Poiesis should be able to understand the objective, determine what needs
to happen, organise the work, delegate specialist work, execute approved
actions, remember relevant context, monitor progress, and report back.

The system should feel less like:

> "Here is an AI that answers questions."

and more like:

> "Here is an intelligent digital team working under my direction."

## 1.1 Core Product Principles

### Voice first

Voice is the primary interface.

Text and GUI remain important secondary interfaces.

### Local first

Personal data should remain on the user's machine whenever practical.

Cloud services can be used when:

-   the user chooses them
-   a capability requires them
-   a subscription includes them
-   local execution is insufficient

### User data belongs to the user

Poiesis must not sell personal data.

Private memories must not be used for model training without explicit
user opt-in.

### Agents reason; tools execute

``` text
Agent = reasoning + decision making
Tool  = deterministic execution
```

The agent should not directly implement deterministic operations when a
tool can perform them safely.

### Policy controls authority

``` text
Policy
   ↓
What is allowed?
Manager
   ↓
Who should handle it?
Agent
   ↓
How should it be solved?
Tool
   ↓
Execute the operation
Memory
   ↓
Provide relevant context
LLM
   ↓
Provide intelligence
Voice
   ↓
Provide the interaction layer
```

### No random proactivity

Poiesis should not interrupt the user simply to appear intelligent.

Proactive behavior must be grounded in something meaningful:

-   deadline
-   task
-   routine
-   schedule
-   commitment
-   explicit automation
-   important system event
-   user-defined preference

### Human interaction without pretending to be human

Agents can have:

-   personality
-   tone
-   humor
-   conversational style
-   voice
-   visual identity
-   relationship context

But the system should never deliberately misrepresent an AI as a human
being.

------------------------------------------------------------------------

# 2. Product Identity

## 2.1 Product

**Poiesis**

Poiesis is the personal AI execution system.

## 2.2 Parent Company

The parent company should remain independent from the Poiesis product
name.

The company can eventually own:

-   Poiesis
-   developer products
-   creator products
-   agent infrastructure
-   marketplace products
-   other AI applications

## 2.3 Agent Identities

The initial agent identities are:

  Capability      Default Skin   Role
  --------------- -------------- ---------------------------
  Manager         Kairo          Executive / supervisor
  Organizer       Kooki          Personal operations
  Researcher      Future skin    Research and intelligence
  Coder           Future skin    Software engineering
  Sales           Future skin    Outreach and sales
  Finance         Future skin    Financial operations
  Video Creator   Future skin    Video and social content

The names of future skins are not architectural dependencies.

------------------------------------------------------------------------

# 3. High-Level Final Architecture

``` text
                              USER
                               │
                ┌──────────────┴──────────────┐
                │                             │
             VOICE                           GUI
                │                             │
                └──────────────┬──────────────┘
                               │
                       INTERACTION LAYER
                               │
                    ┌──────────┴──────────┐
                    │                     │
                   STT                   TEXT
                    │                     │
                    └──────────┬──────────┘
                               │
                         INPUT NORMALIZER
                               │
                               ▼
                             LAYA
                     Fast System-1 Router
                               │
             ┌─────────────────┼─────────────────┐
             │                 │                 │
        Direct Safe       Manager Route      Specialist
          Dispatch              │               Mode
             │                 ▼                 │
             │               KAIRO               │
             │          Executive Manager        │
             │                 │                 │
             │        ┌────────┼────────┐        │
             │        │        │        │        │
             │      Policy   Memory   Planner     │
             │        │        │        │        │
             │        └────────┼────────┘        │
             │                 │                 │
             │        Capability Registry       │
             │                 │                 │
             │        ┌────────┼────────┐        │
             │        ▼        ▼        ▼        │
             │      Kooki   Researcher  Coder    │
             │        │        │        │        │
             │        └────────┼────────┘        │
             │                 │                 │
             │        Future Specialist Agents  │
             │                 │                 │
             └─────────────────┼─────────────────┘
                               │
                        TASK / JOB SYSTEM
                               │
                    ┌──────────┴──────────┐
                    │                     │
                EXECUTION             VERIFICATION
                    │                     │
                    └──────────┬──────────┘
                               │
                         RESULT MANAGER
                               │
                    ┌──────────┴──────────┐
                    │                     │
                   TTS                GUI UPDATE
                    │                     │
                 SPEAKER                 HUD
```

------------------------------------------------------------------------

# 4. Architectural Layers

Poiesis is divided into the following logical layers:

``` text
1. Interaction
2. Voice
3. Fast Routing
4. Orchestration
5. Agents
6. Planning
7. Policy
8. Memory
9. Tools
10. MCP
11. Skills
12. Job / State Management
13. Verification
14. Proactivity
15. Persistence
16. Observability
17. Billing / Entitlements
18. Marketplace
19. Desktop Runtime
20. Optional Cloud Services
```

Each layer should have a clear responsibility.

------------------------------------------------------------------------

# 5. Interaction Layer

The interaction layer is how the user communicates with Poiesis.

## 5.1 Voice

Primary interaction:

``` text
Microphone
   ↓
Audio Capture
   ↓
VAD
   ↓
STT
   ↓
Transcript
```

## 5.2 Text

The GUI should support text input for:

-   accessibility
-   debugging
-   silent environments
-   configuration
-   long-form requests
-   developer workflows

## 5.3 GUI / HUD

The GUI should provide:

-   current agent
-   agent state
-   listening state
-   thinking state
-   tool execution state
-   task state
-   notifications
-   active jobs
-   memory controls
-   settings
-   skin selection
-   usage
-   subscription state
-   marketplace
-   points balance

The visual identity should use the planned **hexagonal design
language**.

------------------------------------------------------------------------

# 6. Voice Architecture

``` text
Microphone
    ↓
Audio Capture
    ↓
Acoustic Echo Cancellation
    ↓
Noise Calibration
    ↓
Silero VAD
    ↓
Streaming STT
    ↓
Transcript / Partial Transcript
    ↓
Laya
    ↓
Kairo / Specialist / Direct Dispatch
    ↓
LLM
    ↓
Tool / Agent execution
    ↓
Response stream
    ↓
TTS
    ↓
Playback Queue
    ↓
Speaker
```

## 6.1 Audio Capture

The audio subsystem should use asynchronous buffered audio.

Target characteristics:

-   16 kHz mono PCM for compatible STT providers
-   ring-buffered capture
-   device selection
-   reconnect handling
-   microphone state management

## 6.2 Acoustic Echo Cancellation

AEC prevents Poiesis speech from being reinterpreted as user speech.

Target implementation:

-   WebRTC AEC3 or equivalent

## 6.3 VAD

Silero VAD is the primary VAD target.

Responsibilities:

-   speech detection
-   speech start
-   speech end
-   pre-speech buffering
-   barge-in support
-   false-trigger reduction

## 6.4 STT Provider Abstraction

Poiesis should never hard-code the entire system around one STT
provider.

``` text
BaseSTTProvider
    ├── Deepgram
    ├── Whisper
    ├── SenseVoice
    ├── Moonshine
    └── Edge / lightweight providers
```

The STT router selects a provider based on:

-   local mode
-   cloud mode
-   latency
-   availability
-   hardware
-   user configuration

## 6.5 STT Failure Handling

If cloud STT fails:

``` text
Cloud STT failure
      ↓
Retry
      ↓
Provider unavailable?
      ↓
Local fallback if configured
      ↓
Otherwise graceful failure
```

The voice daemon must not crash because of provider failure.

------------------------------------------------------------------------

# 7. Laya --- Fast System-1 Routing

Laya is the fast classification layer.

It exists to avoid using a large generative model for every routing
decision.

## 7.1 Responsibilities

Laya should classify structured intent such as:

``` text
SYSTEM_CONTROL
ORGANIZER_READ
ORGANIZER_MUTATION
MEMORY
GENERAL
RESEARCH
CODING
FUTURE_SPECIALIST
```

The exact taxonomy can evolve.

## 7.2 Laya Decision

``` text
Transcript
    ↓
Laya
    ↓
High confidence?
   / \
 yes  no
  │    │
  │    ▼
  │  Kairo
  │
  ▼
Direct route / specialist route
```

Laya should not make irreversible decisions merely because it is fast.

High-risk actions still pass through policy and appropriate execution
controls.

## 7.3 Laya Fallback

Low confidence should result in:

``` text
Laya
 ↓
Kairo
 ↓
LLM reasoning
```

The system should prefer a slower correct route over a fast incorrect
action.

------------------------------------------------------------------------

# 8. Kairo --- Manager / Executive Agent

Kairo is the top-level orchestration layer.

Kairo is **not** the agent that performs every operation.

Kairo's responsibility is:

``` text
Understand
   ↓
Decide
   ↓
Plan
   ↓
Delegate
   ↓
Supervise
   ↓
Verify
   ↓
Report
```

## 8.1 Kairo Responsibilities

-   understand user intent
-   interpret objectives
-   decide direct answer vs execution
-   select specialists
-   delegate tasks
-   manage multi-step workflows
-   maintain execution state
-   combine specialist results
-   resolve agent conflicts
-   request clarification
-   enforce high-level policy
-   decide when to ask for approval
-   monitor long-running jobs
-   provide final user-facing response

## 8.2 Kairo Should Not Own

Kairo should not directly own:

-   task CRUD
-   calendar CRUD
-   email execution
-   research execution
-   code modification
-   financial transactions
-   social posting
-   video rendering

Those belong to specialized capabilities.

------------------------------------------------------------------------

# 9. Kairo Objective Engine

The final Manager should reason about **objectives**, not only
individual messages.

Example:

``` text
Objective:
Launch my portfolio website
```

Kairo decomposes:

``` text
Objective
 ├── Research
 │    └── Review current portfolio standards
 │
 ├── Coder
 │    ├── Implement website
 │    ├── Test
 │    └── Deploy
 │
 └── Organizer
      ├── Create milestones
      └── Schedule work
```

The objective remains active until:

-   completed
-   cancelled
-   blocked
-   explicitly abandoned

------------------------------------------------------------------------

# 10. Kairo Planning Loop

``` text
USER REQUEST
    ↓
UNDERSTAND
    ↓
CREATE / UPDATE OBJECTIVE
    ↓
PLAN
    ↓
CHECK PERMISSIONS
    ↓
DELEGATE
    ↓
EXECUTE
    ↓
OBSERVE
    ↓
VERIFY
    ↓
SUCCESS?
   /   \
 YES    NO
  │      │
  ▼      ▼
REPORT  REPLAN
```

A failed specialist result should not automatically become a
user-visible failure.

Kairo should first determine whether:

-   the task can be retried
-   another agent can solve it
-   more research is needed
-   user input is required
-   permissions are missing
-   the task should be stopped

------------------------------------------------------------------------

# 11. Capability Registry

Agents should be discovered by **capabilities**, not hard-coded names.

Example:

``` yaml
calendar.read: organizer
calendar.write: organizer

task.read: organizer
task.write: organizer

research.web: researcher
research.documents: researcher

code.read: coder
code.write: coder
code.test: coder

sales.research: researcher
sales.outreach: sales
sales.followup: sales

finance.analysis: finance
finance.transaction: finance
```

This allows agents to evolve without rewriting Kairo's routing logic.

------------------------------------------------------------------------

# 12. Agent Contract

Every specialist should expose a structured contract.

Example:

``` yaml
agent:
  id: researcher

purpose:
  - research
  - evidence_collection
  - document_analysis

capabilities:
  - web_research
  - source_analysis
  - document_analysis

permissions:
  - read_web
  - read_documents

restrictions:
  - cannot_send_email
  - cannot_execute_financial_transaction

input:
  objective: string
  context: object

output:
  summary: string
  findings: array
  sources: array
  confidence: number
  unresolved_questions: array
```

This prevents the Manager from needing to understand implementation
details.

------------------------------------------------------------------------

# 13. Kooki --- Organizer / Personal Operations Agent

Kooki owns the user's operational life.

Core domains:

``` text
Tasks
Routines
Calendar
Reminders
Email
Projects
Commitments
Workload
Follow-ups
Attention
```

## 13.1 Tasks

Capabilities:

-   create
-   read
-   update
-   complete
-   delete
-   prioritize
-   set deadline
-   change status
-   add dependencies
-   estimate effort
-   associate with project/objective

## 13.2 Task State

Recommended state model:

``` text
BACKLOG
READY
IN_PROGRESS
BLOCKED
WAITING
COMPLETED
CANCELLED
DEFERRED
```

## 13.3 Routines

Capabilities:

-   create
-   read
-   update
-   delete
-   pause
-   resume
-   modify recurrence
-   track completion
-   detect repeated postponement
-   propose schedule adjustments

Kooki should propose adaptive changes rather than silently changing
routines.

## 13.4 Calendar

Capabilities:

-   create
-   read
-   update
-   delete
-   find availability
-   detect conflicts
-   schedule work blocks
-   move flexible events
-   preserve hard commitments

## 13.5 Reminders

Capabilities:

-   one-time
-   recurring
-   modification
-   cancellation
-   contextual follow-up

## 13.6 Email

Email remains a tool/capability, not a separate email agent.

Capabilities:

-   search
-   read
-   draft
-   reply
-   send
-   follow-up tracking

## 13.7 Projects

Projects group:

``` text
Goal
Tasks
Milestones
Deadline
Calendar blocks
Documents
People
Emails
Progress
```

## 13.8 Commitments

Kooki should track commitments such as:

> "I told John I would send the proposal tomorrow."

A commitment contains:

``` text
person
commitment
deadline
source
status
next_action
```

## 13.9 Workload Management

Kooki should calculate:

``` text
available time
-
scheduled time
-
estimated task effort
=
remaining capacity
```

If the workload is impossible, Kooki should report the conflict instead
of creating an unrealistic schedule.

------------------------------------------------------------------------

# 14. Researcher Agent

The Researcher is the intelligence-gathering specialist.

Primary responsibilities:

-   web research
-   source discovery
-   source comparison
-   document analysis
-   knowledge extraction
-   fact gathering
-   evidence collection
-   research reports
-   structured research output

The Researcher should return evidence, not merely fluent text.

Preferred output:

``` text
Question
↓
Sources
↓
Findings
↓
Evidence
↓
Confidence
↓
Conflicts / uncertainty
↓
Conclusion
```

The Researcher should not automatically:

-   send outreach
-   make financial transactions
-   modify production code
-   publish content

Those actions belong elsewhere.

------------------------------------------------------------------------

# 15. Coder / Developer Agent

The Coder is the software engineering specialist.

Capabilities may include:

-   inspect repositories
-   understand codebases
-   search files
-   write code
-   modify code
-   run tests
-   inspect logs
-   diagnose errors
-   create commits
-   create branches
-   prepare pull requests
-   review code
-   document changes

Execution should be sandboxed.

Recommended flow:

``` text
Request
 ↓
Understand repository
 ↓
Plan
 ↓
Permission check
 ↓
Modify
 ↓
Run tests
 ↓
Inspect result
 ↓
Verify
 ↓
Report
```

The Coder should never silently perform dangerous destructive
operations.

------------------------------------------------------------------------

# 16. Future Sales Agent

Sales is a later specialist.

Responsibilities:

-   lead research coordination
-   prospect qualification
-   outreach preparation
-   outreach execution
-   follow-ups
-   CRM updates
-   response tracking
-   pipeline management
-   meeting coordination

Research should remain primarily a Researcher capability.

``` text
Researcher
   ↓
Prospect intelligence
   ↓
Sales
   ↓
Personalised outreach
   ↓
Follow-up
```

The Sales agent should not automatically send large-scale outreach
without explicit authorization and rate limits.

------------------------------------------------------------------------

# 17. Future Finance / CA Agent

The Finance agent handles financial workflows.

Potential capabilities:

-   expense management
-   budgeting
-   financial reporting
-   investment research
-   portfolio tracking
-   transaction preparation
-   tax/document organisation
-   financial planning
-   market analysis

Financial execution requires a much stricter permission model.

``` text
Analysis
   ↓
Recommendation
   ↓
User approval
   ↓
Transaction preparation
   ↓
Explicit confirmation
   ↓
Execution
```

The agent should never silently trade, transfer money, or make binding
financial decisions.

------------------------------------------------------------------------

# 18. Future Video Creator Agent

The Video Creator agent handles:

-   video ideation
-   scripting
-   storyboarding
-   asset planning
-   generation
-   editing
-   captions
-   thumbnails
-   platform formatting
-   upload preparation
-   social publishing

Potential external providers can be integrated through provider
adapters.

The architecture should not become dependent on one generation provider.

``` text
Video Creator
   ↓
Generation Provider Interface
   ├── Provider A
   ├── Provider B
   └── Local Model
```

------------------------------------------------------------------------

# 19. Agent Communication

Agents should communicate through structured jobs and events.

Avoid relying exclusively on natural-language agent-to-agent messages.

Example:

``` json
{
  "job_id": "job_123",
  "source_agent": "kairo",
  "target_agent": "researcher",
  "objective": "research_companies",
  "inputs": {},
  "constraints": {},
  "permissions": []
}
```

Result:

``` json
{
  "job_id": "job_123",
  "agent": "researcher",
  "status": "completed",
  "result": {},
  "confidence": 0.91,
  "sources": [],
  "unresolved_questions": []
}
```

------------------------------------------------------------------------

# 20. Job System

The final system should have a persistent job model.

``` text
Job
├── id
├── objective_id
├── parent_job_id
├── status
├── priority
├── owner_agent
├── assigned_agent
├── dependencies
├── permissions
├── input
├── output
├── errors
├── verification
├── created_at
├── started_at
├── completed_at
└── retry_count
```

Possible states:

``` text
PENDING
READY
RUNNING
WAITING
BLOCKED
VERIFYING
COMPLETED
FAILED
CANCELLED
```

This is the foundation for long-running agent workflows.

------------------------------------------------------------------------

# 21. Verification System

An agent saying "done" is not sufficient.

The system should verify results when verification is possible.

Examples:

### Coder

``` text
Code changed
↓
Tests
↓
Build
↓
Lint
↓
Result
```

### Researcher

``` text
Research completed
↓
Sources checked
↓
Conflicts identified
↓
Confidence calculated
```

### Organizer

``` text
Event created
↓
Calendar confirms event
↓
Success
```

### Sales

``` text
Email prepared
↓
Permission
↓
Send result
↓
Provider confirmation
```

Verification should be separated from generation whenever practical.

------------------------------------------------------------------------

# 22. Policy and Permission Architecture

Policy is a central system component.

Recommended permission levels:

``` text
LEVEL 0 — INFORMATION
Read-only / no external mutation

LEVEL 1 — SAFE LOCAL ACTION
Low-risk reversible local actions

LEVEL 2 — REVERSIBLE EXTERNAL ACTION
Calendar/task/email drafts etc.

LEVEL 3 — EXTERNAL COMMITMENT
Sending messages, publishing, modifying important external data

LEVEL 4 — HIGH RISK
Financial transactions, destructive operations, sensitive actions
```

The exact classification can evolve.

## 22.1 Confirmation Principle

``` text
Low risk + reversible
        ↓
automatic

Medium risk
        ↓
policy dependent

High risk / irreversible
        ↓
explicit confirmation
```

User-configurable permissions can reduce friction, but high-risk
safeguards must not be bypassed casually.

------------------------------------------------------------------------

# 23. Memory Architecture

Poiesis needs multiple memory layers.

``` text
                    MEMORY
                       │
       ┌───────────────┼───────────────┐
       ▼               ▼               ▼
    Working         Episodic        Semantic
    Memory          Memory          Memory
       │               │               │
 current task       events          stable facts
 current turn       history         preferences
```

## 23.1 Working Memory

Short-lived context:

-   current conversation
-   active task
-   active specialist
-   current job
-   tool results
-   temporary variables

## 23.2 Episodic Memory

Records events:

-   what happened
-   when it happened
-   what the user requested
-   previous actions
-   outcomes

## 23.3 Semantic Memory

Stable information:

-   preferences
-   user-defined facts
-   recurring patterns
-   important relationships
-   long-term goals

## 23.4 Memory Firewall

Sensitive information must be protected before being placed into model
context.

The existing design includes a context firewall for credentials, API
keys, and private sensitive information.

Memory must also support:

-   view
-   edit
-   delete
-   user control
-   provenance where practical

------------------------------------------------------------------------

# 24. Memory Ownership

Agents should not create arbitrary permanent memories.

Recommended rule:

``` text
Agent observes
   ↓
Is this useful long-term?
   ↓
Policy / memory rules
   ↓
Store only if appropriate
```

A temporary statement should not automatically become permanent user
memory.

For example:

> "I'm tired today."

should not become:

> "User is always tired."

------------------------------------------------------------------------

# 25. Vector Storage

ChromaDB or another vector database can support semantic retrieval.

Possible future abstraction:

``` text
MemoryStore
├── SQLite / relational metadata
├── Vector Store
└── Optional Graph Store
```

The architecture should keep the storage interface abstract enough to
replace ChromaDB later.

------------------------------------------------------------------------

# 26. Optional Graph Memory

A graph layer can eventually represent:

``` text
User
 ├── works_on → Project
 ├── knows → Person
 ├── prefers → Tool
 ├── committed_to → Objective
 └── uses → Agent
```

Graph memory should only be introduced when it solves real
retrieval/relationship problems.

Do not add a graph database simply because it sounds advanced.

------------------------------------------------------------------------

# 27. Tools

Tools are deterministic execution units.

Examples:

``` text
Task tools
Calendar tools
Reminder tools
Email tools
System tools
Filesystem tools
Browser tools
Research tools
Code tools
Media tools
Finance tools
```

Every tool should have:

-   name
-   description
-   schema
-   permission level
-   side-effect classification
-   timeout
-   retry policy
-   error model
-   audit event

------------------------------------------------------------------------

# 28. MCP Architecture

MCP should be treated as an **integration protocol**, not as the entire
agent architecture.

``` text
Poiesis
   ↓
MCP Client Layer
   ↓
External MCP Servers
   ├── filesystem
   ├── GitHub
   ├── browser
   ├── databases
   ├── productivity
   └── other integrations
```

Poiesis should still have native internal tools for core functionality
where tighter control and performance matter.

------------------------------------------------------------------------

# 29. Skills Architecture

Skills represent reusable agent capabilities/workflows.

Example:

``` text
skills/
├── research/
├── coding/
├── email/
├── calendar/
├── sales/
├── video/
└── finance/
```

A skill may contain:

``` text
instructions
tools
workflow
validation
examples
constraints
```

Skills should be composable.

For example:

``` text
Sales Research Skill
+
Researcher
+
Sales Agent
```

------------------------------------------------------------------------

# 30. Tools vs MCP vs Skills

These should not be confused.

  Component   Purpose
  ----------- --------------------------------------------------
  Tool        Performs an operation
  MCP         Standard way to expose/use external capabilities
  Skill       Teaches an agent how to perform a workflow
  Agent       Reasons and decides
  Manager     Orchestrates agents
  Policy      Controls authority
  Memory      Provides context

Example:

``` text
Skill:
"Research a prospect"

uses:

Researcher Agent
    ↓
Web Search Tool
    ↓
MCP Browser
    ↓
Memory
```

------------------------------------------------------------------------

# 31. LLM Architecture

Poiesis should be model-agnostic.

``` text
BaseLLMProvider
        │
        ├── Local
        │    ├── Ollama
        │    └── Other local runtime
        │
        ├── BYOK
        │    ├── OpenAI-compatible
        │    └── Other providers
        │
        └── Poiesis Cloud
             └── Managed models
```

The LLM router should select providers based on:

-   user configuration
-   subscription
-   local availability
-   latency
-   capability
-   cost
-   privacy mode
-   fallback rules

------------------------------------------------------------------------

# 32. Local / BYOK / Subscription Model

The architecture should support three major execution modes.

## Free / Local

User provides:

-   local model
-   API keys where applicable
-   external integrations

Poiesis provides the application and agent framework.

## BYOK

User provides their own:

-   LLM keys
-   STT keys
-   TTS keys
-   external service credentials

Poiesis charges for the software/features where appropriate.

## Subscription

Poiesis provides managed infrastructure.

Potentially includes:

-   managed LLM access
-   managed STT
-   managed TTS
-   hosted memory synchronization
-   premium agent capabilities
-   cloud automation
-   premium skins
-   marketplace features

------------------------------------------------------------------------

# 33. Subscription Economics

The subscription system must be designed around **usage cost**, not
simply feature count.

For each subscription tier:

``` text
Revenue
-
LLM cost
-
STT cost
-
TTS cost
-
storage
-
network
-
third-party APIs
-
payment fees
-
infrastructure
=
gross margin
```

The system should maintain usage quotas.

Possible metering dimensions:

-   LLM tokens
-   voice minutes
-   TTS characters
-   storage
-   web research operations
-   video generation
-   external API calls
-   automation executions

High-cost capabilities should consume usage credits or have explicit
limits.

------------------------------------------------------------------------

# 34. Points Economy

Points can exist as a separate in-product economy.

Potential uses:

-   normal skins
-   cosmetic animations
-   selected marketplace items
-   limited experiences
-   game rewards

Points should **not automatically be equivalent to cash**.

The economy should have:

``` text
Points earned
       ↓
Wallet
       ↓
Marketplace
       ↓
Cosmetic / feature redemption
```

## 34.1 Earning Points

Possible sources:

-   games
-   achievements
-   streaks
-   challenges
-   product engagement
-   promotional campaigns
-   referrals where appropriate

## 34.2 Advertising

Advertising can fund free point acquisition.

Example:

``` text
User plays game
    ↓
Earns points

Optional rewarded advertisement
    ↓
Additional points
```

Do not make users watch endless ads simply to use the core assistant.

The core productivity product should remain useful without ad grinding.

------------------------------------------------------------------------

# 35. Skin System

Skins are a major part of the ecosystem.

A skin is not merely a visual theme.

It can contain:

``` text
Skin
├── visual identity
├── animation set
├── voice mapping
├── personality
├── tone
├── conversational style
├── avatar
├── UI effects
└── optional behavioral preferences
```

The underlying agent capability must remain separate.

``` text
Organizer Capability
       +
Kooki Skin
```

could become:

``` text
Organizer Capability
       +
Professional Skin
```

without rewriting the Organizer.

------------------------------------------------------------------------

# 36. Skin Categories

## Normal Skins

Characteristics:

-   common
-   many copies can exist
-   free or low-cost
-   points can be used
-   generally accessible

Ownership:

``` text
User can equip
but does not uniquely own the global asset
```

## Rare Skins

Characteristics:

-   limited supply
-   unique ownership
-   higher cosmetic quality
-   potentially tradable
-   potentially transferable

Ownership:

``` text
Skin ID
   ↓
Owner ID
```

Only one owner at a time.

## Premium Skins

Characteristics:

-   highest visual quality
-   advanced animations
-   premium voice/personality packages
-   limited supply
-   potentially tradable

Premium skins can use blockchain/NFT infrastructure later if it provides
real value.

However, **NFT technology should not be a requirement for ownership.**

A normal database-backed ownership ledger is simpler and should be the
default architecture.

------------------------------------------------------------------------

# 37. Marketplace Architecture

``` text
                    MARKETPLACE
                         │
       ┌─────────────────┼─────────────────┐
       ▼                 ▼                 ▼
    Normal             Rare             Premium
       │                 │                 │
   Unlimited          Limited           Limited
       │                 │                 │
       └─────────────────┼─────────────────┘
                         ▼
                  Ownership Service
                         │
                  ┌──────┴──────┐
                  ▼             ▼
               Wallet        Inventory
```

The marketplace should maintain:

-   skin catalog
-   rarity
-   supply
-   ownership
-   pricing
-   transactions
-   transfers
-   trade history
-   fraud protection
-   entitlement verification

------------------------------------------------------------------------

# 38. Skin Security

Rare and premium skins require strong ownership controls.

Never rely only on the client.

The server should validate:

``` text
User
+
Skin ID
+
Ownership record
+
Entitlement
```

The client should not be able to simply claim:

``` text
skin_owned = true
```

Ownership must be authoritative on the backend.

------------------------------------------------------------------------

# 39. Optional Blockchain Layer

Blockchain should remain optional.

Possible future use:

``` text
Poiesis Ownership Service
        ↓
Optional blockchain bridge
        ↓
NFT / token representation
```

The product should still function without blockchain.

Do not force users to:

-   own cryptocurrency
-   create wallets
-   understand gas
-   pay network fees

for ordinary cosmetic purchases.

------------------------------------------------------------------------

# 40. Game Platform

A separate game ecosystem can feed the points economy.

``` text
Game Platform
    ↓
Player Identity
    ↓
Game Rewards
    ↓
Points Ledger
    ↓
Poiesis Account
    ↓
Skin Marketplace
```

Games can be:

-   casual
-   experimental
-   interactive
-   short-session
-   social

The game platform should remain decoupled from the core assistant
runtime.

------------------------------------------------------------------------

# 41. Points Ledger

Points must be ledger-based rather than trusting a client balance.

``` text
Transaction
├── id
├── user_id
├── amount
├── type
├── source
├── reference
├── timestamp
└── metadata
```

Examples:

``` text
+100 game reward
+50 achievement
-300 skin purchase
```

Balance:

``` text
SUM(all valid ledger transactions)
```

or a cached balance with reconciliation.

This makes fraud detection and auditing possible.

------------------------------------------------------------------------

# 42. Desktop Architecture

Poiesis should be desktop-first.

Target platforms:

``` text
Linux
Windows
macOS
```

The runtime should separate:

``` text
Desktop Shell
      │
      ▼
Poiesis Runtime
      │
      ├── Voice
      ├── Agents
      ├── Memory
      ├── Tools
      ├── Scheduler
      └── Policy
```

The GUI should not contain core business logic.

------------------------------------------------------------------------

# 43. Desktop Packaging

Target distribution:

``` text
Linux
 ├── AppImage
 ├── .deb
 └── potentially Flatpak

Windows
 └── .exe

macOS
 └── .dmg / .app
```

The packaging layer should be independent from the Python runtime
internals.

------------------------------------------------------------------------

# 44. Local Runtime

The local runtime should host:

-   agent orchestration
-   local LLM adapter
-   local STT
-   local TTS
-   memory
-   scheduler
-   policy
-   tool execution
-   local configuration
-   encrypted credentials

The local runtime should remain functional even if cloud services are
unavailable, subject to capability limitations.

------------------------------------------------------------------------

# 45. Cloud Services

Cloud services should only handle functions that benefit from central
infrastructure.

Potential services:

``` text
Authentication
Billing
Subscription
Usage metering
Marketplace
Skin ownership
Points ledger
Cloud sync
Optional hosted models
Analytics
Update distribution
```

Sensitive personal data should not automatically be uploaded.

------------------------------------------------------------------------

# 46. Cloud Sync

Cloud synchronization should be optional and user-controlled.

Potential sync targets:

-   preferences
-   agent configuration
-   skin inventory
-   marketplace ownership
-   encrypted memory
-   selected tasks
-   settings

The system should distinguish:

``` text
Local-only data
Cloud-syncable data
Cloud-required data
```

------------------------------------------------------------------------

# 47. Authentication

The identity layer should support:

``` text
Poiesis Account
      │
      ├── Subscription
      ├── Skin Inventory
      ├── Points Wallet
      ├── Device List
      └── Optional Cloud Sync
```

Local use should remain possible with minimal account dependency where
product economics allow it.

------------------------------------------------------------------------

# 48. Secrets and Credentials

Credentials should never be placed into ordinary prompts.

Examples:

-   API keys
-   OAuth tokens
-   passwords
-   private tokens
-   financial credentials

Store through a secure credential mechanism appropriate to the operating
system.

Agents should receive only the access needed for the current action.

------------------------------------------------------------------------

# 49. Security Model

Core principles:

``` text
Least privilege
+
Explicit permissions
+
Sandboxed execution
+
Encrypted credentials
+
Audit logs
+
User confirmation for high-risk actions
+
Server-side ownership validation
```

Every external mutation should be attributable to:

``` text
user
agent
tool
timestamp
permission state
```

------------------------------------------------------------------------

# 50. Audit System

Every important action should create an audit event.

Example:

``` json
{
  "event": "TOOL_EXECUTED",
  "user_id": "...",
  "agent": "kooki",
  "tool": "create_event",
  "timestamp": "...",
  "permission": "level_2",
  "result": "success"
}
```

The user should eventually be able to inspect meaningful activity
history.

------------------------------------------------------------------------

# 51. Proactivity Architecture

Proactivity should be event-driven.

``` text
Scheduler / External Event
          ↓
     Event Detector
          ↓
     Relevance Check
          ↓
     Policy Check
          ↓
      Kairo Review
          ↓
    Interrupt User?
       /       \
     yes       no
      │         │
      ▼         ▼
   Notify     Queue
```

Examples of legitimate proactive triggers:

-   deadline approaching
-   task overdue
-   routine trigger
-   calendar conflict
-   important email
-   failed automation
-   agent job completed
-   user-enabled recurring workflow

------------------------------------------------------------------------

# 52. Attention Management

Poiesis should not bombard the user.

Every proactive event should have:

``` text
priority
urgency
relevance
interruptibility
expiration
```

Kairo should decide:

``` text
Speak now
Queue
Show silently
Ignore
```

If the user is speaking, proactive voice output should wait.

------------------------------------------------------------------------

# 53. Human-Like Interaction Architecture

The goal is not to make the agents randomly emotional.

Human-like behavior should come from:

-   contextual responses
-   natural pauses
-   short acknowledgements
-   backchannels
-   appropriate tone
-   continuity
-   remembering relevant context
-   knowing when not to speak
-   knowing when to ask questions
-   admitting uncertainty

Voice pipeline features can include:

``` text
VAD
AEC
Backchannels
Fillers
Micro-pauses
Sentence streaming
Barge-in
Turn cancellation
```

The existing V1.1 design already targets contextual spoken fillers,
execution earcons, SSML pauses, push-to-talk, and dynamic VAD
calibration.

------------------------------------------------------------------------

# 54. Skin Runtime

The runtime should load skin configuration independently of agent
capability.

Example:

``` yaml
skin:
  id: kooki_default

visual:
  avatar: ...
  animations: ...

voice:
  provider: ...
  voice_id: ...

personality:
  tone: friendly
  verbosity: concise
  humor: moderate

behavior:
  backchannels: true
  proactive_style: restrained
```

Changing the skin should not change the underlying Organizer's
permissions or capabilities.

------------------------------------------------------------------------

# 55. Personality vs Capability

This separation is mandatory.

``` text
CAPABILITY
    ≠
PERSONALITY
    ≠
VOICE
    ≠
VISUAL SKIN
```

For example:

``` text
Organizer
 ├── Kooki
 ├── Professional
 ├── Calm
 └── Energetic
```

All can use the same Organizer capability layer.

------------------------------------------------------------------------

# 56. Agent State Machine

Every active agent should have explicit runtime state.

``` text
IDLE
 ↓
LISTENING
 ↓
THINKING
 ↓
PLANNING
 ↓
EXECUTING
 ↓
VERIFYING
 ↓
RESPONDING
 ↓
IDLE
```

Exceptional states:

``` text
WAITING_FOR_USER
WAITING_FOR_TOOL
BLOCKED
ERROR
CANCELLED
```

The GUI should reflect this state.

------------------------------------------------------------------------

# 57. Context Management

The system should not dump all available memory into every agent prompt.

Use context assembly:

``` text
Current request
+
Current job
+
Relevant memory
+
Agent-specific context
+
Tool results
+
Policy context
=
Agent context
```

The context firewall should remove sensitive material before model
exposure where required.

------------------------------------------------------------------------

# 58. Context Ownership

Different agents should receive different context.

Example:

``` text
Kairo
→ high-level objectives + relevant global context

Kooki
→ tasks + routines + calendar + commitments

Researcher
→ research objective + relevant evidence

Coder
→ repository + technical objective

Sales
→ prospect + approved research + outreach context

Finance
→ approved financial context
```

This reduces accidental cross-domain leakage.

------------------------------------------------------------------------

# 59. Cross-Agent Memory Rules

Agents may produce information that Kairo can use.

But permanent memory should pass through a controlled memory process.

``` text
Agent result
    ↓
Candidate memory
    ↓
Memory policy
    ↓
Store?
```

No agent should be able to arbitrarily pollute the user's long-term
memory.

------------------------------------------------------------------------

# 60. Failure Architecture

Every component should fail gracefully.

``` text
Provider failure
     ↓
Retry
     ↓
Fallback
     ↓
Degrade capability
     ↓
Explain limitation
```

Examples:

### STT unavailable

Use configured local fallback.

### LLM unavailable

Try configured fallback provider.

### TTS unavailable

Display text response.

### Calendar unavailable

Store pending action if safe.

### Research provider unavailable

Return partial result with uncertainty.

### Agent failure

Kairo can retry/reassign/replan.

------------------------------------------------------------------------

# 61. Cancellation

Users must be able to interrupt execution.

Example:

> "Stop."

or:

> "Cancel that."

Flow:

``` text
User
 ↓
Laya / Kairo
 ↓
Cancellation signal
 ↓
Active Job
 ↓
Tool / Agent cancellation
```

Long-running operations must support cancellation where technically
possible.

------------------------------------------------------------------------

# 62. Idempotency

Tools that can mutate external state should support idempotency where
possible.

Example:

``` text
User:
"Create the meeting."

Network timeout occurs.

Poiesis retries.
```

Without idempotency:

``` text
Meeting created
+
Retry
=
Duplicate meeting
```

With idempotency:

``` text
Request ID
+
Provider idempotency
=
One operation
```

This is especially important for:

-   email
-   payments
-   calendar
-   marketplace
-   financial operations

------------------------------------------------------------------------

# 63. Data Storage

Recommended logical storage:

``` text
                 Storage
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
      SQLite      Vector       Files
        │          DB
        │
   Structured
   application
   state
```

SQLite can store:

-   tasks
-   routines
-   reminders
-   jobs
-   settings
-   agent state
-   audit metadata
-   local account state

Vector storage can store:

-   semantic memories
-   embeddings
-   retrieval metadata

Filesystem/object storage can hold:

-   audio
-   generated media
-   documents
-   skin assets
-   cached artifacts

------------------------------------------------------------------------

# 64. Core Domain Model

The final logical model is:

``` text
User
 │
 ├── Goals
 │    └── Objectives
 │          └── Jobs
 │
 ├── Agents
 │    └── Skins
 │
 ├── Tasks
 ├── Projects
 ├── Routines
 ├── Calendar Events
 ├── Reminders
 ├── Commitments
 ├── Memories
 ├── Documents
 ├── Conversations
 ├── Preferences
 ├── Permissions
 ├── Subscription
 ├── Usage
 ├── Points Wallet
 └── Skin Inventory
```

------------------------------------------------------------------------

# 65. Final Agent Tree

The final product should conceptually operate as:

``` text
                         KAIRO
                     EXECUTIVE LAYER
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
      KOOKI            RESEARCHER           CODER
   Personal Ops       Intelligence       Engineering
        │                  │                  │
        │                  │                  │
   ┌────┼────┐        Web/Documents      Repository
   │    │    │                           Tests/Tools
 Tasks Calendar Email
 Routines Reminders
 Projects Commitments
 Workload Follow-ups
        │
        └─────────────────────────────────────┐
                                              │
                    FUTURE SPECIALISTS        │
                                              │
                  ┌──────────┬──────────┬─────┴───────┐
                  ▼          ▼          ▼             ▼
                SALES     FINANCE     VIDEO        FUTURE
```

Kairo remains the executive coordinator.

------------------------------------------------------------------------

# 66. Future Agent Expansion Rule

New agents should only be introduced when the domain has:

1.  enough distinct capabilities
2.  enough complexity to justify specialization
3.  meaningful independent workflows
4.  unique permission boundaries
5.  measurable value

Do not create an agent simply because a feature sounds like an agent.

For example:

**Email should remain a Kooki capability**, not become an Email Agent
unless email workflows eventually become complex enough to justify one.

------------------------------------------------------------------------

# 67. Example End-to-End Workflow

User:

> "Find some companies that could use my chatbot, prepare personalised
> emails, and remind me to follow up."

Final Poiesis:

``` text
USER
 ↓
STT
 ↓
LAYA
 ↓
KAIRO
 ↓
OBJECTIVE CREATED
 ↓
PLAN
 │
 ├── Researcher
 │      ↓
 │   Find companies
 │      ↓
 │   Qualify prospects
 │      ↓
 │   Research decision makers
 │
 ├── Sales
 │      ↓
 │   Create personalised drafts
 │
 └── Kooki
        ↓
     Create follow-up tasks
        ↓
     Schedule reminders

KAIRO
 ↓
VERIFY
 ↓
ASK USER FOR SEND APPROVAL
 ↓
SALES
 ↓
SEND
 ↓
KOOKI
 ↓
FOLLOW-UP REMINDERS
 ↓
KAIRO
 ↓
REPORT
```

This is the type of workflow the final architecture should enable.

------------------------------------------------------------------------

# 68. Example Coding Workflow

User:

> "Fix the authentication bug and deploy it."

``` text
User
 ↓
Kairo
 ↓
Coder
 ↓
Inspect repository
 ↓
Identify bug
 ↓
Create plan
 ↓
Modify code
 ↓
Run tests
 ↓
Verification
 ↓
Kairo
 ↓
Deployment permission
 ↓
Deploy
 ↓
Verify production
 ↓
Kairo
 ↓
User
```

Kooki can separately create a task or deadline if requested.

------------------------------------------------------------------------

# 69. Example Personal Workflow

User:

> "I need to finish my project this week. Make sure I actually do it."

``` text
Kairo
 ↓
Create objective
 ↓
Kooki
 ↓
Break into tasks
 ↓
Estimate workload
 ↓
Check calendar
 ↓
Schedule work blocks
 ↓
Monitor progress
 ↓
Detect missed blocks
 ↓
Follow-up
 ↓
Kairo
 ↓
Escalate important problems
```

This is the difference between a reminder app and an execution layer.

------------------------------------------------------------------------

# 70. API / Internal Interface Philosophy

Internal components should communicate through stable interfaces.

Examples:

``` text
LLMProvider
STTProvider
TTSProvider
MemoryStore
Tool
Agent
Skill
PolicyEngine
JobStore
Scheduler
Verifier
EventBus
CapabilityRegistry
```

Concrete implementations should be replaceable.

For example:

``` text
STTProvider
 ├── Deepgram
 ├── Whisper
 └── SenseVoice
```

without rewriting the agent system.

------------------------------------------------------------------------

# 71. Event Bus

A lightweight internal event bus can connect subsystems.

Example events:

``` text
USER_SPEECH_STARTED
USER_SPEECH_ENDED
TRANSCRIPT_READY

JOB_CREATED
JOB_STARTED
JOB_COMPLETED
JOB_FAILED
JOB_BLOCKED

TOOL_STARTED
TOOL_COMPLETED
TOOL_FAILED

TASK_COMPLETED
TASK_OVERDUE
ROUTINE_TRIGGERED
CALENDAR_CONFLICT

MEMORY_CREATED
MEMORY_UPDATED

SUBSCRIPTION_CHANGED
POINTS_EARNED
SKIN_PURCHASED
```

Events should be structured and versioned.

------------------------------------------------------------------------

# 72. Scheduler

The scheduler is responsible for time-based execution.

Potential implementation:

``` text
Scheduler
 ├── reminders
 ├── recurring routines
 ├── follow-ups
 ├── scheduled jobs
 ├── automation triggers
 └── proactive events
```

The scheduler should trigger events rather than directly speaking to the
user.

``` text
Scheduler
 ↓
Event
 ↓
Kairo / Policy
 ↓
Notification
```

This preserves architectural separation.

------------------------------------------------------------------------

# 73. Observability

Poiesis should measure its own performance.

Track:

### Voice

-   VAD latency
-   STT latency
-   endpoint delay
-   transcription accuracy
-   TTS time-to-first-audio
-   total perceived latency
-   barge-in success

### Routing

-   Laya accuracy
-   Laya latency
-   Manager routing accuracy
-   specialist selection accuracy

### Tools

-   success rate
-   argument validity
-   execution latency
-   retry rate
-   failure rate

### Agents

-   task completion
-   verification success
-   hallucination/error rate
-   user correction rate

### System

-   CPU
-   RAM
-   GPU
-   network
-   crash rate

------------------------------------------------------------------------

# 74. Testing Strategy

Testing must exist at multiple levels.

``` text
Unit
 ↓
Integration
 ↓
Agent
 ↓
Routing
 ↓
Tool
 ↓
Voice
 ↓
End-to-End
 ↓
Real User Evaluation
```

## 74.1 Laya Benchmark

Measure:

-   precision
-   recall
-   F1
-   latency
-   confusion matrix

## 74.2 Intent Benchmark

Measure:

-   total success
-   category success
-   argument matching
-   wrong-agent routing

## 74.3 Voice Benchmark

Measure:

-   WER
-   CER
-   endpoint delay
-   TTFA
-   barge-in

## 74.4 Tool Benchmark

Measure:

-   correct tool
-   correct arguments
-   execution success
-   side-effect correctness

------------------------------------------------------------------------

# 75. Performance Targets

Targets should be treated as engineering goals, not guarantees.

V1.1 targets include:

``` text
Laya latency       < 40–50 ms
Intent accuracy    ≥ 93/98 target
Argument matching  ≥ 96%
STT WER            < 8% on benchmark set
```

Voice work also targets substantially lower endpoint and first-audio
latency through streaming, earcons, and provider abstractions.

The exact final targets should be revised based on real measurements.

------------------------------------------------------------------------

# 76. Privacy Modes

Poiesis should support at least:

## Local Privacy Mode

``` text
Audio
 ↓
Local STT
 ↓
Local LLM
 ↓
Local TTS
```

No user voice or transcript should leave the machine.

## Hybrid Mode

``` text
Local voice processing
+
Cloud LLM
```

or other configurable combinations.

## Cloud Mode

Managed cloud services may be used when the user chooses them.

The UI must make the active privacy mode visible.

------------------------------------------------------------------------

# 77. Subscription Entitlements

The entitlement system should separate:

``` text
Plan
 ↓
Entitlements
 ↓
Usage limits
 ↓
Feature access
```

Example:

``` yaml
plan: pro

entitlements:
  managed_llm: true
  managed_stt: true
  managed_tts: true
  researcher: true
  coder: true
  premium_skins: true

limits:
  voice_minutes: ...
  research_operations: ...
  storage_gb: ...
```

This makes pricing changes possible without rewriting the application.

------------------------------------------------------------------------

# 78. Marketplace Entitlements

Skin ownership should be independent from subscription.

``` text
Subscription
    ≠
Skin Ownership
```

A user can cancel a subscription and still own a purchased skin unless
the product explicitly defines a rental/access model.

------------------------------------------------------------------------

# 79. Monetization Architecture

Potential revenue streams:

``` text
                    REVENUE
                       │
       ┌───────────────┼────────────────┐
       ▼               ▼                ▼
  Subscription     Marketplace        Games
       │               │                │
 Managed AI       Skin purchases       Ads
 Cloud tools      Premium skins        Rewards
 Usage            Rare skins
```

Additional future revenue:

-   business/team plans
-   developer API
-   agent marketplace
-   skill marketplace
-   enterprise deployments
-   hosted automation
-   creator tools

The core subscription should remain profitable after variable AI costs.

------------------------------------------------------------------------

# 80. Profit Protection

The backend should calculate per-user contribution margin.

``` text
User Revenue
      -
AI Usage Cost
      -
Infrastructure
      -
Third-party APIs
      -
Payment Fees
      -
Support Cost
      =
Contribution Margin
```

High-cost features should have usage controls.

Especially:

-   video generation
-   long voice sessions
-   heavy research
-   large models
-   high-frequency automation
-   premium cloud tools

------------------------------------------------------------------------

# 81. Business Rule

Do not promise unlimited expensive AI usage unless the economics have
been proven.

Prefer:

``` text
Subscription
+
included usage
+
fair-use limits
+
optional usage credits
```

rather than:

``` text
$10/month
+
unlimited video
+
unlimited research
+
unlimited voice
+
unlimited premium models
```

That model can become financially dangerous very quickly.

------------------------------------------------------------------------

# 82. Marketplace Economy Rule

Points should primarily fund or encourage engagement with the ecosystem.

They should not become an uncontrolled pseudo-currency.

Recommended separation:

``` text
Money
 ↓
Subscription / purchase

Points
 ↓
Gameplay / rewards / selected cosmetics

Rare/Premium ownership
 ↓
Marketplace entitlement
```

If points become transferable for real money later, regulatory and
financial implications must be assessed separately.

------------------------------------------------------------------------

# 83. Repository Architecture

A future repository can evolve toward:

``` text
poiesis/
│
├── src/
│   └── poiesis/
│       │
│       ├── app/
│       │   ├── runtime.py
│       │   ├── lifecycle.py
│       │   └── config.py
│       │
│       ├── interaction/
│       │   ├── text.py
│       │   ├── voice.py
│       │   └── session.py
│       │
│       ├── voice/
│       │   ├── audio/
│       │   ├── vad/
│       │   ├── aec/
│       │   ├── stt/
│       │   ├── tts/
│       │   ├── turn.py
│       │   ├── backchannel.py
│       │   └── fillers.py
│       │
│       ├── classifier/
│       │   └── laya.py
│       │
│       ├── orchestration/
│       │   ├── manager.py
│       │   ├── planner.py
│       │   ├── objective.py
│       │   ├── delegation.py
│       │   ├── capability_registry.py
│       │   ├── job_manager.py
│       │   └── verifier.py
│       │
│       ├── agents/
│       │   ├── base.py
│       │   ├── manager/
│       │   ├── organizer/
│       │   ├── researcher/
│       │   ├── coder/
│       │   ├── sales/
│       │   ├── finance/
│       │   └── video/
│       │
│       ├── skills/
│       │   ├── registry.py
│       │   └── builtin/
│       │
│       ├── tools/
│       │   ├── system/
│       │   ├── tasks/
│       │   ├── calendar/
│       │   ├── reminders/
│       │   ├── email/
│       │   ├── filesystem/
│       │   ├── browser/
│       │   ├── research/
│       │   ├── coding/
│       │   ├── finance/
│       │   └── media/
│       │
│       ├── mcp/
│       │   ├── client.py
│       │   ├── registry.py
│       │   └── adapters/
│       │
│       ├── memory/
│       │   ├── working.py
│       │   ├── episodic.py
│       │   ├── semantic.py
│       │   ├── store.py
│       │   ├── vector.py
│       │   └── context_firewall.py
│       │
│       ├── policy/
│       │   ├── engine.py
│       │   ├── permissions.py
│       │   └── confirmation.py
│       │
│       ├── scheduler/
│       │   ├── scheduler.py
│       │   ├── triggers.py
│       │   └── jobs.py
│       │
│       ├── events/
│       │   ├── bus.py
│       │   └── schemas.py
│       │
│       ├── providers/
│       │   ├── llm/
│       │   ├── stt/
│       │   ├── tts/
│       │   └── media/
│       │
│       ├── skins/
│       │   ├── registry.py
│       │   ├── loader.py
│       │   └── definitions/
│       │
│       ├── economy/
│       │   ├── points.py
│       │   ├── wallet.py
│       │   ├── entitlements.py
│       │   └── marketplace.py
│       │
│       ├── security/
│       │   ├── secrets.py
│       │   ├── audit.py
│       │   └── sandbox.py
│       │
│       └── observability/
│           ├── metrics.py
│           ├── tracing.py
│           └── logging.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── agents/
│   ├── classifier/
│   ├── tools/
│   ├── voice/
│   ├── e2e/
│   └── benchmarks/
│
├── desktop/
│   └── ...
│
├── assets/
│   ├── skins/
│   ├── audio/
│   └── ui/
│
├── docs/
│   ├── architecture/
│   ├── agents/
│   ├── skills/
│   └── api/
│
└── scripts/
```

This is a **target logical structure**. Do not refactor the repository
into this exact structure prematurely. Preserve working V1.1 code and
migrate boundaries incrementally.

------------------------------------------------------------------------

# 84. Configuration

Configuration should be centralized.

Example:

``` yaml
runtime:
  mode: local

llm:
  provider: auto
  fallback: true

stt:
  provider: auto

tts:
  provider: auto

memory:
  enabled: true
  vector_store: chroma

policy:
  default_confirmation: true

proactivity:
  enabled: true

skins:
  manager: kairo
  organizer: kooki
```

Secrets should not be stored directly in version-controlled
configuration.

------------------------------------------------------------------------

# 85. Development Environment

Recommended development principles:

-   reproducible environments
-   Docker where appropriate
-   `.env` for local secrets
-   typed interfaces
-   automated tests
-   CI
-   structured logging
-   versioned schemas
-   migration scripts
-   feature flags for experimental functionality

------------------------------------------------------------------------

# 86. API Boundaries

Where a service boundary is required:

``` text
Desktop Runtime
      ↓
Poiesis API
      ↓
Cloud Services
```

Potential API domains:

``` text
/auth
/billing
/usage
/marketplace
/skins
/points
/sync
/agents
/telemetry
```

The local runtime should not require the cloud API for basic local
assistant operation unless the specific feature requires it.

------------------------------------------------------------------------

# 87. Agent Plugin Model

Future agents should be installable as capabilities.

Conceptually:

``` text
Agent Package
├── manifest
├── system instructions
├── capabilities
├── tools
├── skills
├── permissions
├── default skins
└── version
```

Kairo can discover installed agents through the registry.

------------------------------------------------------------------------

# 88. Agent Versioning

Agents and skills should be versioned.

``` text
researcher@1.0
researcher@1.1
coder@1.0
```

This allows:

-   rollback
-   compatibility checking
-   safe upgrades
-   benchmark comparison

------------------------------------------------------------------------

# 89. Skill Versioning

Skills should also be versioned.

A skill should declare:

``` text
required tools
required agent capabilities
minimum Poiesis version
permissions
```

This prevents incompatible skill installations.

------------------------------------------------------------------------

# 90. Marketplace Future

The long-term marketplace can expand beyond skins.

Potential marketplace:

``` text
Skins
Voice packs
Animations
Skills
Agent packages
Workflow templates
Integrations
Creator assets
```

A future developer ecosystem could allow third parties to build Poiesis
skills.

------------------------------------------------------------------------

# 91. Third-Party Agent Security

Third-party skills and agents must run with explicit permissions.

Never allow an installed package to automatically gain:

-   filesystem access
-   email sending
-   financial access
-   shell access
-   arbitrary network access

Use capability-based permissions.

Example:

``` text
Skill requests:
filesystem.read
web.read

User grants:
filesystem.read ✓
web.read ✓
email.send ✗
```

------------------------------------------------------------------------

# 92. Sandboxing

High-risk tools should execute inside controlled environments.

Especially:

-   shell
-   code execution
-   arbitrary browser automation
-   external network operations
-   financial operations

The Coder should ideally operate inside a workspace sandbox.

------------------------------------------------------------------------

# 93. User Control Center

The final GUI should expose:

``` text
                    POIESIS CONTROL
                         │
       ┌─────────────────┼─────────────────┐
       ▼                 ▼                 ▼
     Agents           Memory            Privacy
       │                 │                 │
    Skills            History           Providers
    Permissions       Delete             Local/Cloud
    Skins             Export             Permissions
       │
       ▼
    Usage / Billing
       │
       ▼
    Marketplace
```

Users should understand what the system can do.

------------------------------------------------------------------------

# 94. Export / Delete

Users should be able to:

-   export memories
-   delete memories
-   delete account data
-   remove skins
-   inspect purchases
-   revoke integrations
-   disconnect providers
-   clear local data

Data portability should be considered from the beginning.

------------------------------------------------------------------------

# 95. Final Runtime Flow

The canonical user interaction flow is:

``` text
┌───────────────┐
│     USER      │
└───────┬───────┘
        │
        ▼
┌───────────────┐
│ AUDIO / TEXT  │
└───────┬───────┘
        │
        ▼
┌───────────────┐
│ VAD / STT     │
└───────┬───────┘
        │
        ▼
┌───────────────┐
│ LAYA          │
│ FAST ROUTER   │
└───────┬───────┘
        │
        ├─────────────── Direct Safe Action
        │
        ▼
┌───────────────┐
│ KAIRO         │
│ EXECUTIVE     │
└───────┬───────┘
        │
        ▼
┌───────────────┐
│ POLICY        │
└───────┬───────┘
        │
        ▼
┌───────────────┐
│ PLAN / JOB    │
└───────┬───────┘
        │
        ├─────────┬──────────┬──────────┐
        ▼         ▼          ▼          ▼
      KOOKI   RESEARCHER   CODER     FUTURE
        │         │          │        AGENTS
        └─────────┴──────────┴──────────┘
                  │
                  ▼
           TOOL / MCP / SKILL
                  │
                  ▼
              EXECUTION
                  │
                  ▼
             VERIFICATION
                  │
                  ▼
                KAIRO
                  │
             ┌────┴────┐
             ▼         ▼
          SUCCESS    REPLAN
             │
             ▼
           RESPONSE
             │
             ▼
             TTS
             │
             ▼
           USER
```

------------------------------------------------------------------------

# 96. Final System Responsibilities

  Layer         Primary Responsibility
  ------------- -----------------------------------
  Voice         Hear and speak
  GUI           Visual interaction
  Laya          Fast routing
  Kairo         Decide, plan, delegate, supervise
  Kooki         Personal operations
  Researcher    Research and evidence
  Coder         Software engineering
  Sales         Outreach and sales
  Finance       Financial workflows
  Video         Media workflows
  Policy        Authority and safety
  Memory        Context and continuity
  Tools         Deterministic execution
  MCP           External capability integration
  Skills        Reusable workflows
  Scheduler     Time-based execution
  Event Bus     Internal communication
  Job System    Persistent execution state
  Verifier      Validate outcomes
  Skins         Identity and personality
  Marketplace   Digital ownership and commerce
  Points        Ecosystem reward economy
  Cloud         Optional managed services
  Desktop       Local runtime and interface

------------------------------------------------------------------------

# 97. What Poiesis Should NOT Become

Poiesis should not become:

### A giant single agent

One model doing everything will become difficult to control, test, and
secure.

### A collection of disconnected bots

Agents must share structured jobs, capabilities, memory rules, and
policy.

### An automation script with an LLM attached

Reasoning, planning, verification, and context must be first-class.

### An ad-powered productivity app

Ads should support the optional points ecosystem, not degrade the core
product.

### A crypto product disguised as an AI assistant

Blockchain should remain optional and only exist where
ownership/transfer actually benefits users.

### An "autonomous" system that acts without boundaries

The user must remain the authority.

------------------------------------------------------------------------

# 98. Final Architectural Philosophy

The system can be summarized as:

``` text
VOICE
  ↓
UNDERSTAND
  ↓
ROUTE
  ↓
MANAGE
  ↓
PLAN
  ↓
DELEGATE
  ↓
EXECUTE
  ↓
VERIFY
  ↓
REMEMBER
  ↓
LEARN PATTERNS
  ↓
PROACT
```

With strict boundaries:

``` text
Kairo decides
Kooki organises
Researcher investigates
Coder builds
Sales communicates
Finance manages financial workflows
Video creates
Tools execute
MCP connects
Skills teach workflows
Policy controls authority
Memory provides continuity
Scheduler triggers
Verifier checks
Skins provide identity
Marketplace provides ecosystem
```

------------------------------------------------------------------------

# 99. Development Strategy

The final architecture should **not** be built all at once.

The correct progression is:

``` text
V1.1
 │
 ├── Make existing routing reliable
 ├── Make tool schemas reliable
 ├── Stabilize Laya
 ├── Stabilize voice
 ├── Stabilize provider abstraction
 └── Establish measurements
        │
        ▼
V1.2
 │
 ├── Tool architecture
 ├── MCP foundation
 ├── Skills foundation
 ├── Capability registry
 ├── Job model
 └── Event bus
        │
        ▼
V1.3
 │
 ├── Researcher
 ├── Research skills
 └── Research tools
        │
        ▼
V1.4
 │
 ├── Coder
 ├── Code sandbox
 └── Developer skills
        │
        ▼
V2
 │
 ├── Objective engine
 ├── Multi-step planning
 ├── Verification
 ├── Long-running jobs
 ├── Cross-agent workflows
 └── Proactive supervision
        │
        ▼
V3+
 │
 ├── Sales
 ├── Finance
 ├── Video
 ├── Advanced marketplace
 ├── Points ecosystem
 ├── Cloud services
 └── Third-party agent/skill ecosystem
```

------------------------------------------------------------------------

# 100. The Most Important Rule

**Do not implement future complexity before the current layer is
reliable.**

The V1.1 architecture already has measurable problems around routing
accuracy, argument matching, tool selection, and latency. Those should
be solved before building elaborate autonomous planning.

The final architecture is the **destination**.

V1.1 is the **road you're currently on**.

Do not confuse the two.

------------------------------------------------------------------------

# 101. Final Definition of Poiesis

> **Poiesis is a local-first, voice-first personal AI operating system
> built around a supervised tree of specialized agents. Kairo acts as
> the executive layer, specialists perform domain work, Kooki manages
> personal operations, deterministic tools execute actions, policy
> controls authority, memory provides continuity, and the voice/UI
> layers make the system feel natural. The ecosystem can eventually
> expand into research, coding, sales, finance, video creation, skins,
> games, points, and a marketplace without changing the fundamental
> execution architecture.**

------------------------------------------------------------------------

# 102. Architectural North Star

When deciding whether a future feature belongs in Poiesis, ask:

``` text
Does it help the user
understand,
decide,
organise,
execute,
or supervise
their digital work and life?
```

If yes, it can potentially belong in Poiesis.

Then ask:

``` text
Does this require a new agent?
```

If no, make it a:

-   tool
-   skill
-   capability
-   integration
-   workflow

Only create a new agent when the domain has enough independent
reasoning, tools, permissions, and workflows to justify one.

That rule keeps Poiesis from becoming an unnecessarily complicated
collection of AI wrappers.

------------------------------------------------------------------------

# Appendix A --- Current vs Final

  Area           V1.1                        Final Target
  -------------- --------------------------- ----------------------------------
  Manager        Kairo                       Executive supervisor
  Organizer      Kooki                       Personal operations system
  Laya           Fast classifier             Fast routing/control layer
  Researcher     Planned                     Full specialist
  Coder          Planned                     Full specialist
  Sales          Future                      Full specialist
  Finance        Future                      Full specialist
  Video          Future                      Full specialist
  Tools          Core tools                  Unified capability layer
  MCP            Planned/integration layer   First-class external integration
  Skills         Planned                     Composable workflow system
  Memory         Episodic/semantic           Multi-layer personal memory
  Scheduler      Reminders/routines          Event-driven automation
  Proactivity    Limited                     Goal/deadline-aware
  Skins          Initial                     Full identity ecosystem
  Marketplace    Future                      Digital asset marketplace
  Points         Future                      Controlled reward economy
  Games          Future                      Independent ecosystem
  Subscription   Planned                     Metered profitable service
  Verification   Basic                       Agent-level verification
  Jobs           Basic execution             Persistent objective/job system
  GUI            HUD                         Full control center
  Deployment     Local desktop               Local-first + optional cloud

------------------------------------------------------------------------

# Appendix B --- Non-Negotiable Boundaries

``` text
1. Kairo does not become every specialist.

2. Kooki does not become Kairo.

3. Tools execute; agents reason.

4. Policy decides authority.

5. Laya routes quickly but does not replace reasoning.

6. Memory is controlled and user-owned.

7. Cloud is optional where possible.

8. High-risk actions require stronger authorization.

9. Third-party skills do not receive unlimited permissions.

10. Skins do not change core agent capabilities.

11. Points are not automatically real-world currency.

12. Blockchain is optional.

13. Proactivity must have a meaningful trigger.

14. Every important autonomous action should be observable.

15. Every major future feature must fit the capability/agent boundary.
```

------------------------------------------------------------------------

# Appendix C --- One-Line Mental Model

``` text
Poiesis = Voice + Memory + Kairo + Specialists + Tools + Policy + Automation + Identity + Ecosystem
```

And the execution model is:

``` text
Think → Decide → Delegate → Execute → Verify → Remember → Act again
```

**This is the architectural north star for the Poiesis project.**
