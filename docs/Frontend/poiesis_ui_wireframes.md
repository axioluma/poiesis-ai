# Poiesis UI Wireframes
**Version:** 1.0  
**Date:** 2026-10-29  
**Purpose:** Incremental, implementation-ready screen and interaction guide for the Poiesis desktop UI.

## How to use this document

Implement one phase at a time. For every phase:
1. Inspect the current repository and existing contracts.
2. Implement only the approved phase.
3. Run the existing app, tests, lint, and type checks.
4. Report changed files, behavior, test results, and unresolved questions.
5. Stop for review before continuing.

### Source-of-truth rules
- The existing Poiesis V1.1 repository and backend are the source of truth.
- Read the Design System and UI System Architecture documents before coding.
- Do not rewrite working backend, agent, voice, memory, or task logic to fit a mockup.
- Do not invent APIs, events, permissions, fields, or capabilities.
- Use real application state where available. Isolate and label temporary fixtures if a backend capability is missing.
- Keep Agent Skin, AI Core, active Agent, radial navigation, and voice state separate concepts.
- Reuse existing project conventions. Do not install dependencies without explaining why and getting approval.

## 1. Product model

- **AI Core:** Persistent control/navigation mechanism. Clicking it opens radial navigation. Its visual state can reflect voice/system activity, but navigation state and voice state are independent.
- **Agent Skin:** The visible personality/companion on Home. It has appearance, animation, voice, and personality settings. It is not the Agent itself.
- **Agent:** A worker with role, capabilities, availability, and activity. Executive Supervisor is the default primary agent unless the user chooses another.
- **Chat:** Conversation associated with an agent. It expands over Home without unnecessarily replacing the Skin-first experience.
- **Radial navigation:** Primary Home navigation to Chat, Agents, Memory, and Calendar.
- **Profile:** User identity and connected services, outside the radial menu.
- **Settings:** Application/system configuration, outside the radial menu.

Initial availability (confirm against backend): Executive Supervisor and Operations Specialist available; Researcher and Coder locked/unavailable. Do not hard-code availability if the backend provides it. Do not imply future agents are available unless the product configuration supports them.

## 2. Global shell

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS / product mark           SYSTEM STATUS       Profile   Settings  │
├──────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│                         CURRENT WORKSPACE                               │
│                                                                          │
├──────────────────────────────────────────────────────────────────────────┤
│ Optional compact contextual status/activity strip                       │
└──────────────────────────────────────────────────────────────────────────┘
```

- Top-left: Poiesis mark/wordmark.
- Top-right: compact system status, Profile, Settings.
- Main workspace: screen-specific content.
- No permanent bottom tab bar on Home; the Core radial menu is the primary workspace navigation.
- Use existing design tokens. Direction: dark graphite, restrained signal-yellow/warm-gold accents, geometric frames, thin technical lines, readable type. Avoid excessive neon, meaningless decoration, and panels that compete with the Skin.

---

## 3. Screen 01 — Home, radial menu closed

**Priority:** First UI implementation after repository audit.

**Purpose:** The active Agent Skin is the main visual presence. The Core is integrated into its surrounding frame and acts as the navigation trigger.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS                                     ● SYSTEM STATUS [Profile] [⚙]│
│                                                                          │
│                    EXECUTIVE SUPERVISOR · ACTIVE SKIN                   │
│                                                                          │
│                           Good morning.                                  │
│                  What would you like me to take care of?                 │
│                                                                          │
│                           ╭────────────╮                                 │
│                        ╭──┤  SKIN +    ├──╮                              │
│                        │  │  AI CORE   │  │                              │
│                        ╰──┤ CORE FRAME ├──╯                              │
│                           ╰────────────╯                                 │
│                                                                          │
│                       [ Talk ]  [ Open chat ]                            │
│                                                                          │
│                  Current agent: Executive Supervisor                     │
│                    Recent activity (compact/optional)                   │
└──────────────────────────────────────────────────────────────────────────┘
```

The sketch is structural, not pixel-perfect. Do not invent a specific character design or rendering technology.

### Required elements
1. Global shell: brand, status, Profile, Settings.
2. Active Agent and Skin label.
3. Context-aware greeting where supported; otherwise use a safe neutral fallback.
4. Central Skin/Core composition.
5. **Talk** control wired to existing voice behavior.
6. **Open chat** control to expand conversation.
7. Optional compact recent activity, only if meaningful activity data exists.

