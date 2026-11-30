# Poiesis — Visual Design System & UI Architecture

**Document type:** Living design specification  
**Status:** Foundation / ready for design-system implementation  
**Product:** Poiesis desktop application and website  
**Primary goal:** Establish a distinctive futuristic interface that is usable, coherent, reusable, and connected to real application state.

---

## 0. Core Direction

Poiesis should feel like a **personal intelligence operating environment**, not a normal chatbot with a sci-fi skin.

The design language combines:
- futuristic industrial interfaces
- technical identity cards and dossiers
- aerospace / automotive instrumentation
- restrained cybernetic visuals
- high-contrast typography
- engineered frames and layered panels
- deliberate motion that communicates system state

The visual system must support the product, not overpower it.

**Design principle:** futuristic through precision, hierarchy, and behavior — not through excessive neon.

### Avoid
- neon borders on every element
- generic rounded SaaS cards everywhere
- random grids and fake data
- constant glow, spinning, and particle effects
- using a single raster image as the UI
- treating every agent, screen, or card as equally important

---

# 1. Reference Interpretation

## Reference 1 — Dormant shell and activation interaction

The first image shows a dark rounded enclosure, a thin border, an irregular central seam, and a circular control at the center.

### Poiesis use
This is the starting point for the **activation experience**:
1. App opens in a dormant full-screen state.
2. A central control is visible.
3. The user activates it.
4. The control rotates about 90 degrees.
5. The center seam responds and appears to unlock.
6. The two halves separate or the frame opens.
7. The main application is revealed.
8. The system transitions to its active state.

The opening should feel like opening a precise machine, not loading a website.

Keep the total sequence around 0.8–1.2 seconds as an initial target. Make it skippable or suppress repeated full animations after the first launch. Respect reduced-motion preferences.

## Reference 2 — AGITO identity cards and roster layout

**Correction:** Reference 2 is primarily a **user-profile / identity-card reference**, not a skin-profile reference.

Useful visual characteristics:
- modular identity cards
- strong name and role hierarchy
- technical labels and compact metadata
- profile image treated as an object in the system
- barcode / QR-like visual identifiers
- textured surfaces
- restrained accent colors
- a large blank region to the right of the cards

### Poiesis use
Borrow the design language for:
- the **User Profile**
- the **Skin / Persona Profile**, adapted to AI identity rather than copied directly
- the **Agent Profile**
- the **Agent Roster**, using the large blank region as inspiration

The large blank area on the right is particularly useful as a dedicated roster where the user can see available, selected, and locked agents.

## Reference 3 — Futuristic typography and brand system

Use its:
- geometric display typography
- technical labels
- asymmetrical framing
- strong monochrome contrast
- line decorations and geometric shapes

Use distinctive display type for major headings and agent names, but readable UI type for body copy.

## Reference 4 — Cyberpunk frame library

Use it as a reference for:
- clipped and stepped corners
- nested borders
- corner brackets
- segmented lines
- frame variants
- compact technical markers
- modular panels

Do not reproduce every decorative detail. Build a Poiesis-specific system inspired by these principles.

---

# 2. System Design vs Frame System

These are related but **not the same thing**.

## System Design

Defines how the product is organized and behaves:
- which screens exist
- what information each screen contains
- what can be selected
- how users navigate
- how agents, skins, voice, tasks, and memory relate
- what states exist
- what actions are possible
- how the UI communicates feedback

## Frame System

Defines the visual containers used to present that product:
- chamfered panels
- complex SVG frames
- profile frames
- cards
- modal frames
- borders and corner marks

### Relationship

```text
POIESIS PRODUCT / SYSTEM DESIGN
  ├── Navigation and screen architecture
  ├── Information hierarchy
  ├── User flows and interactions
  ├── Application and agent states
  ├── Agent / skin / voice relationships
  └── Feedback and error handling
            ↓ uses
POIESIS DESIGN SYSTEM
  ├── Visual tokens
  ├── Shape language
  ├── Frame system
  ├── Component system
  ├── Motion system
  └── Patterns and assets
```

A good frame system cannot rescue a confusing product architecture. We need both.

