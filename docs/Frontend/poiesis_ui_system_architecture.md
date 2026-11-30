# Poiesis — UI System Architecture

**Status:** Current product direction  
**Purpose:** Define what exists in the Poiesis interface, how users navigate it, how agents and skins are represented, and how system states connect to the visual UI.

---

# 1. Product Model

Poiesis is not just a chatbot.

It is a personal intelligence environment with four primary jobs:

1. Talk to the user.
2. Manage work, tasks, and routines.
3. Coordinate multiple agents.
4. Give the user visibility and control over memory and system behavior.

The UI should therefore support two layers:

```text
SURFACE
Simple personal AI
        ↓
DEPTH
Inspectable multi-agent system
```

The normal user flow should remain simple:

```text
Open
→ Activate
→ Talk
→ Get result
```

Advanced controls should be available when the user wants them.

---

# 2. Top-Level Application Structure

Initial navigation:

```text
POIESIS
│
├── HOME
├── CALENDAR
├── MEMORY
└── SETTINGS
```

This should stay intentionally small in the first serious UI version.

## HOME

The main Command Center.

Contains:

- AI Core
- active Skin
- conversation
- active Agent
- Agent Roster
- Agent Activity
- system state
- contextual actions

## CALENDAR

Contains:

- tasks
- routines
- scheduled activities
- deadlines
- task status

Frontend capabilities:

- create task
- edit task
- complete task
- delete task
- reschedule task
- inspect task details

Whether agents automatically create tasks is a backend behavior and is not part of the current frontend architecture decision.

## MEMORY

A major navigation item with its own page.

Contains:

- what Poiesis remembers
- why it remembers it
- edit memory
- delete memory
- pin memory
- forget memory

Memory should not be hidden inside Settings.

## SETTINGS

Initial sections:

```text
General
Appearance
Voice
Models
Agents
Skins
Memory
Permissions
Integrations
Keyboard Shortcuts
Privacy
System Status
```

---

# 3. Home / Command Center Architecture

The Home screen is the heart of Poiesis.

The central visual object is the **AI Core**.

Conceptually:

```text
┌─────────────────────────────────────────────────────────────┐
│ POIESIS                                  SYSTEM ONLINE      │
│                                                             │
│              ┌───────────────────────────┐                  │
│              │                           │                  │
│              │          AI CORE          │                  │
│              │                           │                  │
│              │     ACTIVE SKIN           │                  │
│              │      ANIMATION            │                  │
│              │                           │                  │
│              └───────────────────────────┘                  │
│                                                             │
│                  TRADITIONAL CHAT                           │
│                                                             │
│ ┌─────────────────┐                    ┌─────────────────┐  │
│ │ AGENT ROSTER    │                    │ AGENT ACTIVITY  │  │
│ └─────────────────┘                    └─────────────────┘  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

This is a conceptual structure, not the final pixel layout.

The final layout should remain asymmetrical, spacious, and technical rather than becoming a conventional SaaS dashboard.

---

# 4. AI Core

The AI Core is the main visual representation of Poiesis.

It should use the Poiesis hexagonal/angular visual language.

It is not simply an avatar.

The Core communicates:

- current Agent
- current Skin
- voice state
- processing state
- system activity
- presence

Possible structure:

```text
          ╱────────────╲
         ╱              ╲
        │   SKIN CORE    │
        │                │
        │      ◉         │
        │                │
         ╲              ╱
          ╲────────────╱
```

The exact geometry should be solved during the Frame System phase.

---

# 5. Skin Animation

The active Skin is visually represented inside/around the AI Core.

A Skin can influence:

```text
Voice
Personality
Speaking style
Visual appearance
Color
Animations
Humor
```

The Skin should not merely change a prompt.

It should affect the perceived identity of the system.

The Core should have different Skin animation states:

```text
IDLE
     ↓
LISTENING
     ↓
PROCESSING
     ↓
THINKING
     ↓
SPEAKING
     ↓
IDLE
```

Each state can have a different animation.

The actual animation should be designed as a reusable Skin state system, not separately hard-coded into each screen.

---

# 6. Agent Architecture

Current primary agents:

```text
Executive Supervisor
Personal Operations Specialist
```

The previous conceptual names are:

```text
Manager
Organizer
```

The product direction is to evolve them toward:

**Executive Supervisor** — primary intelligence and coordinator.

**Personal Operations Specialist** — handles operational tasks, routines, and related execution.

Initially locked:

```text
Researcher
Coder
Social
Finance
Sales
Other future specialists
```

The locked agents should still appear in the UI so the user understands that Poiesis is designed to expand.

---

# 7. Executive Supervisor

The Executive Supervisor is the default intelligence.

Normal flow:

```text
USER
 ↓
EXECUTIVE SUPERVISOR
 ↓
understands request
 ↓
