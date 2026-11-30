# Poiesis HUD — UI/UX Repository Audit & Implementation Plan

**Document Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Grounded Phase 0 Audit & Execution Roadmap  
**Target Architecture:** Tauri v2 + React 18 + TypeScript + Tailwind CSS

---

## 1. Executive Summary

This document establishes the verified technical baseline for the Poiesis frontend overhaul. It compares the existing repository code against the specifications in `poiesis_design_system.md`, `poiesis_ui_system_architecture.md`, and `poiesis_ui_wireframes.md`.

### Core Engineering Principles
1. **Preserve V1.1 Runtime Behavior:** No regressions in the voice pipeline (Silero VAD, Moonshine STT, Kokoro TTS, Laya intent classifier) or existing tool execution.
2. **Authority Stays in Backend:** Permissions, agent routing, tool schemas, and database operations remain authoritatively enforced in the FastAPI backend (`http://127.0.0.1:8000`).
3. **True State Synchronization:** Visual state must strictly reflect real backend state. No fabricated live telemetry, fake percentages, or simulated agent handoffs.
4. **Decoupled Frontend Architecture:** Modularize the monolithic `App.tsx` into dedicated state stores, decoupled views, and an engineered frame system.

---

## 2. Existing Repository Inspection

### 2.1 Framework & Desktop Setup
* **Desktop Shell:** **Tauri v2** (`@tauri-apps/api: ^2.0.0`, `@tauri-apps/cli: ^2.12.1`)
  * Configuration: `src-tauri/tauri.conf.json`
  * Window attributes: Frameless (`decorations: false`), transparent (`transparent: true`), `alwaysOnTop: true`, default `420x640`.
  * Lifecycle management: `src-tauri/src/lib.rs` checks for an active backend on port 8000 or spawns `poiesis.main --api`, terminating child processes upon window close.
* **Frontend Web Stack:** **React 18.3.1**, **TypeScript 5.5.4**, **Vite 5.4.21**, **Tailwind CSS 3.4.10**, **Lucide React 0.441.0** (`ui/package.json`).
* **Backend Runtime:** **FastAPI + Uvicorn** running on Python 3.14 (`src/poiesis/interfaces/api/`).
  * Realtime events: Server-Sent Events (SSE) bridge on `GET /events` streaming 16 internal `EventBus` types.

### 2.2 Current Entry Points & State Management
* **Entry Point:** `ui/src/main.tsx` $\to$ `ui/src/App.tsx`.
* **Routing:** Currently there is **no router library** (e.g., TanStack Router or React Router). Navigation is managed via simple React state:
  ```ts
  const [currentTab, setCurrentTab] = useState<DesktopNavTab>("chat"); // "chat" | "tasks" | "calendar" | "reminders" | "memory" | "settings"
  const [windowMode, setWindowMode] = useState<AppWindowMode>("full"); // "full" | "capsule"
  ```
* **State Complexity:** `App.tsx` contains 1,134 lines holding monolithic state across Tauri window resize commands, SSE listeners, PTT audio, and data fetches.

### 2.3 Existing Reusable Components
* `ConfirmationModal.tsx`: PolicyEngine tiered confirmation flow with a 30s countdown.
* `SetupWizard.tsx`: Multi-step onboarding and model readiness wizard.
* `views/ChatView.tsx`: Chat stream, latency metric badges, prompt textarea, PTT button.
* `views/TasksView.tsx`: Task items with priority badges and complete/delete handlers.
* `views/CalendarView.tsx`: Schedule cards with delete handler.
* `views/RemindersView.tsx`: Reminder cards with complete/delete handlers.
* `views/MemoryView.tsx`: Memory search bar, category filters, and deletion.
* `views/SettingsView.tsx`: Audio devices, LLM mode, privacy mode, and model inventory.

---

## 3. Comparison: Design Documents vs. Repository Reality