---

# 3. Product Surfaces

Poiesis has at least two connected surfaces.

## Website

Purpose: explain the product and convert interested visitors into users.

Use:
- cinematic hero section
- large display typography
- custom hero frame
- real product previews
- feature sections
- agent / persona introduction
- documentation and changelog
- download or sign-up action

## Desktop application

Purpose: help the user operate Poiesis.

Use:
- activation shell
- command center
- agent roster
- selected-agent workspace
- voice presence
- tasks and activity
- memory
- settings and user profile

The website and desktop app should share tokens, typography, and frame components where appropriate, but they should not have identical layouts.

---

# 4. Visual Foundation

## Initial color tokens

These are starting values to test, not final brand decisions.

```css
:root {
  --p-void: #080909;
  --p-surface-1: #101112;
  --p-surface-2: #17191a;
  --p-surface-3: #202223;

  --p-text-primary: #e8e8e5;
  --p-text-secondary: #a1a4a4;
  --p-text-muted: #686d6e;

  --p-signal: #f2f000;
  --p-signal-dim: #777700;

  --p-warning: #ffb000;
  --p-error: #ff453a;
  --p-success: #b8f000;

  --p-border-subtle: #343839;
  --p-border-strong: #777c7d;
}
```

### Accent rule
The primary accent should communicate state and importance. Use it for active selections, focus, important actions, voice activity, and system status — not for every border.

## Agent colors

Agents may have distinct identity colors, but the interface must remain coherent.

- Selected agent: its identity color is clearly visible.
- Available but unselected agent: neutralized / low-saturation treatment.
- Locked agent: muted and visibly locked.
- Global system UI: uses the core Poiesis palette.

An agent color is not just decoration. Where appropriate, it should connect to selected-agent state, profile visuals, voice presence, and contextual UI. It must not recolor the entire application indiscriminately.

## Typography

Use three roles:

1. **Display:** futuristic / geometric / condensed. Candidates: Teko, Rajdhani, Oxanium, Space Grotesk.
2. **UI:** highly readable. Candidates: Inter, Geist, IBM Plex Sans.
3. **Technical:** monospace. Candidates: IBM Plex Mono, JetBrains Mono, Geist Mono.

Do not use a futuristic display font for paragraphs, forms, or long descriptions.

## Shape language

Use a deliberate mix of:
- rounded outer enclosures
- chamfered rectangles
- stepped corners
- angular internal cuts
- circular control nodes
- thin technical lines

**Do not make everything hexagonal.** The contrast between a rounded outer shell and angular internal frames is a defining opportunity.

---

# 5. Frame System

The Frame System is a reusable visual infrastructure, not a collection of one-off designs.

## Core frame components

```text
TechFrame
TechPanel
TechCard
TechButton
TechControl
TechModal
TechDrawer
TechHUD
ProfileFrame
AgentFrame
TechBadge
TechStatus
TechDivider
TechLabel
```

Each component can have variants, for example:

```tsx
<TechFrame variant="hero" />
<TechFrame variant="panel" />
<TechFrame variant="compact" />
<TechFrame variant="profile" />
<TechFrame variant="roster" />
```

## Choosing the implementation technique

### CSS `clip-path`
Use for simple chamfered cards, buttons, and panels. It clips the element to a shape; it does not automatically create a matching outlined border. See the [MDN `clip-path` reference](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/clip-path).

### SVG
Use for complex or important frames:
- activation shell
- large hero frame
- stepped / asymmetric borders
- nested outlines
- precise decorative marks
- opening animations

SVG is scalable and gives direct control over path geometry. See [MDN SVG `clipPath`](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/clipPath).

### CSS pseudo-elements
Use for small corner brackets, status marks, short bars, and secondary lines.

## Layer model

```text
FRAME
├── outer border
├── inner border
├── corner geometry
├── decorative marks
├── state indicators
├── content surface
└── interactive content
```

Keep frame geometry separate from content. Avoid flattening the UI into a background image.

---

# 6. Background and Texture

Layer backgrounds subtly:

1. near-black base
2. optional low-opacity grain
3. very faint grid or technical pattern
4. rare localized glow
5. content panels above it

Possible reusable patterns:
- micro dots
- technical grid
- diagonal lines
- circuit-like geometry
- data lines
- subtle noise

Patterns should be low contrast and used selectively. Decorative texture must not reduce text readability.

---

# 7. User Profile, Skin Profile, and Agent Profile

These are three distinct concepts. They can share visual components, but not the same information architecture.

## User Profile

Purpose: represent the human account and their preferences.

Potential contents:
- profile image / identifier
- name and account details
- preferences
- connected services
- permissions
- personalization settings
- subscription / local configuration, if applicable

Visual direction: use the AGITO identity-card reference as inspiration.

## Skin / Persona Profile

Purpose: configure how the selected AI persona presents itself and communicates.

Potential contents:
- skin / persona name
- visual identity
- voice identity
- speaking style and tone
- behavior rules
- interaction preferences
- persona-specific settings
- preview / test interaction

A skin can influence presentation and interaction style, but must not silently override system safety, tool permissions, or agent responsibilities.

## Agent Profile

Purpose: explain what an agent is responsible for and what it can do.

Potential contents:
- agent name and role
- capabilities
- current state
- assigned work
- permissions / tools
- availability
- activity summary
- linked skin/persona, if applicable

### Summary

```text
USER PROFILE
human identity + account + preferences

SKIN / PERSONA PROFILE
AI presentation + voice + interaction style

AGENT PROFILE
responsibility + capabilities + runtime state
```

---

# 8. Agent Roster and Selection

Inspired by the large blank area beside the identity cards in Reference 2, create a dedicated **Agent Roster**.

The roster should make the agent ecosystem visible without overwhelming the main workspace.

## Required states

```text
SELECTED
AVAILABLE
LOCKED
```

Runtime states such as `THINKING`, `EXECUTING`, `SPEAKING`, or `ERROR` are separate from selection/availability. Do not combine all these concepts into one status field.

## Selected

When the user selects an available agent:
- the card becomes visually dominant
- its identity color appears
- the border and selected marker become stronger
- the main workspace updates to show that agent
- voice/persona presentation updates if the product configuration calls for it
- selection is reflected in actual application state, not just CSS

## Available but unselected

- remains readable
- uses neutral or subdued color
- does not compete with the selected agent
- shows its role and availability

## Locked

- remains visible as a preview of the agent ecosystem
- uses low contrast
- shows a clear lock state
- explains the unlock requirement when appropriate
- cannot be selected as an active agent until unlocked

Do not make locked agents look like broken UI.

## Illustrative roster

```text
AGENT ROSTER

┌──────────────────┐  ┌──────────────────┐
│ MANAGER          │  │ ORGANIZER        │
│ PRIMARY          │  │ AVAILABLE        │
│ ● SELECTED       │  │                  │
└──────────────────┘  └──────────────────┘

┌──────────────────┐  ┌──────────────────┐
│ RESEARCHER       │  │ CODER            │
│ AVAILABLE        │  │ LOCKED           │
└──────────────────┘  └──────────────────┘
```

Agent names and locked states in this example are placeholders; the actual roster must match the implemented product and roadmap.

### Important model distinction

- **Selected:** which agent the user has chosen to work with.
- **Available / locked:** whether the user can use that agent.
- **Runtime state:** what the agent is doing right now.

These dimensions must remain separate in both the data model and UI.

---

# 9. Activation Experience

## State A — Dormant

- full-screen shell
- central circular / mechanical control
- central irregular seam
- minimal system label
- no dashboard clutter

## State B — Triggered

On activation:
- control rotates approximately 90 degrees
- seam reacts
- frame segments illuminate or move
- two halves appear to unlock

## State C — Opening

- frame separates or expands
- main interface is revealed through a controlled transition
- content enters in a deliberate order

## State D — Active

- command center is visible
- system status is accurate
- agent roster is available
- voice state is clear

### Motion rules

Initial targets:
- micro-interactions: 100–200 ms
- normal panel changes: 200–400 ms
- major transitions: 400–800 ms
- opening sequence: approximately 0.8–1.2 seconds