### Behavior
- Click Core → open radial menu.
- Talk → use the existing voice-start behavior and reflect its actual result.
- Open chat → expand conversation while retaining Skin/Core context.
- Profile → profile and connected services.
- Settings → application settings.
- Agent/Skin switching updates relevant identity without resetting unrelated state.
- Do not show “system ready” unless actual application status confirms it.

### Home states
Idle, Listening, Processing, Thinking (only if separately represented by the real system), Speaking, Voice unavailable/error, Radial menu open, Chat expanded, System disconnected/degraded.

Do not merge navigation and voice into one boolean. Reuse the existing state machine where available.

### Acceptance criteria
- Home is Skin-first, not a conventional dashboard.
- Core is visible and clearly interactive.
- Profile and Settings stay outside the radial menu.
- Talk and Open chat work or clearly report unavailable state.
- No fake live activity or fabricated status.

---

## 4. Screen 02 — Radial navigation open

**Priority:** After the Home closed state is reviewed.

**Purpose:** The Core unfolds into a true radial menu with destinations orbiting the center.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS                                     SYSTEM STATUS [Profile] [⚙]  │
│                                                                          │
│                              ┌─ CHAT ─┐                                  │
│                          .---'         '---.                             │
│               ┌ CALENDAR ┐                 ┌ AGENTS ┐                    │
│               └──────────┘     ┌─────┐     └────────┘                    │
│                                │CORE │                                   │
│                                │SKIN │                                   │
│                                └─────┘                                   │
│                          '---.         .---'                             │
│                              └ MEMORY ┘                                  │
│                                                                          │
│                          Select a workspace                              │
└──────────────────────────────────────────────────────────────────────────┘
```

### Initial destinations
- **Chat**
- **Agents**
- **Memory**
- **Calendar**

Profile and Settings are excluded.

### Interaction rules
- Click Core → open/close radial menu.
- Click destination → select it and open the relevant panel/workspace.
- Escape → close menu and return to prior state.
- Click outside → close, unless it conflicts with a modal/accessibility behavior.
- Keyboard users can reach destinations in a predictable order and activate with Enter/Space; show focus clearly.
- Hover, focus, and selected states must be visually distinct.
- Chat opens as a panel without destroying Home/Skin state. Agents, Memory, and Calendar may open full workspaces while preserving recoverable context.
- Opening navigation must not accidentally activate voice listening.

### Motion guidance
- Outer Core frame separates/rotates/unfolds.
- Destinations appear around the Core with a short stagger.
- Initial timing target: 180–320 ms, tuned to the existing motion system.
- Respect reduced-motion preferences with fade/short position transitions.
- Never block input while decorative motion completes.

### Acceptance criteria
- The menu is genuinely radial/orbital, not a rectangular dropdown with circular buttons.
- Four destinations remain legible and selectable at supported desktop sizes.
- Navigation state is independent of voice state.
- Keyboard and reduced-motion support are present.

---

## 5. Screen 03 — Home with expanded Chat

**Purpose:** Enable text conversation without losing the Skin-first experience.

```text
┌─────────────────────────────────────────────┬────────────────────────────┐
│ POIESIS                           [Profile]  │ CHAT · EXECUTIVE SUPERVISOR│
├─────────────────────────────────────────────┤────────────────────────────│
│                                             │                            │
│              ACTIVE SKIN + CORE             │  Conversation messages     │
│                                             │                            │
│          Skin animation reflects state      │                            │
│                                             │                            │
│                [Talk / Mute]                │                            │
│                                             │                            │
│                                             │────────────────────────────│
│                                             │ [Write a message…] [Send]  │
└─────────────────────────────────────────────┴────────────────────────────┘
```

### Required behavior
- Skin/Core remains visible in a reduced but meaningful area.
- Chat panel clearly identifies the active agent.
- Messages distinguish user and agent.
- Composer uses the existing conversation API.
- Loading, streaming, and error states follow the actual backend contract.
- Close/collapse returns to Home without losing conversation history.
- Show user-friendly tool/agent activity only if supported; do not expose raw internal logs by default.
- Do not assume simultaneous voice and text are supported; inspect the current pipeline.

### Acceptance criteria
- Chat expands without unnecessarily leaving Home.
- Conversation survives collapse/reopen.
- Errors/loading states are understandable.
- No fabricated streaming, handoffs, or tool activity.

---

## 6. Screen 04 — Agent Roster

**Purpose:** Show available, selected, and locked agents.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS / AGENTS                                         [Back to Home]  │
│                                                                          │
│ AGENT ROSTER                                                             │
│ Choose who is responsible for the next task.                             │
│                                                                          │
│ ┌──────────────────────────┐  ┌──────────────────────────┐              │
│ │ ● EXECUTIVE SUPERVISOR   │  │ ○ OPERATIONS SPECIALIST   │              │
│ │ Active                   │  │ Available                 │              │
│ │ Overall coordination     │  │ Tasks and routines        │              │
│ │ [Current agent]          │  │ [Select agent]            │              │
│ └──────────────────────────┘  └──────────────────────────┘              │
│                                                                          │
│ ┌──────────────────────────┐  ┌──────────────────────────┐              │
│ │ 🔒 RESEARCHER            │  │ 🔒 CODER                  │              │
│ │ Locked/unavailable       │  │ Locked/unavailable       │              │
│ └──────────────────────────┘  └──────────────────────────┘              │
└──────────────────────────────────────────────────────────────────────────┘
```