handles directly
OR
 ↓
delegates
 ↓
SPECIALIST AGENT
```

The Executive Supervisor remains the main AI until the user explicitly chooses another Agent.

The user should not need to understand the internal orchestration to use Poiesis.

---

# 8. Agent Roster

The Home screen contains an Agent Roster.

The blank panel concept from the AGITO reference can be used as inspiration for this area.

The Roster displays three major states:

```text
SELECTED
AVAILABLE
LOCKED
```

Example:

```text
AGENTS

┌────────────────┐  ┌────────────────┐
│ EXECUTIVE      │  │ OPERATIONS     │
│ SUPERVISOR     │  │ SPECIALIST     │
│ ● ACTIVE       │  │ READY          │
└────────────────┘  └────────────────┘

┌────────────────┐  ┌────────────────┐
│ RESEARCHER     │  │ CODER          │
│ LOCKED         │  │ LOCKED         │
└────────────────┘  └────────────────┘
```

---

# 9. Agent Visual States

## Selected

Selected Agent receives:

- identity color
- stronger border
- higher contrast
- active indicator
- stronger visual presence

Example:

```text
SELECTED
████████████
identity color
active frame
```

## Available but Not Selected

Available Agent remains visible but uses mostly neutral UI colors.

Its identity color is suppressed.

This communicates:

> The Agent exists and is usable, but it is not currently active.

## Locked

Locked Agent remains visible but is intentionally muted.

Use:

- low contrast
- lock indicator
- reduced visual detail
- inactive frame
- optional unlock information

It should look unavailable, not broken.

---

# 10. Agent Selection Flow

When the user clicks an available Agent:

```text
CLICK
 ↓
selection animation
 ↓
Agent becomes selected
 ↓
Agent identity color appears
 ↓
AI Core changes
 ↓
conversation context changes
 ↓
Agent becomes active speaking intelligence
 ↓
activity panel updates
```

The interface should make this transition feel physical and deliberate.

The user should feel like they are switching the active intelligence module.

---

# 11. Agent Colors

Each Agent may have a unique identity color.

However:

```text
ACTIVE AGENT
→ full identity color

AVAILABLE AGENT
→ neutralized color

LOCKED AGENT
→ muted/disabled color
```

Color should therefore communicate **state**, not simply decoration.

This also allows the active Agent color to propagate subtly into:

- AI Core
- selected card
- status indicator
- active border
- voice visualization
- relevant controls

---

# 12. User Profile

The User Profile is separate from Agent and Skin profiles.

Initial information:

```text
Name
Image / Avatar
Connected Services
```

Nothing else should be added unless a real product requirement appears.

The User Profile can use the AGITO reference as visual inspiration, but it should not copy the structure directly.

---

# 13. Agent Profile

Agent Profile describes the intelligence itself.

Possible information:

```text
Name
Role
Capabilities
Current State
Availability
Activity
```

Example:

```text
AGENT // 01

EXECUTIVE SUPERVISOR

PRIMARY INTELLIGENCE

STATUS
ONLINE

CAPABILITIES
PLANNING
DELEGATION
DECISION SUPPORT
```

---

# 14. Skin Profile

Skin Profile describes the presentation/personality layer.

It is separate from the Agent.

Possible information:

```text
Skin Name
Voice
Personality
Speaking Style
Visual Appearance
Color
Animation
Humor
```

One Agent can have multiple Skins.

Example:

```text
EXECUTIVE SUPERVISOR
│
├── Skin A
├── Skin B
└── Skin C
```

The final UX for changing Skins will later be decided between:

```text
Settings
OR
Dedicated Skin / Persona page
```

---

# 15. User vs Agent vs Skin

These concepts must never be treated as the same thing.

```text
USER
identity + account + connected services

AGENT
role + capabilities + state + activity

SKIN
voice + personality + speaking style
+ appearance + color + animation + humor
```

They may share visual components but have different information architecture.

---

# 16. Voice Interaction

Poiesis is voice-first, but it also has a traditional chat interface.

The primary voice state machine is:

```text
IDLE
 ↓
LISTENING
 ↓
PROCESSING
 ↓
THINKING
 ↓
SPEAKING
 ↓
IDLE
```

The AI Core should visually communicate each state.

The Skin animation changes with the state.

Example:

```text
IDLE
subtle ambient animation

LISTENING
responsive listening animation

PROCESSING
audio/system processing feedback

THINKING
intelligence/processing animation

SPEAKING
voice-reactive animation

IDLE
return to ambient animation
```

The user should never have to guess whether Poiesis heard them or is still processing.

---

# 17. Conversation

Poiesis supports a traditional chat interface.

The chat remains connected to the active Agent.

Example:

```text
USER
Find three good laptops for development.

EXECUTIVE SUPERVISOR
I'll take care of that.