Test on actual hardware. Keep it responsive, avoid unnecessary delays, and respect reduced-motion settings. Provide a way to skip or minimize repeated startup choreography.

---

# 10. Main Application System Architecture

The app should be a command environment, not a conventional dashboard with sci-fi borders.

## Proposed primary areas

```text
APPLICATION
├── Activation
├── Command Center
├── Agent Roster
├── Agent Workspace / Profile
├── Tasks and Routines
├── Memory
├── Activity / History
├── Research
├── Browser / Email tools, where implemented
├── Coding workspace, where implemented
├── User Profile
├── Skin / Persona settings
└── System Settings
```

These are candidate areas, not a promise that every module is already implemented. Navigation must reflect actual feature availability and roadmap status.

## Command Center

The default active screen should prioritize:
- current selected agent
- voice state
- current task or conversation
- actions requiring attention
- recent activity
- relevant reminders or operations
- a clear input / interaction affordance

Do not fill the screen with decorative metrics or fake percentages.

## Agent workspace

When an agent is selected, show:
- identity and role
- current task / conversation
- runtime state
- available actions
- relevant output or work area
- permission or tool status when useful

The workspace should update based on the selected agent's real capabilities.

---

# 11. Voice Presence System

Voice is a primary interaction mode and deserves a clear visual state model.

## States

```text
IDLE
LISTENING
PROCESSING
THINKING
SPEAKING
ERROR
```

The system should clearly distinguish listening from thinking and speaking.

Possible visual behaviors:
- IDLE: still core, low-intensity status
- LISTENING: active ring or waveform
- PROCESSING: short signal / progress animation
- THINKING: restrained moving segments
- SPEAKING: waveform or response indicator
- ERROR: clear warning state and actionable feedback

The animation must be driven by the actual voice pipeline state. Do not display “listening” if the microphone is not active.

---

# 12. System State Model

Keep product state explicit and separate.

## Application state

```text
DORMANT
ACTIVATING
ACTIVE
SLEEPING
ERROR
```

## Agent availability / selection

```text
LOCKED
AVAILABLE
SELECTED
```

## Agent runtime state

```text
IDLE
LISTENING
THINKING
EXECUTING
SPEAKING
ERROR
```

## Task state

```text
QUEUED
RUNNING
PAUSED
COMPLETED
FAILED
```

Not every state applies to every agent or module. Define valid transitions and show only states that the implementation can reliably report.

The frontend must reflect real application/backend state. Do not create a purely decorative state machine that disagrees with the system.

---

# 13. Information Hierarchy

Use three visual levels.

## Level 1 — Structural
Large frames for:
- main workspace
- command center
- agent profile
- activation shell

## Level 2 — Functional
Medium panels for:
- task cards
- agent cards
- activity
- memory items
- controls

## Level 3 — Metadata
Compact labels for:
- timestamps
- system identifiers
- secondary status
- technical information

Every screen should answer:
1. Where am I?
2. What is selected?
3. What is the system doing?
4. What needs my attention?
5. What can I do next?

If a decorative element makes these answers harder to find, remove it.

---

# 14. Component System

Suggested React component groups:

```text
components/
├── foundation/
│   ├── TechFrame.tsx
│   ├── TechPanel.tsx
│   ├── TechCard.tsx
│   ├── TechButton.tsx
│   ├── TechLabel.tsx
│   ├── TechBadge.tsx
│   ├── TechDivider.tsx
│   └── StatusIndicator.tsx
│
├── frames/
│   ├── ActivationFrame.tsx
│   ├── HeroFrame.tsx
│   ├── ProfileFrame.tsx
│   ├── AgentFrame.tsx
│   └── ModalFrame.tsx
│
├── hud/
│   ├── HUDGrid.tsx
│   ├── Crosshair.tsx
│   ├── TechnicalMarks.tsx
│   └── SystemStatus.tsx
│
├── activation/
│   ├── ActivationShell.tsx
│   ├── ActivationControl.tsx
│   └── OpeningTransition.tsx
│
├── agents/
│   ├── AgentRoster.tsx
│   ├── AgentCard.tsx
│   ├── AgentProfile.tsx
│   └── AgentState.tsx
│
├── personas/
│   ├── SkinProfile.tsx
│   ├── VoiceIdentity.tsx
│   └── PersonaPreview.tsx
│
├── user-profile/
│   └── UserProfile.tsx
│
└── voice/
    ├── VoiceCore.tsx
    ├── VoiceWaveform.tsx
    └── VoiceState.tsx
```