### Card fields
Use only fields present in the current model: name, role, availability, active state, current task/activity, select action.

### Behavior
- Selecting an available agent updates the active-agent context according to existing rules.
- Active card gets stronger frame/identity accent; available inactive cards are neutral.
- Locked agents are muted and non-selectable. Explain the reason only if known.
- Do not imply a locked agent can be unlocked by payment/settings unless that feature exists.
- Agent selection must not silently change the Skin unless product logic explicitly links them.

### Acceptance criteria
- Status is not conveyed by color alone.
- Selection respects backend permissions and availability.
- Active agent identity is consistent across Home and Chat.
- No fictional capabilities/activity.

---

## 7. Screen 05 — Calendar (tasks and routines)

**Purpose:** Manage tasks, routines, due dates, and completion.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS / CALENDAR                                         [+ New task]  │
│                                                                          │
│ CALENDAR / TASKS & ROUTINES                                              │
│ [Today] [Upcoming] [All tasks] [Routines]                               │
│                                                                          │
│ ┌────────────────────────────────────┐ ┌──────────────────────────────┐ │
│ │ TASK LIST                          │ │ SELECTED TASK                │ │
│ │ ○ Task title                       │ │ Title                        │ │
│ │ ○ Task title                       │ │ Due date / time              │ │
│ │ ✓ Completed task                   │ │ Status                       │ │
│ │                                    │ │ Notes (if supported)         │ │
│ │                                    │ │ [Edit] [Complete]            │ │
│ └────────────────────────────────────┘ └──────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────┘
```

### Behavior
- View supported tasks/routines.
- Create, edit, complete, delete, and reschedule only where supported.
- Validate required fields; show save/error feedback.
- Include loading, empty, error, and populated states.
- Confirm destructive actions and make recovery possible where appropriate.
- Show task origin only if backend records it.
- Do not assume agent automation/proactivity that is not implemented.
- Handle dates/time zones according to existing project conventions.

---

## 8. Screen 06 — Memory

**Purpose:** Make Poiesis memory understandable and controllable.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS / MEMORY                                                         │
│ MEMORY                                                                   │
│ What Poiesis remembers and uses for context.                             │
│ [Search memory…] [Filter, if supported]                                  │
│                                                                          │
│ ┌──────────────────────────────────────────────────────────────────────┐ │
│ │ Memory item / title                                                  │ │
│ │ Summary                                                              │ │
│ │ Category / source / updated time (only if available)                 │ │
│ │ [View] [Edit] [Pin] [Forget/Delete] (supported actions only)         │ │
│ └──────────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────┘
```

### Behavior and safety
- Show only memory types actually stored by the current backend.
- Search/filter only if supported or safely implemented client-side.
- Make edit, pin, forget/delete actions explicit; confirm destructive actions.
- Explain the effect of irreversible deletion where appropriate.
- Show source/category/timestamps only if available.
- Do not expose secrets, credentials, hidden system prompts, or internal implementation details as user memory.
- Respect existing privacy and permission rules.
- Distinguish stored memory from current conversation context only where the system supports that distinction.

