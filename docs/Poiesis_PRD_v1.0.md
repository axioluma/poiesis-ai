# Poiesis — Product Requirements Document (PRD)

**Version:** 1.0  
**Status:** MVP Specification  
**Product:** Poiesis  
**Core Concept:** Local-first, voice-first, multi-agent personal execution assistant

---

# 1. Executive Summary

Poiesis is a **local-first, voice-first personal assistant** designed to reduce the friction between a user's thoughts and actions.

It combines:

- A voice-first conversational interface
- A multi-agent architecture
- Personal productivity management
- Task, routine, calendar, reminder, and email management
- Local memory
- Hybrid local/cloud AI
- Computer control
- Proactive scheduling and notifications
- A configurable agent skin system
- Strong privacy and permission controls

Poiesis is intended to function as a **personal execution layer** rather than simply a chatbot.

The central product idea is:

> **Capture thought → understand intent → execute action → keep the user in flow.**

The system should allow users to speak naturally without needing to stop what they are doing, open an application, type a command, or manually navigate multiple productivity tools.

---

# 2. Vision

## 2.1 Product Vision

Build a personal AI system that can understand what the user wants, remember relevant context, decide which capability should handle the request, safely execute actions, and communicate naturally through voice.

Poiesis should eventually feel less like an application and more like a **personal operating layer** for the user's digital life.

## 2.2 Long-Term Vision

Poiesis should eventually be capable of:

- Understanding natural conversation
- Maintaining long-term personal context
- Managing personal productivity
- Researching information
- Writing and modifying code
- Managing finances
- Managing social communication
- Controlling the user's computer
- Scheduling and supervising work
- Acting proactively when meaningful
- Supporting multiple personalities/voices/visual identities
- Operating locally whenever practical
- Giving users ownership and control over their personal data

---

# 3. Product Positioning

Poiesis should not primarily be positioned as:

- "Another AI chatbot"
- "Another voice assistant"
- "Another multi-agent framework"

The stronger positioning is:

> **A local-first, voice-first personal execution layer that helps people turn thoughts into actions without breaking their workflow.**

The product differentiates through the combination of:

1. Voice-first interaction
2. Low latency
3. Agent orchestration
4. Personal memory
5. Real-world task execution
6. Computer interaction
7. Privacy controls
8. Local-first architecture
9. Configurable agent identities
10. Proactive but non-annoying behavior

---

# 4. Target Users

## 4.1 Initial Target

The initial product should focus on:

- Developers
- Technical users
- Power users
- Users who multitask heavily
- Users who experience high friction when switching between applications
- Users who frequently capture ideas, tasks, reminders, and notes while working

## 4.2 Future Target Users

Potential future audiences include:

- Students
- Researchers
- Entrepreneurs
- Managers
- Freelancers
- Creators
- Knowledge workers
- Professionals with complex digital workflows

---

# 5. Core Product Principles

## 5.1 Voice First

Voice is the primary interface.

Text is secondary.

The user should be able to interact naturally without pressing buttons for every turn.

## 5.2 Local First

Personal data should remain on the user's machine whenever practical.

Cloud services may be used when necessary or when the user chooses higher intelligence.

## 5.3 User Data Belongs to the User

Product principle:

> **The user's data belongs to the user.**

Poiesis should not sell personal data.

Private memories should not be used for model training without explicit user opt-in.

## 5.4 Agents Think, Tools Do

Agents should reason and choose actions.

Tools should execute deterministic operations.

> **Agent = reasoning**  
> **Tool = execution**

## 5.5 Policy Controls Safety

Policy decides what is allowed.

The manager decides who should handle the request.

The agent decides how to solve it.

The tool executes it.

Memory provides context.

The LLM provides intelligence.

Voice provides the interface.

## 5.6 No Random Proactivity

Poiesis should not randomly interrupt the user with conversational chatter.

Poiesis may interrupt only when there is a meaningful reason grounded in:

- User intent
- Schedule
- Deadline
- Reminder
- Explicitly enabled automation
- Important system event

---

# 6. MVP Scope

The MVP should contain exactly two operational agents:

1. **Manager — Kairo**
2. **Organizer — Kooki**

Important:

Kairo and Kooki are **skins**, not permanently fixed agent implementations.

The underlying capabilities and the agent's appearance/personality/voice must remain separate.

For MVP:

```text
Manager capability
+
Kairo skin

Organizer capability
+
Kooki skin
```

Future agents should not be implemented in the MVP.

---

# 7. MVP Agents

## 7.1 Manager Agent

### Skin

**Kairo**

### Role

The Manager is the top-level orchestration layer.

The Manager is responsible for:

- Understanding user intent
- Deciding whether to answer directly
- Deciding whether delegation is required
- Selecting the appropriate specialist
- Delegating work
- Combining results
- Producing the final response
- Managing explicit specialist mode
- Managing orchestration-level tool decisions

The Manager should not implement task, calendar, email, or computer operations itself.

### Default Flow

```text
User
 ↓
Manager
 ↓
Direct response
OR
Specialist
 ↓
Result
 ↓
Manager
 ↓
Final response
```

The user should not normally need to say:

> "Ask the Organizer."

The Manager should delegate silently.

---

# 8. Explicit Specialist Mode

The user should be able to explicitly request a specialist.

Example:

> "I want to talk to my Organizer."

The Manager then transfers the conversation into Organizer mode.

Example:

```text
User
 ↓
Manager
 ↓
Organizer mode
```

While in explicit specialist mode, the context should remain locked to that specialist.

The specialist remains active until the user says something such as:

- "Thanks"
- "Back to Manager"
- "Go back"
- Equivalent exit command

Then control returns to the Manager.

---

# 9. Organizer Agent

## 9.1 Skin

**Kooki**

## 9.2 Responsibility

The Organizer owns personal productivity.

The Organizer should manage:

### Tasks

- Create
- Read
- Update
- Complete
- Delete
- Prioritize
- Set deadlines
- Change status

### Routines

- Create recurring routines
- Read routines
- Update routines
- Delete routines
- Pause routines
- Resume routines
- Modify recurrence schedules

### Calendar

- Create events
- Read events
- Update events
- Delete events
- Find available time
- Detect conflicts
- Schedule tasks around meetings

### Reminders

- One-time reminders
- Recurring reminders
- Reminder modification
- Reminder cancellation

### Email

- Search email
- Read email
- Draft email
- Reply
- Send email

Email is a **tool**, not a separate email agent.

### Planning

The Organizer should:

- Break goals into tasks
- Organize today's workload
- Prioritize work
- Identify conflicts
- Schedule work
- Rearrange tasks

### Scheduling

The Organizer should:

- Find available time slots
- Move tasks
- Avoid calendar conflicts
- Respect deadlines
- Respect routines
- Optimize the user's schedule

### Deadlines

The Organizer should:

- Track deadlines
- Detect overdue tasks
- Warn about approaching deadlines
- Identify schedule conflicts

### Notifications

The Organizer may trigger meaningful notifications through the scheduler.

---

# 10. Agent Architecture

The recommended structure is:

```text
Organizer
├── Task reasoning
│   └── Task tools
├── Routine reasoning
│   └── Routine tools
├── Calendar reasoning
│   └── Calendar tools
└── Email reasoning
    └── Email tools
```

Do not build:

```text
Organizer
├── Email Agent
├── Browser Agent
├── Task Agent
├── Calendar Agent
└── Routine Agent
```

This would introduce unnecessary agent complexity.

---

# 11. Future Agents

Future specialists are planned but not part of MVP.

## 11.1 Researcher

Planned for v1.5.

Responsibilities:

- Web research
- Search
- Browser interaction
- Information gathering
- Source comparison
- Research synthesis

Browser/search should be tools owned by the Researcher.

## 11.2 Coder

Planned for v2.

Responsibilities may include:

- Coding
- Repository understanding
- File modification
- Debugging
- Development workflows

## 11.3 Finance

Planned for v2.

Potential responsibilities:

- Financial tracking
- Financial organization
- Financial workflows

## 11.4 Social

Planned for v2.

Potential responsibilities:

- Social communication
- Communication planning
- Social scheduling

---

# 12. Tools Architecture

## 12.1 Principle

> **Agents think; tools do.**

Tools must be deterministic and structured.

Example:

```python
create_task(title, due_time, priority)
```

Possible result:

```python
{
    "status": "success",
    "task_id": "...",
    "task": {...}
}
```

Tools should not independently determine the user's intent.

The agent decides what should happen.

The tool executes the selected operation.

---

# 13. Tool Categories

## 13.1 Task Tools

- create_task
- read_task
- update_task
- delete_task
- complete_task
- prioritize_task

## 13.2 Routine Tools

- create_routine
- read_routine
- update_routine
- delete_routine
- pause_routine
- resume_routine

## 13.3 Calendar Tools

- create_event
- read_events
- update_event
- delete_event
- find_availability

## 13.4 Email Tools

- read_email
- search_email
- draft_email
- send_email
- reply_email

## 13.5 Browser Tools

Planned for Researcher:

- search
- fetch
- browser interaction

## 13.6 System Tools

MVP:

- volume
- brightness
- Wi-Fi
- Bluetooth
- battery status
- system information
- screenshots
- open approved applications
- close approved applications

---

# 14. Computer Control

Computer control should be implemented progressively.

## Level A — MVP

Safe system controls:

- Volume
- Brightness
- Wi-Fi
- Bluetooth
- Battery/system status
- Screenshots
- Open approved applications
- Close approved applications
- Other safe system controls

## Level B — v1.5

Application-level controls.

## Level C — Future

GUI automation:

- Mouse
- Keyboard
- GUI interaction

## Level D — Future

Shell/terminal commands.

Arbitrary shell and GUI control represents a major security surface and must not be casually enabled.

---

# 15. Policy Layer

The previous concept of a "Reflex Brain" is renamed to:

> **Policy Layer**

The Policy Layer is not an agent.

It should not perform complex reasoning.

It exists to enforce hard rules consistently.

## 15.1 Policy Domains

The MVP policy layer covers:

1. Privacy
2. Security
3. Permissions
4. Sensitive user information
5. Restrictions on revealing sensitive Poiesis internals
6. Local-data protection

## 15.2 Request Flow

```text
Request
 ↓
Policy
 ↓
Manager
```

Policy should also be enforced before sensitive tool execution:

```text
Agent
 ↓
Tool request
 ↓
Policy
 ↓
Permission check
 ↓
Confirmation if needed
 ↓
Tool
```

## 15.3 Internal Information

Poiesis should not blindly expose sensitive internal architecture, private system information, secrets, or security mechanisms.

At the same time, the product should not have a blanket rule preventing users from understanding Poiesis.

The policy should provide appropriate high-level explanations while protecting sensitive internals.

---

# 16. Permission Architecture

Permissions should depend on:

- Action
- Scope
- Reversibility
- Potential impact

A rigid permanent tier is less appropriate than dynamic risk evaluation.

## 16.1 Tier 1 — Low Risk

Examples:

- read_calendar
- list_tasks
- get_weather
- read non-sensitive information

These can normally execute silently.

## 16.2 Tier 2 — Medium Risk

Examples:

- create_task
- set_volume
- open_workspace

These may use spoken confirmation where appropriate.

## 16.3 Tier 3 — High Risk

Examples:

- delete_task
- execute_shell_command
- send_email

These require explicit confirmation.

## 16.4 Tier 4 — Very High Risk

Examples:

- bulk_delete
- financial operations
- credential operations
- destructive system operations