Treat this as a suggested structure. Adapt it to the existing repository rather than creating duplicate components or reorganizing the entire codebase unnecessarily.

---

# 15. Motion and Interaction System

Motion should explain system behavior.

Use:
- selected-card activation
- segmented frame reveal
- controlled button rotation
- subtle status pulse
- voice-reactive visualization
- small transitions between workspaces

Avoid:
- perpetual spinning
- aggressive screen shakes
- glow on every hover
- long animations for routine actions
- motion that obscures state or delays the user's work

Every interactive component needs:
- hover state where applicable
- focus state
- active / pressed state
- disabled state
- loading state if applicable
- keyboard support
- reduced-motion behavior where relevant

---

# 16. Technical Decoration

Build decorative primitives once:
- crosshair
- short signal line
- vertical scale
- corner mark
- numbered section marker
- system status
- micro-label
- barcode-like identifier

Example labels:

```text
SYS / 001
AGENT / MANAGER
VOICE / LISTENING
MEMORY / SYNC
STATUS / ONLINE
```

Only use identifiers when they add orientation or style. Avoid meaningless fake telemetry.

---

# 17. Accessibility and Practicality

The interface must remain usable despite its aesthetic.

Requirements:
- readable contrast
- text remains selectable
- keyboard navigation works
- focus is visible
- screen-reader labels exist for icon-only controls
- color is not the only signal for selected / locked / error states
- animation can be reduced
- important controls remain discoverable
- mobile and smaller windows receive simplified frames

A locked agent needs a lock icon or label as well as muted color. A selected agent needs a marker or label as well as its accent color.

---

# 18. Website and Desktop Responsive Rules

## Desktop
- full frame decoration
- spacious asymmetric layout
- roster and workspace can sit side-by-side
- detailed status information when useful

## Tablet / smaller window
- fewer decorative marks
- simplified frames
- collapsible roster or navigation
- stack panels where needed

## Mobile website
- stack content
- prioritize headline and main CTA
- use simplified borders
- avoid desktop HUD layouts squeezed into a narrow viewport

Do not assume the desktop application should be used on mobile unless that is an explicit product requirement.

---

# 19. Recommended Stack

For the web and desktop UI, if consistent with the existing repository:

```text
Next.js / React
TypeScript
Tailwind CSS
shadcn/ui for functional primitives
Lucide for icons
SVG for custom frames
Motion / Framer Motion for transitions
Tauri for desktop packaging, if already selected
```

Use CSS and SVG for most visual effects. Use a 3D library only if a genuine 3D interaction improves the experience.

Do not replace working infrastructure just to follow this list. Integrate the design system into the current project.

---

# 20. Design-System Playground

Create a development-only route such as:

```text
/design-system
```

It should display the system's components and states in one place.

## Frame gallery
- rounded outer shell
- simple chamfer
- stepped frame
- nested SVG frame
- profile frame
- agent roster frame
- compact panel

## Component gallery
- primary / secondary / danger buttons
- labels
- badges
- status indicators
- tabs and inputs
- empty / loading / error states

## Agent gallery
- selected
- available
- locked
- thinking
- executing
- speaking
- error

## Motion gallery
- activation
- selection
- panel reveal
- voice state changes

This route is the visual test bench. Avoid building every production screen before the primitives are stable.

---

# 21. Implementation Plan

## Phase 1 — Audit and system map
1. Inspect the current repository and existing setup.
2. Identify the current wizard flow and what happens after setup.
3. Map implemented features, planned features, and missing features.
4. Confirm the desktop shell and routing approach.
5. Avoid redesigning backend architecture unless required.

**Deliverable:** current-state map and UI screen/state map.