| Specification Area | Design Document Target | Actual Repository Reality | Status |
| :--- | :--- | :--- | :--- |
| **Activation Screen** | Dormant shell, rotating central dial (~90°), mechanical split/unfold (0.8–1.2s), skippable. | App launches directly into Full or Capsule window. First run triggers `SetupWizard`. No mechanical activation screen. | **Missing** |
| **AI Core & Skin** | Hexagonal/angular AI Core with layered mechanical frame. Communicates 6 states (`idle`, `listening`, `processing`, `thinking`, `speaking`, `error`). Clicking opens radial navigation. | Circular `AgentAvatar.tsx` with simple CSS ping pulse. Navigation and voice state are tangled. | **Needs Replacement** |
| **Navigation Paradigm** | Orbital Radial Navigation on Home (4 nodes: Chat, Agents, Memory, Calendar). No persistent sidebar on Home. | Left-hand SaaS icon sidebar (`DesktopSidebar.tsx`) with 6 vertical tabs. | **Architectural Conflict** |
| **Agent Roster** | Executive Supervisor (`manager`) & Personal Operations Specialist (`organizer`) active/available. Locked cards for Researcher, Coder, etc. Distinct identity accents. | Simple 2-way toggle button (`manager` $\leftrightarrow$ `organizer`) calling `POST /mode`. No roster view, no locked agent cards. | **Missing View** |
| **Chat Expansion** | Expands over Home as a side panel without leaving Home or unmounting the Skin/Core context. | `ChatView.tsx` occupies the entire main viewport when the "chat" tab is selected. | **Needs Refactor** |
| **Calendar Workspace** | Unified workspace combining Tasks, Routines, and Schedules with sub-navigation (`Today`, `Upcoming`, `Tasks`, `Routines`). | Split into 3 disconnected sidebar tabs: `tasks`, `calendar`, `reminders`. | **Partially Implemented** |
| **Memory Workspace** | Inspectable system resource: view, edit, pin, forget/delete. | `GET /memory` and `DELETE /memory/{id}` exist. **`PATCH` (edit) and `POST` (pin) do NOT exist in backend.** | **Partially Implemented** |
| **User Profile** | Identity card inspired by AGITO reference: Name, Avatar, Connected Services. | Not implemented. No SQLite user profile table exists. | **Missing** |
| **Visual Tokens & Frames** | Futuristic industrial language: `--p-void` (#080909), `--p-signal` (#f2f000), chamfered SVG frames, micro-labels (`SYS/001`). | Slate glassmorphism (`#0f172a`, `backdrop-blur-xl`), blue/purple glow. | **Needs Overhaul** |

---

## 4. Backend Integration Capabilities & Truth Matrix

```mermaid
flowchart LR
    subgraph UI ["Tauri Frontend (React + Vite)"]
        Home["Home + AI Core"]
        Chat["Expanded Chat"]
        Organizer["Calendar Workspace"]
        Mem["Memory Workspace"]
    end

    subgraph API ["FastAPI Endpoints (port 8000)"]
        direction TB
        E1["GET /status\nPOST /mode"]
        E2["POST /message\nPOST /ptt/start, stop"]
        E3["GET, PATCH, DEL /tasks\nGET, DEL /schedules\nGET, PATCH, DEL /reminders"]
        E4["GET /memory\nDELETE /memory/{id}"]
        E5["GET /events (SSE Bridge)"]
    end

    subgraph Backend ["Poiesis Engine"]
        Manager["Manager (Kairo)"]
        OrgAgent["Organizer (Kooki)"]
        Voice["Moonshine STT + Kokoro TTS"]
        DB[(SQLite poiesis.db)]
        Chroma[(ChromaDB Vector)]
    end

    Home --> E1 & E5
    Chat --> E2
    Organizer --> E3
    Mem --> E4
    E1 --> Manager & OrgAgent
    E2 --> Voice & Manager
    E3 --> DB
    E4 --> Chroma & DB
```

### 4.1 Verified Backend Endpoints
* **Realtime Events:** `GET /events` (SSE): Emits `transcript_partial`, `transcript_final`, `agent_changed`, `skin_changed`, `speech_started`, `speech_ended`, `tts_started`, `tts_finished`, `tool_started`, `tool_finished`, `confirmation_required`, `metrics_recorded`.
* **State & Agent Mode:** `GET /status`, `POST /mode` (valid modes: `"manager"`, `"organizer"`).
* **Conversation:** `POST /message`, `POST /ptt/start`, `POST /ptt/stop`.
* **Policy Confirmation:** `POST /confirmation` (`request_id`, `approved`).
* **Tasks & Schedules:**
  * Tasks: `GET /tasks`, `PATCH /tasks/{id}/complete`, `DELETE /tasks/{id}`.
  * Schedules: `GET /schedules`, `DELETE /schedules/{id}`.
  * Reminders: `GET /reminders`, `PATCH /reminders/{id}/complete`, `DELETE /reminders/{id}`.
* **Memory:** `GET /memory` (with search `q=`), `DELETE /memory/{id}`.
* **Hardware & Models:** `GET /system/devices`, `POST /system/devices`, `GET /models/status`, `POST /llm/config`.

### 4.2 Verified Gaps (Not in Backend)
1. **Direct Task Creation (`POST /tasks`):** Tasks are created through natural language LLM tool execution (`create_task` tool) or direct DB calls. No direct REST endpoint exists.
2. **Memory Pinning & Editing:** The backend does not expose `PATCH /memory/{id}` or a pin endpoint. Search and deletion are real; edit and pin are disabled or marked planned.
3. **Locked Agents (Researcher, Coder, etc.):** Do not exist in `src/poiesis/agents/`. They must remain strictly `LOCKED` cards in the Agent Roster.
4. **User Profile Persistence:** No user table or authentication service exists.

---

## 5. Target UI Architecture & Directory Structure

```text
ui/src/
├── components/
│   ├── shell/
│   │   ├── AppShell.tsx               # Global frame: Header strip, Profile/Settings trigger
│   │   ├── SystemStatusBadge.tsx      # Compact latency & health indicator
│   │   └── ConfirmationOverlay.tsx    # PolicyEngine confirmation frame
│   ├── core/
│   │   ├── AICore.tsx                 # Hexagonal SVG frame & radial menu trigger
│   │   ├── CoreVisualizer.tsx         # Voice state-reactive visual feedback
│   │   └── RadialNavigation.tsx       # Orbital navigation (Chat, Agents, Memory, Calendar)
│   ├── frames/
│   │   ├── TechFrame.tsx              # Chamfered SVG/CSS container
│   │   ├── TechPanel.tsx              # Asymmetrical content panel
│   │   ├── TechButton.tsx             # Stepped corner button
│   │   └── TechBadge.tsx              # Compact technical status label
│   ├── views/
│   │   ├── HomeView.tsx               # Closed state: Skin presence + Core + Talk/Chat triggers
│   │   ├── ChatDrawer.tsx             # Split-view expanded conversation drawer
│   │   ├── AgentRosterView.tsx        # Active, available, and locked agent cards
│   │   ├── CalendarWorkspace.tsx      # Unified view for Tasks, Schedules, and Reminders
│   │   ├── MemoryWorkspace.tsx        # Semantic memory search and inspectable dossier
│   │   ├── ProfileModal.tsx           # User identity & connected services
│   │   └── SettingsWorkspace.tsx      # Audio, LLM, Models, and System Status
│   └── activation/
│       └── ActivationShell.tsx        # Dormant mechanical shell & 90° opening sequence
├── state/
│   ├── navigationStore.ts             # Active workspace & drawer states
│   ├── voiceStore.ts                  # Realtime SSE pipeline, PTT, voice state
│   └── agentStore.ts                  # Selected agent, active skin, and roster status
└── styles/
    └── tokens.css                     # Poiesis color, frame, and typography tokens
```

### State Models
* **`NavigationState`:**
  ```ts
  type NavigationState = "home" | "radial-open" | "chat-expanded" | "agents" | "calendar" | "memory" | "profile" | "settings";
  ```
* **`VoiceState`:**
  ```ts
  type VoiceState = "idle" | "listening" | "processing" | "thinking" | "speaking" | "unavailable" | "error";
  ```
  *(Voice state is derived directly from backend SSE events and is kept strictly independent from navigation state).*

---

## 6. Phased Implementation Plan

| Phase | Focus | Key Files | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **Phase 1** *(Current Target)* | **Design Tokens, App Shell & Home (Closed Menu)** | `ui/src/styles/tokens.css`<br>`ui/src/components/shell/AppShell.tsx`<br>`ui/src/components/views/HomeView.tsx`<br>`ui/src/components/core/AICore.tsx` | - Poiesis color tokens & typography loaded.<br>- Home renders active Skin presence, greeting, and hexagonal AI Core.<br>- Global shell features wordmark, system status badge, Profile, and Settings triggers.<br>- Talk button triggers PTT/VAD; Open Chat triggers state toggle.<br>- No fake live activity. |
| **Phase 2** | **Orbital Radial Navigation** | `ui/src/components/core/RadialNavigation.tsx` | - Clicking AI Core unfolds orbital destinations (Chat, Agents, Memory, Calendar).<br>- Full keyboard accessibility (Tab, Enter, Escape).<br>- Navigation state strictly decoupled from voice state. |
| **Phase 3** | **Expanded Chat Split-View** | `ui/src/components/views/ChatDrawer.tsx` | - Chat expands without unmounting Home/Skin context.<br>- Preserves message streaming, latency metrics, and PTT controls. |
| **Phase 4** | **Agent Roster Workspace** | `ui/src/components/views/AgentRosterView.tsx` | - Displays Executive Supervisor (Active), Operations Specialist (Available), Researcher & Coder (Locked).<br>- Clicking available agent triggers `POST /mode` and updates global skin/accent. |
| **Phase 5** | **Unified Calendar Workspace** | `ui/src/components/views/CalendarWorkspace.tsx` | - Unifies Tasks, Schedules, and Reminders into sub-views.<br>- Connects to existing GET/PATCH/DELETE endpoints. |
| **Phase 6** | **Memory Workspace** | `ui/src/components/views/MemoryWorkspace.tsx` | - Connects to search and delete APIs.<br>- Implements inspectable technical dossier layout. |
| **Phase 7** | **Settings & Profile** | `ui/src/components/views/SettingsWorkspace.tsx`<br>`ui/src/components/views/ProfileModal.tsx` | - Audio hardware, Model Hub, and LLM configuration.<br>- Read-only user identity card. |
| **Phase 8** | **Activation Sequence & Motion Polish** | `ui/src/components/activation/ActivationShell.tsx` | - Dormant mechanical shell with 90° dial rotation and frame split.<br>- Respects reduced-motion preferences. |

---

## 7. Open Architectural Decisions to Align On

1. **Accent Token Decision:** Should the base design system accent use the wireframe's **Signal Yellow (`#f2f000`) / Industrial Warm Gold**, or retain the V1.1 **Kairo Cyan (`#0ea5e9`)** as the primary global color with agent-specific overrides?
2. **Capsule Mode vs. Radial Menu:** Does the floating Capsule widget remain as an alternative window mode (via window resizing), or does Home automatically collapse into a compact HUD when resized?
3. **Manual Task Creation:** Should we implement a direct REST endpoint in the backend (`POST /tasks`) in a subsequent phase, or should manual creation on the Calendar workspace route a message prompt to the Organizer agent?
4. **Activation Timing:** Should the activation sequence play on every app launch, or should it run once and be skipped on subsequent focus events?