These should require strong confirmation, such as:

- Password
- GUI click
- Explicit confirmation

---

# 17. Task Deletion Confirmation

Permission should consider scope and reversibility.

### Single Task

Single task deletion may execute immediately with a verbal undo option.

### Bulk Operations

Examples:

- "Delete all my tasks."
- "Clear today's schedule."

These require mandatory confirmation.

### Universal Undo

A universal undo system is desirable architecturally but is not mandatory for MVP.

The architecture should remain compatible with adding it later.

---

# 18. Memory Layer

Poiesis should use a unified Memory Layer instead of separate "brains."

The Memory Layer should provide long-term context while keeping raw conversation history separate.

## 18.1 Memory Categories

### User Preferences

Examples:

- preferred workflows
- preferences
- communication preferences
- configuration preferences

### Personal Facts

Long-term facts relevant to the assistant.

### Projects

Project-related context.

### People

Important people and relationships.

### Tasks

Relevant long-term task information.

### Routines

Recurring routines and preferences.

### Important Events

Meaningful events that should be retained.

### Knowledge

Information intentionally stored for future retrieval.

### User Documents

Examples:

- PDFs
- Notes
- Text files
- Documentation
- Study material
- Project documents

### Project Knowledge

Examples:

- Poiesis architecture
- Technical decisions
- Design specifications
- Development notes
- Technical documentation

### Global Knowledge

Examples:

- Curated reference material
- Domain documentation
- Manuals
- Technical knowledge

### Agent/Domain Knowledge

Future specialists may have their own domain knowledge.

### Conversation Memories

Important information extracted from long-term conversations:

- Important facts
- Decisions
- Long-term context
- Summaries of long-term interactions

---

# 19. Conversation Storage

Raw conversation history should remain in a normal database.

Do not embed every conversation message.

Instead:

```text
Conversation
 ↓
Memory extraction
 ↓
Facts / Preferences / Decisions / Important context
 ↓
Memory store/index
```

This reduces unnecessary vector storage and improves retrieval quality.

---

# 20. Memory Service

Agents should never directly access ChromaDB.

Instead:

```text
Agent
 ↓
Memory Service
 ↓
Memory Policy
 ↓
Storage
```

The memory service should provide an abstraction such as:

```python
memory.search(...)
memory.store(...)
memory.update(...)
memory.delete(...)
```

This keeps storage implementation replaceable.

---

# 21. Vector Database

MVP vector database:

> **ChromaDB**

Vector storage is intended for semantic retrieval.

Vector search answers questions such as:

> "Find memories similar to this."

It should store useful long-term semantic memories and knowledge.

---

# 22. Graph Database

A graph database is not required for MVP.

Vector databases and graph databases solve different problems.

### Vector Database

Optimized for:

> Semantic similarity

### Graph Database

Optimized for:

> Explicit relationships

Examples where a graph could eventually be useful:

- Task dependencies
- Projects using multiple technologies
- People/team relationships
- Relationships between entities
- Complex dependency structures

Do not transform ChromaDB directly into a graph database.

Instead:

```text
Source of truth
 ↓
Vector index
```

and potentially:

```text
Source of truth
 ↓
Graph extraction
 ↓
Graph database
```

MVP should use:

```text
SQLite + ChromaDB
```

Graph DB should only be introduced when actual graph-shaped queries justify it.

---

# 23. Memory Editing

The user should be able to:

- View memories
- Edit memories
- Delete memories

When a memory is deleted, the system should remove:

- The memory record
- Its vector embedding

Ideally, the system should also identify duplicate or derived memories that would preserve the deleted information.

---

# 24. SQLite

SQLite should be the primary source of truth for structured application data.

Potential structured data includes:

- Tasks
- Routines
- Calendar metadata
- Reminders
- Conversations
- User configuration
- Permissions
- Agent/skin configuration
- Scheduler jobs
- Memory metadata

ChromaDB is the semantic index, not the primary transactional database.

---

# 25. Context Firewall

Because Poiesis can use cloud LLMs, it needs a context firewall.

Architecture:

```text
Local Memory
 ↓
Context Firewall
 ↓
Redact / Minimize sensitive data
 ↓
Approved Context
 ↓
Cloud LLM
```

Core principle:

> **Send the minimum necessary information.**

The context firewall should:

- Minimize unnecessary data
- Redact sensitive information when possible
- Prevent accidental leakage
- Respect privacy mode
- Respect user permissions
- Control what leaves the machine

---

# 26. Privacy / Intelligence Modes

Users should be able to select how Poiesis balances privacy and intelligence.

## 26.1 Privacy Mode

Characteristics:

- Prefer local models
- Minimize cloud usage
- Maximum practical privacy
- Potentially weaker/slower responses

## 26.2 Balanced Mode

Characteristics:

- Use local models where practical
- Use cloud models when useful
- Balance privacy and intelligence

## 26.3 Intelligence Mode

Characteristics:

- Prefer stronger cloud models
- More capable reasoning
- More context may leave the device
- Higher potential API cost

The GUI should clearly explain the tradeoffs.

---

# 27. Hybrid LLM Architecture

Poiesis should support both local and cloud LLMs.

Example:

```text
LLM Interface
├── Local Model
├── Cloudflare Model
└── Other Providers
```

The application should not scatter provider-specific code throughout the system.

Use an abstraction layer.

The LLM provider/model should be replaceable.

Current development may include:

- Llama 3.1 8B through Cloudflare
- Gemma API access

These should be treated as replaceable provider choices rather than hard-coded architecture.

---

# 28. LLM Interface

The LLM interface should support:

- Standard requests
- Streaming
- Structured output
- Tool calling
- Model selection
- Provider selection
- Error handling
- Cancellation
- Usage tracking

Potential abstraction:

```python
llm.generate(...)
llm.stream(...)
llm.generate_structured(...)
```