---

## 9. Screen 07 — User Profile

**Purpose:** User identity and connected services. Keep it deliberately small at first.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS / PROFILE                                                        │
│ PROFILE                                                                  │
│ ┌──────────────────────────────────────────────────────────────────────┐ │
│ │ Avatar / image                                                       │ │
│ │ Name                                                                 │ │
│ │ [Edit profile, only if supported]                                    │ │
│ └──────────────────────────────────────────────────────────────────────┘ │
│ CONNECTED SERVICES                                                       │
│ ┌──────────────────────────────────────────────────────────────────────┐ │
│ │ Service name       Connection status        [Manage/Connect]          │ │
│ └──────────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────┘
```

- Profile is about the user, not the Agent or Skin.
- Initially include Name, Avatar/Image, Connected Services, subject to current capabilities.
- Never display credentials or secret tokens.
- Use existing authentication/connection flows; do not invent a new account model.

---

## 10. Screen 08 — Settings

**Purpose:** Application and system configuration.

Suggested sections, only where supported:
- General/startup behavior
- Voice input/output
- Appearance and Skin selection
- Agent preferences
- Connected services/permissions using the existing permission model
- System status/diagnostics
- About/version

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ POIESIS / SETTINGS                                                       │
│ SETTINGS                                                                 │
│ ┌──────────────────┐ ┌─────────────────────────────────────────────────┐ │
│ │ General          │ │ Selected settings section                       │ │
│ │ Voice            │ │                                                 │ │
│ │ Appearance       │ │ Controls backed by actual app configuration     │ │
│ │ Agents           │ │                                                 │ │
│ │ Services         │ │ [Save] or immediate apply, as appropriate       │ │
│ │ System status    │ │                                                 │ │
│ └──────────────────┘ └─────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────┘
```

- Only show controls with a real effect.
- Do not create a competing frontend-only permissions model.
- Distinguish healthy, disconnected, and degraded service states.
- Explain errors in user-facing language.
- Do not make unavailable features look enabled.

---

## 11. Startup and activation experience

Implement after Home and core interactions are stable.

### Intended sequence
1. App opens in dormant/standby state.
2. User activates the central control.
3. Control rotates approximately 90 degrees.
4. Surrounding frame unfolds/separates.
5. App resolves actual system status.
6. Default Executive Supervisor and configured Skin become active.
7. Skin plays its activation animation.
8. Context-aware greeting plays or appears if voice is ready.
9. Home closed-menu state becomes interactive.

### Constraints
- Do not claim services are ready before status is known.
- Show recoverable errors if startup/voice services fail.
- Do not block keyboard access or recovery.
- Avoid duplicate greetings when restoring the app/window.
- Respect audio state and existing voice pipeline.

---

## 12. State model

Keep navigation state independent from voice/system state.

Illustrative types only; adapt to the repository and avoid duplicating an existing state machine:

```ts
type NavigationState =
  | "home"
  | "radial-open"
  | "chat-expanded"
  | "agents"
  | "calendar"
  | "memory"
  | "profile"
  | "settings";

type VoiceState =
  | "idle"
  | "listening"
  | "processing"
  | "thinking"
  | "speaking"
  | "unavailable"
  | "error";
```

Visual guidance:
- **Idle:** subtle ambient motion.
- **Listening:** clear listening indicator and responsive motion.
- **Processing:** segmented ring/frame motion.
- **Thinking:** distinct only if backend can identify it.
- **Speaking:** synchronized motion if audio timing is available; otherwise restrained animation.
- **Unavailable/error:** clear status; no misleading active animation.
- **Radial open:** navigation state only; it does not imply a voice-state change.

---

## 13. Shared component boundaries

Suggested responsibilities; match existing naming conventions and reuse existing components:
- `AppShell`
- `SystemStatus`
- `ProfileMenu`
- `SettingsEntry`
- `HomeScreen`
- `AgentSkinView`
- `AICore`
- `RadialNavigation`
- `VoiceControls`
- `ChatPanel`
- `AgentRoster`
- `AgentCard`
- `CalendarWorkspace`
- `MemoryWorkspace`
- `ProfileScreen`
- `SettingsScreen`
- `ActivityItem` (only if meaningful activity exists)