## Phase 2 — Visual foundation
1. Define color and typography tokens.
2. Define spacing and border tokens.
3. Establish icon and texture rules.
4. Decide the shape grammar.
5. Create the initial theme.

**Deliverable:** tokens and visual foundations.

## Phase 3 — Frame system
1. Implement simple CSS frames.
2. Implement SVG frames for complex shapes.
3. Add frame variants and content slots.
4. Test resizing and clipping.
5. Confirm the border treatment works with real content.

**Deliverable:** reusable frame primitives.

## Phase 4 — Design-system playground
Build the gallery for frames, controls, states, and motion.

**Deliverable:** a place to evaluate the design consistently.

## Phase 5 — Activation
Implement dormant → activating → opening → active.
Connect the transition to actual app lifecycle and avoid showing a false “online” status.

**Deliverable:** working activation interaction.

## Phase 6 — Command Center and Agent Roster
Build one complete real screen with:
- selected agent
- neutral available agents
- muted locked agents
- workspace content
- actual runtime states

**Deliverable:** one coherent core application screen.

## Phase 7 — User profile and persona profile
Build them as distinct flows with shared visual components.

**Deliverable:** user settings and persona customization.

## Phase 8 — Voice presence
Connect the visualization to real voice-pipeline events.

**Deliverable:** accurate idle/listening/processing/thinking/speaking/error states.

## Phase 9 — Expand by product priority
Only then expand into tasks, routines, memory, research, browser, email, coding, and settings according to the real product roadmap.

---

# 22. Acceptance Checklist

## Visual
- [ ] Consistent typography hierarchy
- [ ] Controlled accent usage
- [ ] Consistent frame geometry
- [ ] Adequate negative space
- [ ] No unnecessary decorative noise
- [ ] Selected, available, and locked states are distinct

## Product behavior
- [ ] Activation reflects actual application lifecycle
- [ ] Agent selection updates real application state
- [ ] User profile, skin profile, and agent profile are distinct
- [ ] Voice indicators reflect real pipeline state
- [ ] Unavailable features are not presented as working features
- [ ] Errors have useful explanations and recovery actions

## Engineering
- [ ] Frames are responsive
- [ ] SVG remains scalable
- [ ] No UI flattened into giant images
- [ ] Components are reusable
- [ ] Tokens are centralized
- [ ] Motion is performant
- [ ] Keyboard focus and reduced-motion behavior are supported

## Product quality
- [ ] The user can tell where they are
- [ ] The user can tell which agent is selected
- [ ] The user can tell what the system is doing
- [ ] The next action is clear
- [ ] Decoration never hides important information

---

# 23. Decisions Still to Lock

These should be decided through a small design review rather than guessed during implementation:

1. **Accent color:** keep signal yellow or choose a different core Poiesis color?
2. **Outer shell:** rounded enclosure with central seam, or a more angular enclosure?
3. **Agent roster:** fixed right-side panel, expandable drawer, or dedicated screen?
4. **Agent identity color:** one color per agent, or one primary accent with restrained secondary identifiers?
5. **Activation behavior:** play the full sequence only on first launch, or every time the app is activated?
6. **Core workspace:** should the default view center on the system core, current conversation, or current task?

Suggested starting decisions:
- retain the rounded outer shell and angular inner frames
- make the roster a persistent panel on wide screens and a drawer on narrow screens
- give agents distinct identity colors but neutralize unselected cards
- keep activation cinematic once, then make repeat access fast
- let the command center adapt to the user's current task rather than forcing a decorative center object into every screen

---

# 24. Final Principle

Poiesis should feel like a coherent personal intelligence environment.

- **System Design** decides what the product is and how it behaves.
- **Visual Foundation** defines its color, typography, spacing, and contrast.
- **Frame System** gives the interface its engineered physical language.
- **Agent Identity System** makes agent selection meaningful.
- **Voice Presence System** makes system state perceptible.
- **Motion System** makes transitions feel intentional.
- **Information Hierarchy** keeps the product usable.

The result should be distinctive, restrained, technically feasible, and practical enough to use every day.