---

# 29. Voice Architecture

Voice is the primary interaction system.

Target architecture:

```text
Microphone
 ↓
Silero VAD
 ↓
Deepgram Streaming STT
 ↓
Policy Layer
 ↓
Manager
 ↓
LLM
 ↓
TTS
 ↓
Speaker
```

---

# 30. Voice Activity Detection

MVP/production VAD:

> **Silero VAD**

VAD should detect:

- Speech start
- Speech continuation
- Speech end

VAD should gate audio processing.

It should not repeatedly open and close the STT connection unnecessarily.

---

# 31. Streaming STT

Deepgram Streaming STT should use a persistent WebSocket connection where practical.

The system should process partial transcripts.

Example:

```text
Audio
 ↓
STT
 ↓
Partial transcript
 ↓
LLM
```

The goal is to reduce perceived latency.

---

# 32. Voice Pipeline

The desired streaming architecture is:

```text
Audio
 ↓
Streaming STT
 ↓
Partial transcript
 ↓
LLM
 ↓
Partial output
 ↓
TTS
 ↓
Audio
```

Do not wait for the entire LLM response before beginning TTS.

Use short buffering to create coherent speech rather than literally synthesizing every individual token.

---

# 33. Barge-In / Interruption

Barge-in is an absolute MVP requirement.

If Poiesis is speaking and the user begins speaking:

1. Detect user speech
2. Stop/cancel current TTS playback
3. Cancel unnecessary generation
4. Capture the new utterance
5. Process it immediately

This should feel conversational rather than turn-based.

---

# 34. Voice Latency

Primary target:

> **Time to First Audible Response (TTFA) < 800 ms**

This is more meaningful than requiring the complete response in under 800 ms.

The metric should be measured under defined test conditions.

The goal is:

```text
User stops speaking
 ↓
System processes request
 ↓
First audible response
```

within approximately 800 ms for normal requests.

---

# 35. Natural Voice Behavior

Poiesis should target:

> **Level 3 human-like voice interaction**

Characteristics:

- Natural pauses
- Contextual fillers
- Interruption handling
- Streaming
- Conversational timing

---

# 36. Contextual Fillers

If an operation is known to be slow, Poiesis may provide a contextual filler.

Example:

> "Let me check your email."

The filler should be used when it improves perceived responsiveness.

Do not blindly wait two seconds before speaking.

For unexpected latency:

- Detect delay
- Use an appropriate fallback
- Continue processing

Fillers should ideally be contextual and specialist-aware.

---

# 37. Text / REPL Interface

Voice is primary.

Text is a secondary interface.

The text interface is useful for:

- Quiet environments
- Debugging
- Prompt inspection
- Development
- Testing
- Reviewing tool calls
- Exact command entry

---

# 38. Scheduler

Poiesis should support scheduled execution.

The scheduler is responsible for executing:

- Reminders
- Recurring routines
- Deadline warnings
- Upcoming meeting notifications
- Explicitly enabled automations

---

# 39. Proactive Behavior Model

Poiesis should follow four levels.

## Level 1 — Reactive

Respond to the user.

## Level 2 — Scheduled

Execute explicitly requested schedules.

## Level 3 — Contextual Proactive

Provide meaningful notifications based on:

- Upcoming meetings
- Deadlines
- Explicit automation
- Important user context

## Level 4 — Forbidden

Random unsolicited chatter.

Examples of forbidden behavior:

- Random "How are you?" interruptions
- Unsolicited conversations
- Meaningless check-ins

Product rule:

> **Poiesis may interrupt only for a meaningful reason grounded in user intent, schedule, or explicitly enabled automation.**

---

# 40. Scheduler Architecture

Suggested:

```text
Scheduler
├── Reminder jobs
├── Routine jobs
├── Deadline jobs
├── Calendar notification jobs
└── User automation jobs
```

The scheduler should trigger events rather than directly embedding conversational logic everywhere.

---

# 41. Agent Skins

Kairo and Kooki are not the underlying agents.

They are skins.

A skin contains:

- Name
- Voice
- Tone
- Personality
- Appearance

Architecture:

```text
Agent Capability
+
Skin
```

This means multiple skins can map to the same underlying capability.

Example:

```text
Manager capability
├── Kairo skin
├── Future skin A
└── Future skin B
```

And:

```text
Organizer capability
├── Kooki skin
├── Future skin A
└── Future skin B
```

Changing a skin should not change the underlying capability.

---

# 42. Skin Marketplace

A marketplace is planned for the future.

It should be a separate subsystem from the core agent architecture.

Potential marketplace content:

- Free skins
- Premium skins
- Creator skins
- Limited skins
- Voices
- Personalities
- Themes
- Visual appearances

The marketplace should not be built into MVP.

---

# 43. GUI / UX

The GUI should support voice rather than compete with it.

## 43.1 MVP UI

The initial interface should be a lightweight, non-intrusive floating HUD.

Visual direction:

- Glassmorphism
- Floating interface
- Minimal footprint
- Always available
- Live transcript
- Status indicators
- Confirmation dialogs
- Agent identity

Possible components:

- Live transcript pills
- Voice activity indicator
- Agent avatar
- Current agent/skin indicator
- Habit health bars
- Confirmation dialogs
- Current action status
- Privacy/intelligence mode indicator

## 43.2 Future GUI

A full workspace can later provide:

- Tasks
- Calendar
- Routines
- Email
- Memory
- Agent settings
- Skin management
- Automation management
- System controls
- Logs
- Privacy settings

---

# 44. GUI Technology

Potential technology:

> **Tauri**

Tauri is appropriate for a lightweight desktop GUI while allowing a web-based frontend.

The exact frontend framework can remain flexible.

---

# 45. Installation

## MVP

Developer-oriented installation:

```bash
uv pip install -r requirements.txt
cargo tauri dev
```