Separation rules:
- `AgentSkinView` renders Skin appearance/animation.
- `AICore` renders Core and handles Core interactions.
- `RadialNavigation` renders destinations and reports selection.
- A state/controller layer coordinates navigation and voice state.
- Backend/service adapters remain outside purely presentational components.
- Components must not create duplicate sources of truth for agent, voice, or memory state.

---

## 14. Implementation phases and approval gates

### Phase 0 — Repository audit (no code changes)
- Inspect structure, routes/screens, package scripts, design tokens, state management, backend APIs/events, and tests.
- Read project instructions and supplied architecture/design docs.
- Report reusable pieces, gaps, integration risks, and the smallest safe plan.
- Do not edit files or install dependencies.
**Gate:** Review the audit before implementation.

### Phase 1 — Shared shell + Home closed state
- Build shell, persistent Profile/Settings controls, Skin/Core composition, greeting.
- Wire Talk/Open chat to existing behavior where possible.
- Add honest loading/error/disconnected states.
**Gate:** Review Home before radial navigation.

### Phase 2 — Radial navigation
- Add Chat, Agents, Memory, Calendar.
- Implement open/close, selection, keyboard, reduced motion, focus.
- Keep voice state independent.
**Gate:** Review geometry, motion, and behavior.

### Phase 3 — Expanded Chat
- Expand/collapse while retaining Home/Skin context.
- Integrate existing conversation APIs and states.
- Preserve conversation context.
**Gate:** Review text/voice behavior.

### Phase 4 — Agent Roster
- Render actual available/selected/locked states.
- Wire selection to existing agent model.
- Keep Agent and Skin separate.
**Gate:** Review state propagation.

### Phase 5 — Calendar
- Integrate supported task/routine operations and empty/error states.
**Gate:** Verify data correctness.

### Phase 6 — Memory
- Inspect schema and allowed operations first.
- Implement supported memory actions and validate privacy/permissions.
**Gate:** Review memory behavior.

### Phase 7 — Profile and Settings
- Connect existing profile, services, configuration, and permission flows.
**Gate:** Review settings and service failure states.

### Phase 8 — Activation animation and polish
- Implement activation sequence, motion, sound, focus/accessibility, minimized/floating states, and system tray integration as supported by existing desktop architecture.
**Gate:** Final integration review.

---

## 15. Definition of done for every phase

- [ ] Scope matches this document.
- [ ] Existing architecture and working behavior are preserved.
- [ ] No invented API contracts or fake live state.
- [ ] Loading, empty, error, and unavailable states are handled where relevant.
- [ ] Keyboard focus and accessible labels are present.
- [ ] Reduced-motion behavior exists for significant animations.
- [ ] Existing tests, lint, and type checks pass where configured.
- [ ] No unrelated dependencies/files were changed.
- [ ] Changed files and decisions are summarized.
- [ ] Known gaps and next steps are listed.
- [ ] Work stops at the approval gate.

---

## 16. First implementation prompt

Give this prompt to your coding AI with this file, the Design System, and UI System Architecture:

> Read all supplied Poiesis design documents and inspect the existing repository before making changes. The current V1.1 repository and backend are the source of truth. Start with **Phase 0 — Repository audit only**. Do not edit files, install dependencies, or change backend behavior. Report the current UI architecture, reusable components, routing/state management, existing voice/agent/memory/task contracts, tests/scripts, and gaps between the repository and these wireframes. Recommend the smallest safe implementation plan for Phase 1. Separate verified facts from assumptions and questions. Stop and wait for approval.

After reviewing the audit, give the coding AI a separate prompt for Phase 1 only. Do not ask it to implement all phases at once.

---

## 17. Intentionally open decisions

Resolve from repository inspection and a visual prototype rather than guessing:
- Exact Skin artwork, dimensions, and rendering technology.
- Final radial item angles and responsive spacing.
- Whether Chat becomes a side panel or wider overlay at smaller desktop sizes.
- Actual data contracts and streaming events.
- Supported memory actions and task operations.
- Available system-status/diagnostic information.
- Whether Skin selection belongs in Settings or a dedicated Skin/Persona workspace.
- Activation sound and exact animation timing.

Surface questions only when they affect the current phase; do not block unrelated work.

**Product principle:** The Skin provides presence, the Core provides control, and workspaces provide capability. Build the experience incrementally while preserving the existing system.