RESEARCHER
Searching...

RESEARCHER
Research complete.

EXECUTIVE SUPERVISOR
I found three strong options.
```

The UI should expose useful agent handoffs without exposing unnecessary internal chain-of-thought or raw system logs.

---

# 18. Agent Activity

Agent Activity is a first-class UI element.

It should show meaningful system actions.

Example:

```text
ACTIVITY

13:42
EXECUTIVE SUPERVISOR
Delegated research

13:43
RESEARCHER
Searching sources

13:44
RESEARCHER
Results collected

13:44
EXECUTIVE SUPERVISOR
Reviewing results
```

The purpose is:

- transparency
- trust
- understanding what the system is doing
- giving the user control

It should not become a developer console.

---

# 19. Calendar / Tasks / Routines

Calendar is a major navigation section.

It represents time-based work.

Possible hierarchy:

```text
CALENDAR
│
├── Today
├── Upcoming
├── Tasks
└── Routines
```

Frontend controls:

```text
Create
Edit
Complete
Delete
Reschedule
View details
```

Agent-generated task behavior belongs to the backend and will be integrated later.

---

# 20. Memory

Memory is a dedicated major section.

The user should be able to understand:

```text
WHAT POIESIS REMEMBERS
WHY IT REMEMBERS IT
```

Actions:

```text
Edit
Delete
Pin
Forget
```

Potential memory item structure:

```text
MEMORY // 0042

CONTENT
User prefers...

SOURCE
Conversation

REASON
Useful long-term preference

STATUS
PINNED
```

The visual design should make memory feel like an inspectable system resource.

---

# 21. Proactivity

Proactivity is deliberately not finalized.

Backend behavior is still being developed.

The frontend should therefore provide an extensible event/notification architecture without locking in a proactive interaction model.

Future flow:

```text
SYSTEM DETECTS SOMETHING
 ↓
EVENT
 ↓
HUD NOTIFICATION
 ↓
OPTIONAL SOUND
 ↓
USER RESPONSE
```

The exact level of proactive behavior will be designed after the backend behavior exists.

---

# 22. Permissions

Permissions already exist in the backend.

The frontend should consume the backend permission model rather than creating a competing permission system.

Potential UI:

```text
PERMISSIONS

MICROPHONE       ALLOWED
EMAIL            ALLOWED
BROWSER          ALLOWED
FILES            ASK
CODE EXECUTION   ASK
```

Sensitive operations can require confirmation.

Example:

```text
SEND EMAIL?

[ SEND ]
[ EDIT ]
[ CANCEL ]
```

---

# 23. System Status

System Status should be available through Settings and optionally through a compact HUD.

Possible information:

```text
SYSTEM
VOICE
AGENTS
MEMORY
NETWORK
MODEL
```

The Home screen should show only compact health information.

Detailed diagnostics belong in the System Status panel.

---

# 24. Notifications

Initial notification system:

```text
Small HUD notification
+
Sound
```

Notifications should be:

- small
- contextual
- non-blocking
- dismissible

They should visually belong to the Poiesis HUD rather than resemble generic browser toasts.

---

# 25. Desktop Architecture

The Tauri application supports three modes.

## Normal Window

The main experience.

```text
Maximized application
```

Provides:

- navigation
- Command Center
- chat
- AI Core
- Agent Roster
- Activity
- all major sections

## System Tray

Poiesis remains available in the background.

Potential actions:

```text
Open Poiesis
Start listening
Pause
Settings
Quit
```

## Floating Widget

A minimized quick-access presence.

It should contain only essential interaction.

Example:

```text
      ◇
   POIESIS
      ●
```

The widget should visually connect to the main AI Core.

---

# 26. Startup / Activation Architecture

The opening experience is a signature interaction.

```text
OPEN POIESIS
      ↓
DORMANT SCREEN
      ↓
USER PRESSES CENTRAL BUTTON
      ↓
BUTTON ROTATES ~90°
      ↓
CENTRAL STRUCTURE OPENS
      ↓
FRAME REVEALS SYSTEM
      ↓
SYSTEM ACTIVATES
      ↓
EXECUTIVE SUPERVISOR BECOMES ACTIVE
      ↓
ACTIVE SKIN ANIMATION
      ↓
GREETING
      ↓