The MVP requires internet access because current cloud services include:

- Deepgram
- Cloud LLM providers

## v1.5

One-click packages:

### Linux

- `.deb`
- AppImage

### macOS

- `.dmg`

### Windows

- `.msi`

Include a setup wizard for:

- API keys
- Provider selection
- Privacy mode
- Model selection
- Voice configuration

---

# 46. Account Model

MVP:

> **No account required**

Users should be able to run Poiesis locally without creating an account.

Accounts may be introduced later if required for:

- Cloud sync
- Marketplace
- Billing
- Creator ecosystem
- Cross-device functionality

---

# 47. BYOK

Poiesis should support:

> **Bring Your Own Key**

Users can provide their own API credentials for supported services.

Potential BYOK providers include:

- LLM providers
- STT providers
- TTS providers

Provider-specific implementations should remain behind interfaces.

---

# 48. Monetization & Open-Core Model

Chosen direction:

> **Open-Core: Free (Local / BYOK) + Pro (Cloud / Advanced Agents) + Skin Marketplace**

## 48.1 Free (Community / AGPL Client)

The free edition delivers the core local-first execution layer:

- Core Poiesis desktop client & voice engine
- Manager capability (Kairo default skin)
- Organizer capability (Kooki default skin)
- Local productivity tools (Tasks, Routines, Calendar, Reminders, Safe Level-A System Controls)
- Local memory (SQLite + local ChromaDB)
- BYOK support (user provides their own API keys or local LLM)
- Local privacy firewall & basic automation

## 48.2 Pro (Commercial / Subscription)

Advanced agents and complex autonomous capabilities are **reserved for the Pro tier** (commercial/closed-source add-ons or managed cloud services):

- **Specialist Agent Access:** Future complex specialists (Researcher with browser automation, Coder agent, Finance agent, Social agent)
- **Managed Zero-Config Cloud AI:** Hosted low-latency voice pipeline (Deepgram + premium LLMs) without needing to configure API keys
- **Multi-Agent Swarm Collaboration:** Advanced cross-agent delegation and autonomous multi-step planning
- **Encrypted Cloud Sync:** Cross-device sync (desktop, mobile, tablet)
- **Enterprise & Complex Integrations:** Advanced email automation, cloud calendar sync (Google/Outlook), deep desktop automation
- Priority support and early access to experimental capabilities

## 48.3 BYOK Developer

Users supply their own API credentials:

- User controls provider billing directly (Deepgram, Cloudflare, OpenAI, local Ollama)
- Available on the Free tier for core agents (Manager + Organizer)
- Allows power users to audit privacy and minimize software subscription costs

## 48.4 Skin Marketplace

Cosmetic, personality, and voice identity monetization remains separate from functional agent capabilities:

- Free default skins (Kairo, Kooki)
- Premium commercial skins
- Premium custom voices
- Creator-submitted skins & themes (revenue share model)
- Curated character and productivity personas

## 48.5 Licensing & Code Distribution Roadmap

To balance development privacy, community trust, and long-term commercial protection, Poiesis follows a phased licensing strategy:

1. **V1 Development Phase:**
   - **Private Repository:** Codebase remains strictly private/internal during V1 development.
   - Allows rapid architectural iteration, benchmarking, and internal dogfooding without premature exposure or competitive copying.

2. **Public Launch Phase (Post-V1):**
   - **Core Client & V1 Agents:** Released under **GNU AGPLv3** (Open Source).
   - Guarantees transparency and privacy auditability for users trusting Poiesis with local files and voice.
   - Prevents commercial competitors from creating closed-source proprietary SaaS forks of the core engine without sharing their code.
   - **Advanced Capabilities & Future Agents:** Kept as proprietary commercial modules (Open-Core model) unlocked via the Pro subscription.

---

# 49. Monetization Economics

Pricing should not be finalized before measuring actual usage.

Important variables:

- STT cost
- LLM cost
- TTS cost
- Average voice session duration
- Average requests per user/day
- Average cloud tokens/user/day
- Pro conversion rate
- Infrastructure cost
- Support cost

The product should measure actual unit economics before committing to pricing.

A lifetime unlimited cloud-use plan is potentially dangerous because recurring AI inference costs can exceed the one-time purchase price.

---

# 50. Data Ownership

Product principle:

> **The user's data belongs to the user.**

Poiesis should prioritize:

- Local storage
- User control
- Transparent cloud usage
- Data minimization
- Memory management
- User deletion
- Privacy modes

Private memories should not be used for model training without explicit opt-in.

---

# 51. Security Requirements

The system must protect:

- API keys
- Personal memories
- Email data
- Calendar data
- Task data
- Local documents
- System controls
- Credentials
- Tool execution

Particularly sensitive capabilities should use explicit permissions and confirmation.

Arbitrary shell execution and GUI automation must be treated as high-risk capabilities.

---

# 52. Observability

Poiesis should include structured observability.

Important metrics include:

- STT latency
- LLM time to first token
- TTS latency
- TTFA
- Full response latency
- Tool execution time
- Agent routing accuracy
- Intent accuracy
- Error rates
- Barge-in latency
- Cancellation success
- Cloud usage
- Token usage
- Cost per interaction

Observability should avoid unnecessarily storing sensitive user content.

---

# 53. Performance Goals

## 53.1 Sub-Second Voice Loop

Goal:

> **TTFA < 800 ms**

for normal requests under defined benchmark conditions.

## 53.2 Zero-Friction Thought Capture

Users should be able to capture:

- Tasks
- Routines
- Reminders

hands-free while remaining in their workflow.

Target:

> **98%+ intent accuracy**

This should be measured against a controlled benchmark of common Poiesis commands, rather than arbitrary human language.

## 53.3 GUI

The GUI should feel responsive and polished.

The stated project goal is:

> **A high-quality / "perfect" GUI experience**

