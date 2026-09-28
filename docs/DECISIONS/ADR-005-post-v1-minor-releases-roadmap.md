# ADR-005: Post-V1 Incremental Evolution & Minor Release Roadmap (v1.1 – v1.4)

**Date:** 2026-09-25  
**Status:** Accepted  
**Context:** Poiesis PRD v1.0 (Sections 6, 11, 14, 43, 67, 68), Poiesis V1 Tasks (TASK-003, TASK-012–016, TASK-018–020), ADR-002, and ADR-003.

---

## 1. Context & Problem Statement

The Poiesis PRD v1.0 and initial implementation define the MVP around a minimal viable execution layer:
- **Two agents:** Kairo (Manager) and Kooki (Organizer).
- **Core capabilities:** Local SQLite storage, Silero VAD, streaming STT/TTS (Deepgram & EdgeTTS), basic Level A system control, and a minimal Tauri floating HUD.

The PRD defines massive architectural additions for **v1.5** (Researcher Agent, headless browser scraping, Google Calendar / OAuth sync, Level B application control, one-click OS installers) and **v2.0** (Coder, Finance, and Social Agents, Level C/D GUI and shell automation, creator marketplace).

However, jumping directly from **v1.0** to **v1.5** creates severe risks:
1. **Physical Interaction Friction:** Open-mic continuous listening without push-to-talk, lack of tool execution audio feedback, and ambient noise sensitivity create daily friction.
2. **Action Irreversibility:** Spoken actions (e.g., deleting a task or note) lack a natural "Undo that" safety net, increasing user anxiety.
3. **Intent Classification Latency & Cost:** Relying purely on generative LLMs for every simple routing decision adds 300–800 ms of latency and unnecessary token overhead for deterministic classification problems.
4. **Resilience Gaps Before Web Integration:** Introducing web scraping and cloud sync (v1.5) before hardening offline fallbacks, database backups, and local productivity logic risks destabilizing the core.

Therefore, an incremental release roadmap (**v1.1 through v1.4**) is established to harden, refine, and extend the local-first foundation prior to v1.5.

---

## 2. Release-by-Release Decisions: What & Why

### 2.1 Version 1.1 — Voice & Interaction Polish

#### **What We Will Do:**
1. **Push-to-Talk (PTT) & Global Hotkey:**
   - Register an OS-level hotkey (e.g., `Super + Space` or `Ctrl + Shift + Space`) to toggle mic listening or act as a hold-to-speak Push-to-Talk trigger.
   - Decouple continuous mic streaming from speech processing so users can keep the daemon running silently in the background.
2. **Audio Earcons / Tool Execution Chimes:**
   - Implement low-latency auditory feedback tones (subtle, high-frequency earcons) played immediately when an agent initiates a tool call and when the tool finishes.
   - Ensures time-to-first-audible-feedback remains sub-200 ms even when a tool requires 1–2 seconds to execute.
3. **Dynamic VAD Noise Floor Calibration:**
   - Run a brief (500 ms – 1 s) ambient background audio sampling routine on startup or environment change to dynamically set the Silero VAD threshold offset.
   - Prevents HVAC, fan noise, or background chatter from causing false barge-ins.

#### **Why We Will Do It:**
- **Eliminates Daily Friction:** Continuous listening in real-world environments without headphones or hardware isolation frequently leads to accidental transcriptions or awkward self-triggering (as documented in ADR-002 and ADR-003).
- **Human Conversational Reassurance:** In voice interfaces, silence feels like a system freeze or dropped connection. Subtle earcons provide immediate sensory confirmation that Poiesis is working.

---

### 2.2 Version 1.2 — Action Safety, Reversibility & Decision Engine (Undo + Jev / "JAV")

#### **What We Will Do:**
1. **Undo Action Framework:**
   - Fulfill the reserved stub in `Poiesis_V1_Tasks.md` (`undo_action: UndoAction | None = None` in TASK-003).
   - Maintain an in-memory reverse-mutation stack with a configurable Time-To-Live (TTL, default 5 minutes).
   - When a destructive tool executes (e.g., `delete_task`, `update_note`, `cancel_reminder`), push an inverse operation (e.g., `create_task(previous_state)`) onto the undo stack.
   - Add a voice-level command handled by Kairo: *"Kairo, undo that"*, which pops and executes the inverse action.
2. **Jev (TypeSafe AI / "JAV") Fast Decision Engine:**
   - Integrate **Jev** as a specialized **System-1 decision and classification layer** operating immediately upstream of the Manager Agent.
   - **Architectural Division of Labor:**
     - **Jev (System 1 - Fast Path, <50 ms):** Evaluates incoming transcripts for deterministic classification:
       - Intent Routing: Categorizes requests directly (e.g., `TASK_MUTATION`, `CALENDAR_QUERY`, `NOTE_TAKING`, `SYSTEM_CONTROL`, `CONVERSATIONAL`).
       - Policy Confirmation Gating: Scores risk and determines whether an action requires explicit human confirmation.
       - Interruption vs. Chatter Scoring: Quickly classifies whether detected background speech was intended for the assistant.
     - **LLM (System 2 - Deep Reasoning & Generation):** Retained for entity extraction (complex dates, multi-clause instructions), nuanced conversational synthesis, and multi-turn contextual reasoning.