COMMAND CENTER
```

The greeting should be short and confident.

Initial direction:

> **“Good afternoon. All systems are online. What can I take care of?”**

The final greeting should be generated/adapted by the active Skin rather than permanently hard-coded.

The exact greeting can change based on:

- time
- Skin
- current context
- system state

---

# 27. Main UI State Model

The UI should be driven by real application state.

## System

```text
DORMANT
ACTIVATING
ACTIVE
SLEEPING
ERROR
```

## Agent

```text
LOCKED
AVAILABLE
SELECTED
LISTENING
THINKING
EXECUTING
SPEAKING
ERROR
```

## Voice

```text
IDLE
LISTENING
PROCESSING
SPEAKING
```

## Task

```text
QUEUED
RUNNING
PAUSED
COMPLETED
FAILED
```

The visual layer should reflect actual state instead of inventing state independently.

---

# 28. System Architecture vs Frame System

These are different layers.

## System Architecture

Defines:

- what screens exist
- what information exists
- what actions exist
- what states exist
- how users navigate
- how agents interact
- how voice interacts with the UI
- how backend state reaches the interface

## Frame System

Defines:

- how containers look
- border geometry
- chamfers
- hexagonal structures
- corner details
- SVG frames
- technical decoration

Hierarchy:

```text
POIESIS UI SYSTEM
        │
        ├── SYSTEM ARCHITECTURE
        │      ├── screens
        │      ├── states
        │      ├── navigation
        │      ├── interactions
        │      └── information hierarchy
        │
        └── VISUAL DESIGN SYSTEM
               ├── typography
               ├── colors
               ├── motion
               ├── icons
               └── FRAME SYSTEM
```

We need both.

A beautiful Frame System without System Architecture produces a futuristic-looking collection of boxes.

A strong System Architecture without the Frame System produces a functional but visually generic application.

---

# 29. Frame System

The Frame System should contain reusable primitives:

```text
TechFrame
TechPanel
TechCard
TechButton
TechControl
TechModal
TechDrawer
TechHUD
TechBadge
TechStatus
TechDivider
TechLabel
```

Frame variants:

```text
Hero
Panel
Compact
Profile
Agent
Modal
HUD
```

Use:

```text
CSS clip-path
SVG
CSS pseudo-elements
```

Use SVG for complex frames that need responsive geometry and animation.

Do not use screenshots or large raster images as UI containers.

---

# 30. Component Architecture

Suggested structure:

```text
components/
│
├── core/
│   ├── AICore
│   ├── CoreFrame
│   ├── CoreAnimation
│   └── CoreState
│
├── frames/
│   ├── TechFrame
│   ├── TechPanel
│   ├── TechCard
│   ├── HUDFrame
│   └── ProfileFrame
│
├── agents/
│   ├── AgentRoster
│   ├── AgentCard
│   ├── AgentProfile
│   ├── AgentStatus
│   └── AgentActivity
│
├── voice/
│   ├── VoiceState
│   ├── VoiceVisualizer
│   └── SkinAnimation
│
├── chat/
│   ├── ChatWindow
│   ├── Message
│   └── ConversationHeader
│
├── calendar/
│   ├── CalendarView
│   ├── TaskCard
│   └── RoutineCard
│
├── memory/
│   ├── MemoryList
│   ├── MemoryCard
│   └── MemoryDetails
│
└── system/
    ├── SystemStatus
    ├── NotificationHUD
    └── SystemTray
```

---

# 31. Information Hierarchy

Every screen should answer:

```text
1. Where am I?
2. What is Poiesis doing?
3. Which Agent is active?
4. What needs my attention?
5. What can I do next?
```

The interface should not prioritize decorative technical elements over these questions.

---

# 32. Design Principle

The visual system should feel futuristic because the product is **well-designed**, not because it has excessive neon.

The target is:

```text
Industrial
+
Intelligent
+
Minimal
+
Technical
+
Cinematic
+
Usable
```

Not:

```text
Neon
+
Glitch
+
Random HUD elements
+
Cyberpunk decoration
```

---

# 33. Current Implementation Scope

Build these first:

```text
1. Activation screen
2. Home / Command Center
3. AI Core
4. Skin animation states
5. Traditional Chat
6. Agent Roster
7. Agent selection
8. Agent Activity
9. Calendar
10. Memory
11. Settings
12. System Status
13. System Tray
14. Floating Widget
```

Do not build every future agent or backend-driven feature yet.

The UI architecture should be extensible, but implementation should follow the capabilities that actually exist.

---

# 34. Immediate Design Workflow

The next design work should happen in this order:

```text
01 — INFORMATION ARCHITECTURE
       ↓
02 — SCREEN WIREFRAMES
       ↓
03 — VISUAL FOUNDATION
       ↓
04 — FRAME SYSTEM
       ↓
05 — COMPONENT SYSTEM
       ↓
06 — AI CORE
       ↓
07 — SKIN ANIMATION STATES
       ↓
08 — ACTIVATION EXPERIENCE
       ↓
09 — HOME / COMMAND CENTER
       ↓
10 — AGENT ROSTER + ACTIVITY
       ↓
11 — CALENDAR
       ↓
12 — MEMORY
       ↓
13 — SETTINGS
```

The key rule is:

**Do not start by styling individual pages.**

First define the structure and states, then create the reusable visual system, then build the screens from those primitives.