The practical engineering target should therefore focus on:

- Low perceived latency
- Clear state transitions
- Minimal clutter
- Reliable feedback
- Consistent visual design
- Accessible confirmations
- Smooth voice interaction

---

# 54. Example Benchmark Commands

The intent benchmark should cover common real-world commands such as:

### Task Creation

> "Remind me to buy milk at 10 AM."

### Routine

> "Add cycling at 6 PM every day starting tomorrow."

### Task Modification

> "Move my report task to Friday."

### Completion

> "Mark the database task as done."

### Calendar

> "What meetings do I have tomorrow?"

### Scheduling

> "Find me an hour to work on Poiesis tomorrow."

### Email

> "Find the email from Rahul about the project."

### Drafting

> "Draft an email to my professor asking for an extension."

### System Control

> "Lower the volume."

### Explicit Specialist Mode

> "I want to talk to my Organizer."

### Return to Manager

> "Back to Manager."

The benchmark should measure intent classification, argument extraction, tool selection, and successful execution.

---

# 55. Failure Handling

Poiesis must handle:

- STT failure
- TTS failure
- LLM timeout
- LLM provider failure
- Tool failure
- Network failure
- Permission denial
- Invalid arguments
- Calendar conflicts
- Email failures
- Scheduler failures
- User interruption

Failures should be surfaced naturally.

Example:

> "I couldn't access your calendar right now."

rather than exposing raw stack traces to the user.

Developer mode may expose detailed diagnostics.

---

# 56. Provider Abstraction

Provider implementations should be replaceable.

## LLM

```text
LLM interface
├── Local
├── Cloudflare
└── Other provider
```

## STT

```text
STT interface
└── Deepgram
```

Future providers can be added without rewriting the voice architecture.

## TTS

```text
TTS interface
├── Deepgram
├── Edge TTS
├── Kitten TTS
└── Future providers
```

Deepgram may be the initial provider, but TTS must remain pluggable.

---

# 57. Recommended Technology Stack

## Backend

- Python
- asyncio

## Desktop GUI

- Tauri

## VAD

- Silero VAD

## STT

- Deepgram Streaming STT

## TTS

Provider abstraction, initially potentially:

- Deepgram
- Edge TTS
- Kitten TTS

## LLM

Provider abstraction supporting:

- Local models
- Cloudflare
- Other cloud providers

## Database

- SQLite

## Vector Database

- ChromaDB

## Data Validation

- Pydantic

## Scheduler

Potentially:

- APScheduler
- Equivalent scheduler implementation

## API

- FastAPI where required

## Testing

- pytest

## Package Management

- uv

## Observability

- Structured logging
- OpenTelemetry

---

# 58. Architecture Interfaces

Architecture should be driven by interfaces rather than vendor libraries.

Core interfaces should exist for:

- Agent
- Tool
- Memory
- LLM
- STT
- TTS
- Scheduler
- Policy

This allows components to be replaced without redesigning the entire application.

---

# 59. Recommended High-Level Architecture

```text
                         ┌───────────────────┐
                         │    User Voice     │
                         └─────────┬─────────┘
                                   │
                                   ▼
                         ┌───────────────────┐
                         │    Voice Layer    │
                         │ VAD / STT / TTS   │
                         └─────────┬─────────┘
                                   │
                                   ▼
                         ┌───────────────────┐
                         │   Policy Layer    │
                         └─────────┬─────────┘
                                   │
                                   ▼
                         ┌───────────────────┐
                         │      Manager      │
                         │      Kairo        │
                         └──────┬─────┬──────┘
                                │     │
                       Direct   │     │ Delegate
                                │     ▼
                                │ ┌─────────────────┐
                                │ │    Organizer    │
                                │ │      Kooki      │
                                │ └────────┬────────┘
                                │          │
                                │          ▼
                                │   ┌───────────────┐
                                │   │     Tools     │
                                │   └───────┬───────┘
                                │           │
                                │           ▼
                                │   ┌───────────────┐
                                │   │    Systems    │
                                │   │ Tasks/Calendar│
                                │   │ Email/Routines│
                                │   └───────────────┘
                                │
                                ▼
                         ┌───────────────────┐
                         │      Memory       │
                         │ SQLite + ChromaDB │
                         └───────────────────┘
```

---

# 60. Complete Request Lifecycle

A typical voice request should follow:

```text
Microphone
 ↓
Silero VAD
 ↓
Streaming STT
 ↓
Partial transcript
 ↓
Policy Layer
 ↓
Manager
 ↓
Intent understanding
 ↓
Direct response OR delegation
 ↓
Specialist
 ↓
Memory retrieval when needed
 ↓
Tool selection
 ↓
Policy / permission check
 ↓
Confirmation if required
 ↓
Tool execution
 ↓
Result
 ↓
Manager
 ↓
Response generation
 ↓
Streaming TTS
 ↓
Speaker
```

---

# 61. Memory-Aware Request Lifecycle

```text
User request
 ↓
Policy
 ↓
Manager
 ↓
Memory Service
 ↓
Relevant context
 ↓
Manager / Specialist
 ↓
Tool selection
 ↓
Policy
 ↓
Tool
 ↓
Result
 ↓
Response
```

---

# 62. Context Firewall Request Lifecycle

For cloud reasoning:

```text
Local request
 ↓
Memory retrieval
 ↓
Context Firewall
 ↓
Data minimization
 ↓
Sensitive-data redaction
 ↓
Approved context
 ↓
Cloud LLM
 ↓
Response
```

---

# 63. Permission Request Lifecycle

For sensitive actions:

```text
User
 ↓
Manager
 ↓
Agent
 ↓
Tool request
 ↓
Policy
 ↓
Risk evaluation
 ↓
Permission check
 ↓
Confirmation
 ↓
Tool execution
 ↓
Result
```

---