#### **Why We Will Do It:**
- **Voice Needs an "Eraser":** In graphical interfaces, users have trash bins and confirmation dialogues. In voice, accidental deletions happen easily; an instant voice undo removes fear and hesitation.
- **Latency & Efficiency:** Asking a full generative LLM to answer *"Is this a task or a calendar event?"* consumes significant tokens, adds 400–800 ms of TTFA latency, and introduces prompt-injection / parsing nondeterminism. A dedicated decision-making model like Jev returns typed, structured judgments in <50 ms with consistent deterministic boundaries.

---

### 2.3 Version 1.3 — Organizer Agent Power Features

#### **What We Will Do:**
1. **Recurring Calendar Events:**
   - Extend the RRULE parsing engine (already utilized for recurring reminders and routines in V1) into `calendar_events`.
   - Support voice commands such as: *"Schedule team standup every weekday at 10 AM until December"*.
2. **Bulk Task Operations:**
   - Add batch-capable tool methods to the Organizer Agent (`Kooki`):
     - `batch_complete_tasks(filter: dict)`
     - `batch_delete_tasks(filter: dict)`
   - Enable voice expressions such as: *"Mark all my grocery items as done"* or *"Clear all tasks completed yesterday"*.
3. **Local `.ics` / iCal File Import & Export:**
   - Provide local file import and export tools for standard `.ics` calendar files.
   - Allow users to import an existing schedule into their local SQLite database without requiring external cloud accounts.

#### **Why We Will Do It:**
- **Productivity Density:** Single-item task manipulation becomes tedious once a user manages dozens of items. Bulk operations make the assistant feel competent and efficient.
- **Local-First Interoperability:** Bridges the gap between local SQLite storage and the user's broader digital life without prematurely building complex, fragile cloud OAuth integrations.

---

### 2.4 Version 1.4 — System Resilience, Local-First Guarantees & HUD Polish

#### **What We Will Do:**
1. **Graceful Offline Fallback:**
   - Implement an automated health-check and circuit breaker around cloud providers (Cloudflare LLM, Deepgram STT/TTS).
   - If internet connectivity drops, seamlessly downgrade to the local LLM (Ollama / llama.cpp) and local TTS fallback without throwing unhandled exceptions or interrupting session state.
2. **Automated Local Database Backups:**
   - Implement automatic, atomic SQLite backup snapshots to `~/.poiesis/backups/` upon application shutdown or on a daily schedule.
   - Provide a recovery CLI command: `poiesis restore --snapshot <timestamp>`.
3. **Hot-Reloading Agent Skins:**
   - Watch `skins/<skin_id>/skin.yaml` using file-system notifications.
   - Allow real-time adjustments to persona prompts, tone guidelines, and audio pitch/rate parameters without restarting the daemon or dropping active audio devices.
4. **Floating HUD History & Transcript Drawer:**
   - Expand the minimal Tauri HUD with a collapsible drawer showing recent conversation turns, tool logs, and confirmation prompts.

#### **Why We Will Do It:**
- **Defensive Foundation Before v1.5:** Version 1.5 introduces external web browsing, search APIs, and Google Calendar syncing. Introducing network-dependent capabilities on top of a fragile local layer leads to cascading bugs. Hardening local backups and offline fallbacks ensures the core is indestructible before connecting it to the outside web.
- **Customizability & Transparency:** Power users want to tweak agent tone and inspect what actions were taken without digging through raw log files.

---

## 3. Comprehensive Version Progression Matrix

| Version | Focus / Theme | Key Deliverables | Risk Profile |
| :--- | :--- | :--- | :--- |
| **v1.0 (MVP)** | **Foundational Execution Core** | Kairo + Kooki, Streaming Voice Pipeline, SQLite, Policy Engine, Level A System Control, Floating HUD. | Baseline |
| **v1.1** | **Voice & Interaction Polish** | Push-to-Talk / Global Hotkey, Audio Earcons / Execution Chimes, Dynamic VAD Calibration. | Low |
| **v1.2** | **Action Safety & Fast Decision Layer** | Undo Action Framework (TTL stack), Jev (System-1) fast intent routing & policy gating filter. | Medium |
| **v1.3** | **Organizer Power Capabilities** | Recurring Calendar Events (RRULE), Bulk Task Voice Operations, Local `.ics` Import/Export. | Low |
| **v1.4** | **Local Resilience & UI Polish** | Offline Fallback (Ollama), Automated DB Backups, Hot-Reloadable Skins, HUD Transcript Drawer. | Low |
| **v1.5** | **The Web & Cloud Sync** | **Researcher Agent**, Headless Browser Automation, **Google Calendar / OAuth Sync**, Level B App Control. | High |
| **v2.0** | **Autonomous Platform** | **Coder**, **Finance**, and **Social Agents**, Level C/D GUI/Shell Control, Marketplace, Cloud Sync. | Major |

---

## 4. Consequences & Verification

- **Architectural Stability:** Clear boundaries prevent premature complexity. v1.5 dependencies (Puppeteer/Playwright, OAuth libraries) are kept out of the codebase until the local foundation is hardened.
- **Maintainability:** Each minor release is self-contained and independently testable through unit, integration, and voice pipeline harness suites.
- **Safety Guarantee:** The introduction of Jev in v1.2 preserves safety boundaries: deterministic Policy Layer rules remain supreme, Jev speeds up intent classification, and the generative LLM is reserved for nuanced contextual extraction and reasoning.