# 64. Project Folder Structure

Recommended structure:

```text
poiesis/
│
├── README.md
├── pyproject.toml
├── .env.example
├── .gitignore
│
├── docs/
│   ├── PRD.md
│   ├── ROADMAP.md
│   ├── ARCHITECTURE.md
│   ├── INTERFACES.md
│   ├── DATA_MODELS.md
│   ├── EXECUTION_FLOWS.md
│   ├── AGENTS.md
│   ├── TOOLS.md
│   ├── MEMORY.md
│   ├── SECURITY.md
│   │
│   └── decisions/
│       ├── ADR-001-agent-architecture.md
│       ├── ADR-002-memory-architecture.md
│       ├── ADR-003-voice-architecture.md
│       └── ADR-004-permission-model.md
│
├── src/
│   └── poiesis/
│       │
│       ├── main.py
│       ├── config.py
│       │
│       ├── core/
│       │   ├── agent.py
│       │   ├── tool.py
│       │   ├── message.py
│       │   ├── events.py
│       │   └── exceptions.py
│       │
│       ├── manager/
│       │   ├── manager.py
│       │   ├── router.py
│       │   ├── delegation.py
│       │   └── prompts/
│       │       └── manager.txt
│       │
│       ├── agents/
│       │   └── organizer/
│       │       ├── agent.py
│       │       ├── planner.py
│       │       └── prompts/
│       │           └── organizer.txt
│       │
│       ├── tools/
│       │   ├── tasks/
│       │   ├── routines/
│       │   ├── calendar/
│       │   ├── email/
│       │   └── system/
│       │
│       ├── memory/
│       │   ├── service.py
│       │   ├── retrieval.py
│       │   ├── models.py
│       │   ├── conversation/
│       │   └── vector/
│       │
│       ├── policy/
│       │   ├── policy_engine.py
│       │   ├── permissions.py
│       │   ├── privacy.py
│       │   └── safety.py
│       │
│       ├── llm/
│       │   ├── client.py
│       │   ├── streaming.py
│       │   └── models.py
│       │
│       ├── voice/
│       │   ├── pipeline.py
│       │   ├── audio.py
│       │   ├── vad/
│       │   ├── stt/
│       │   └── tts/
│       │
│       ├── scheduler/
│       │   ├── scheduler.py
│       │   └── jobs.py
│       │
│       ├── database/
│       │   ├── connection.py
│       │   ├── models.py
│       │   └── migrations/
│       │
│       ├── skins/
│       │   ├── models.py
│       │   └── registry.py
│       │
│       └── observability/
│           ├── logging.py
│           ├── metrics.py
│           └── tracing.py
│
├── frontend/
│   └── tauri/
│       └── ...
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
│
└── scripts/
    ├── setup_db.py
    └── dev.py
```

For the actual MVP implementation, future agent directories can be omitted until those agents are being built. The architecture should still allow them to be added without restructuring the core.

---

# 65. Development Strategy

Do not attempt to build the entire multi-agent ecosystem before validating the core loop.

The first meaningful vertical slice should be:

```text
Voice / Text Input
 ↓
Policy
 ↓
Kairo Manager
 ↓
Kooki Organizer
 ↓
Create Task Tool
 ↓
Response
 ↓
TTS
```

This should prove:

- Voice input
- Intent understanding
- Routing
- Agent delegation
- Tool calling
- Permission handling
- Database persistence
- Response generation
- Voice output

Only after this works reliably should additional tools and capabilities be added.

---

# 66. MVP Non-Goals

The MVP should explicitly avoid:

- Researcher agent
- Coder agent
- Finance agent
- Social agent
- Graph database
- Full GUI workspace
- Arbitrary shell execution
- Full GUI mouse/keyboard automation
- Marketplace
- Cloud account requirement
- Cloud sync
- Large agent hierarchy
- Complex multi-agent collaboration
- Random proactive conversation

These should not distract from the core product.

---

# 67. v1.5 Roadmap

Potential v1.5 additions:

- Researcher
- Browser/search capabilities
- Application-level computer control
- One-click installation packages
- Better memory management
- Expanded automation
- Better GUI workspace
- More TTS/STT providers
- More advanced scheduling
- Improved proactive behavior
- Better benchmarking

---

# 68. v2 Roadmap

Potential v2 additions:

- Coder
- Finance
- Social
- Advanced computer control
- GUI automation
- Shell control
- Agent marketplace
- Skin marketplace
- Creator ecosystem
- Accounts
- Cloud sync
- Cross-device support
- Advanced graph memory if justified
- More advanced multi-agent collaboration

---

# 69. Testing Strategy

Testing should occur at multiple levels.

## Unit Tests

Test independently:

- Manager routing
- Delegation
- Policy
- Permissions
- Tool validation
- Memory operations
- Scheduler logic
- Agent logic

## Integration Tests

Test:

- Voice pipeline
- Manager + Organizer
- Organizer + tools
- Memory retrieval
- Policy + tools
- LLM provider abstraction

## End-to-End Tests

Test full user journeys:

```text
Voice
 ↓
STT
 ↓
Manager
 ↓
Organizer
 ↓
Tool
 ↓
Database
 ↓
LLM
 ↓
TTS
```

---

# 70. Reliability Requirements

Poiesis should prioritize reliability over architectural complexity.

The biggest product risks are:

1. Voice latency
2. Voice recognition reliability
3. Tool execution reliability
4. Agent routing reliability
5. Security
6. Permission mistakes
7. Poor UX
8. Unwanted interruptions

Adding more agents does not solve these problems.

---

# 71. Product Risk

The concept can work commercially, but the product does not become valuable merely because it has:

- Multiple agents
- Voice
- Local AI
- A fancy interface

The core value must come from:

> **Reliable execution with minimal user friction.**

The largest risks are not the number of agents.

They are:

- Latency
- Reliability
- Security
- UX
- Correct execution
- Trust

Building ten agents before solving these problems would create:

> **Impressive architecture, frustrating product.**

---

# 72. Core Product Loop

The core loop should be:

```text
Think
 ↓
Speak
 ↓
Understand
 ↓
Decide
 ↓
Execute
 ↓
Confirm
 ↓
Remember
```

The system should minimize the number of manual steps between thought and execution.

---

# 73. Design Philosophy

Poiesis should feel:

- Fast
- Calm
- Useful
- Non-intrusive
- Personal
- Trustworthy
- Transparent
- Configurable
- Powerful when needed
- Quiet when not needed

The assistant should not constantly demand attention.

It should appear when useful and disappear when not.

---

# 74. Final Architecture Principle

The final architecture should follow:

> **Policy decides what is allowed.**  
> **Manager decides who handles it.**  
> **Agent decides how to solve it.**  
> **Tool executes it.**  
> **Memory provides context.**  
> **LLM provides intelligence.**  
> **Voice provides the interface.**  
> **Scheduler provides time-based execution.**  
> **Skins provide identity.**  
> **GUI provides visibility and control.**

---

# 75. Final MVP Architecture Summary

```text
                         POIESIS
                            │
              ┌─────────────┴─────────────┐
              │                           │
        Voice Interface              Text Interface
              │                           │
              └─────────────┬─────────────┘
                            │
                            ▼
                    ┌───────────────┐
                    │  Voice Layer  │
                    │ VAD/STT/TTS   │
                    └───────┬───────┘
                            │
                            ▼
                    ┌───────────────┐
                    │ Policy Layer  │
                    └───────┬───────┘
                            │
                            ▼
                    ┌───────────────┐
                    │    Manager    │
                    │     Kairo     │
                    └───────┬───────┘
                            │
                 ┌──────────┴──────────┐
                 │                     │
                 ▼                     ▼
          Direct Response        Organizer
                                  Kooki
                                    │
                                    ▼
                                  Tools
                                    │
                 ┌──────────────────┼──────────────────┐
                 │                  │                  │
               Tasks             Routines          Calendar
                 │                  │                  │
                 └──────────────────┼──────────────────┘
                                    │
                                  Email
                                    │
                                    ▼
                            Application Systems

              ┌──────────────────────────────────────┐
              │             Memory Layer              │
              │         SQLite + ChromaDB             │
              └──────────────────┬───────────────────┘
                                 │
                                 ▼
                         Context Firewall
                                 │
                                 ▼
                          Local / Cloud LLM

                         ┌───────────────┐
                         │   Scheduler   │
                         └───────┬───────┘
                                 │
                                 ▼
                    Reminders / Routines /
                    Deadlines / Automations

                         ┌───────────────┐
                         │  Skin System  │
                         └───────┬───────┘
                                 │
                       Kairo / Kooki / Future
```

---

# 76. MVP Definition of Done

The MVP is considered functionally complete when the following are working reliably:

## Voice

- [ ] Natural microphone interaction
- [ ] Silero VAD
- [ ] Streaming STT
- [ ] Partial transcript handling
- [ ] Streaming LLM output
- [ ] Streaming TTS
- [ ] TTFA target below 800 ms under defined benchmark conditions
- [ ] Barge-in/interruption

## Manager

- [ ] Kairo Manager
- [ ] Intent understanding
- [ ] Direct responses
- [ ] Specialist delegation
- [ ] Explicit specialist mode
- [ ] Return to Manager mode

## Organizer

- [ ] Kooki Organizer
- [ ] Task CRUD
- [ ] Routine CRUD
- [ ] Calendar operations
- [ ] Reminder management
- [ ] Email tools
- [ ] Basic planning
- [ ] Scheduling
- [ ] Deadline handling

## Policy

- [ ] Privacy policy
- [ ] Security policy
- [ ] Permission system
- [ ] Sensitive data protection
- [ ] Internal information protection
- [ ] Tool-level enforcement

## Memory

- [ ] SQLite source of truth
- [ ] ChromaDB semantic memory
- [ ] Memory Service
- [ ] Conversation storage
- [ ] Memory extraction
- [ ] Memory retrieval
- [ ] Memory editing
- [ ] Memory deletion

## Privacy

- [ ] Context firewall
- [ ] Data minimization
- [ ] Privacy mode
- [ ] Balanced mode
- [ ] Intelligence mode
- [ ] BYOK

## Scheduler

- [ ] Reminders
- [ ] Recurring routines
- [ ] Deadline notifications
- [ ] Meeting notifications
- [ ] Explicit automations
- [ ] No random chatter

## GUI

- [ ] Floating HUD
- [ ] Live transcript
- [ ] Voice status
- [ ] Agent identity
- [ ] Confirmation UI
- [ ] Memory controls
- [ ] Privacy controls

## System

- [ ] Linux support
- [ ] Developer installation
- [ ] Configuration system
- [ ] Structured logging
- [ ] Metrics
- [ ] Error handling
- [ ] Tests

---

# 77. Final Product Statement

Poiesis is a **local-first, voice-first personal execution assistant**.

It is designed to let a user speak naturally, have Poiesis understand the intent, select the right capability, safely execute the required action, remember important context, and respond conversationally.

The MVP intentionally stays small:

```text
Kairo Manager
+
Kooki Organizer
+
Voice
+
Policy
+
Memory
+
Tools
+
Scheduler
+
Hybrid LLM
+
Privacy
+
GUI
```

Everything else should be added only after this core system is reliable.

The long-term objective is to evolve Poiesis into a personal AI operating layer with specialized capabilities, computer control, advanced memory, configurable identities, automation, and an ecosystem of skins and extensions—while preserving the core principle:

> **The user's data belongs to the user, and the assistant exists to help the user execute, not to interrupt or control them.**
