# Poiesis Phase 4 — Agent Roster Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Implementation specification for Phase 4

## 1. Phase 4 objective

Implement the **Agent Roster workspace**: the area where users can understand the agents in Poiesis, see which agent is currently selected, and distinguish agents that are available now from agents that are planned or locked.

The roster must reinforce the product's three separate concepts:
- **Agent:** the role, capabilities, availability, and work responsibility.
- **Skin:** the personality, voice, appearance, speaking style, and expressive presentation used by an agent.
- **User Profile:** the user's own identity and connected services.

Do not turn the roster into a Skin gallery or a user-profile page. The Skin can be shown as the selected agent's visual identity, but the agent's role and actual availability remain the primary information.

This phase is a UI and existing-contract integration task. Do not invent agents, backend capabilities, or activation behavior that the repository does not currently support.

## 2. Required inputs and source of truth

Before editing, inspect:
- The current approved Phase 1 visual foundation and implementation.
- The current approved Phase 2 radial navigation and implementation.
- The current approved Phase 3 Expanded Chat implementation.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- `poiesis_phase1_visual_foundation.md`
- `poiesis_phase2_visual_foundation.md`
- `poiesis_phase3_visual_foundation.md`
- Existing `App.tsx`, agent mode state, `/mode` contract, SSE events, Skin state, and any agent-related backend/model files.

The current known backend modes are `manager` and `organizer`, corresponding to the user-facing roles Executive Supervisor and Operations Specialist. Researcher and Coder are planned/locked UI cards only unless the current repository audit proves they have since been implemented. Do not present planned agents as operational.

If earlier phases are incomplete or their component/state contracts differ from this document, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Experience principles

- **Role before decoration:** communicate what an agent does before emphasizing its avatar or Skin.
- **Truthful availability:** distinguish operational agents from planned/locked agents.
- **Clear selection:** one current agent is visibly selected; selecting an available agent uses the existing backend mode contract.
- **Skin is not Agent:** changing the selected agent must not silently imply that the agent's personality/appearance is a separate agent.
- **Consistent design:** reuse Phase 1's graphite surfaces, signal accent, typography, geometric frames, and restrained motion.
- **No fake capability:** do not invent capabilities, task history, usage metrics, online indicators, or unlock dates.
- **Accessible interaction:** cards and controls must be usable by keyboard and assistive technology.

## 4. Workspace layout

### Desktop / expanded layout

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ POIESIS                                        SYSTEM STATUS [Profile] [⚙] │
├────────────────────────────────────────────────────────────────────────────┤
│ AGENT ROSTER                                                               │
│ Select an agent for the work you want Poiesis to focus on.                 │
├──────────────────────────────────────────────┬─────────────────────────────┤
│ AGENT LIST / GRID                            │ SELECTED AGENT               │
│                                              │                              │
│ ┌─────────────────────┐ ┌─────────────────┐  │  [Skin/avatar visual]       │
│ │ Executive Supervisor│ │ Operations      │  │  EXECUTIVE SUPERVISOR       │
│ │ PRIMARY             │ │ Specialist      │  │  Manager / orchestration    │
│ │ Selected            │ │ Available       │  │                              │
│ └─────────────────────┘ └─────────────────┘  │  Purpose                     │
│                                              │  Confirmed capabilities      │
│ ┌─────────────────────┐ ┌─────────────────┐  │  [Selected / Switch]         │
│ │ Researcher          │ │ Coder           │  │                              │
│ │ LOCKED / PLANNED    │ │ LOCKED / PLANNED│  │                              │
│ └─────────────────────┘ └─────────────────┘  │                              │
└──────────────────────────────────────────────┴─────────────────────────────┘
```

- Use a clear page heading and one short explanatory line.
- Main region contains the roster cards.
- A details panel explains the currently selected agent and shows its Skin identity where available.
- On narrow windows, stack the details panel below the roster or use a compact selected-agent summary. Do not squeeze cards until labels become unreadable.
- Preserve the global shell and established navigation from previous phases.
- The roster must be navigable from the Phase 2 radial menu's Agents item.

## 5. Agent card design

Every card should communicate:
1. Agent name / role.
2. Availability state.
3. Whether it is currently selected.
4. A short, verified role summary, where available.

### Operational agents

Known user-facing labels:
- **Executive Supervisor** — backend mode `manager`; primary general coordination and agent management role as supported by existing code.
- **Operations Specialist** — backend mode `organizer`; operations/tasks/routines role only to the extent supported by existing code.

For available cards:
- Use a clear selected treatment (signal accent edge or inset marker), not glow alone.
- Include text such as `SELECTED` or `AVAILABLE` so status is not communicated only by color.
- Selecting a different operational agent must call the existing mode-switching path and update the selected state from the actual result.
- Do not switch the backend agent just by hovering or focusing a card.
- Handle failed mode changes honestly: retain or restore the actual active agent and show a recoverable error.

### Planned / locked agents

- **Researcher** — planned/locked unless confirmed implemented in the current repo.
- **Coder** — planned/locked unless confirmed implemented in the current repo.

For locked cards:
- Use a restrained muted frame and an explicit `PLANNED` or `LOCKED` label.
- Keep text legible; do not reduce opacity so far that it becomes inaccessible.
- Do not add a working select/switch action.
- Do not invent release dates, progress percentages, pricing, or unlock requirements.
- If a future roadmap note is shown, label it as planned rather than available.
- Clicking a locked card may show a short non-interactive explanation only if this can be implemented without implying a feature exists. Otherwise keep the card disabled.

The roster should be data-driven so future agents can be added without rewriting the page, but do not build a speculative plugin marketplace or agent-install system in this phase.

## 6. Selected-agent details panel

Show details only when supported by existing product data:
- Agent name and role.
- Availability state.
- Short purpose description grounded in the actual implementation.
- Confirmed capabilities only.
- Current Skin/avatar identity if the current Skin model exposes it.
- A switch/select action only when another operational agent is available.

Do not display invented telemetry such as “97% efficiency,” tasks completed, uptime, response speed, agent health, or live workload.

Do not conflate:
- Agent's internal mode (`manager` / `organizer`).
- User-facing role name.
- Skin name/personality.
- User profile.

If the selected Agent has a Skin assigned, show it as “Current Skin” or an equivalent secondary label. If no assignment exists, use a neutral avatar/placeholder consistent with the design system; do not fabricate a Skin.

## 7. Switching behavior and backend integration

1. Read the current agent from the existing application/backend state.
2. Mark the corresponding operational card as selected.
3. When the user selects another available agent, use the existing `/mode` API and its confirmed request contract.
4. Reflect success only after the actual operation succeeds or authoritative state confirms the change.
5. If the switch fails, keep the actual current agent selected and show a concise error.
6. Avoid duplicate mode-switch requests while one is pending.
7. Preserve the current chat/session state where the existing app supports it.
8. Do not automatically change the Skin unless existing code explicitly couples a Skin to an Agent and that behavior is documented.

The current known mode names are `manager` and `organizer`; inspect the real code before using them. Do not send `researcher` or `coder` to `/mode` unless the backend explicitly supports them.

## 8. Visual language

Reuse the established Phase 1 design tokens:
- Void / near-black base.
- Graphite and steel panel surfaces.
- Fine muted frame borders.
- Signal yellow for current selection and primary actions.
- Kairo cyan only as a specific agent identity accent if that rule is already implemented—not as a competing global accent.
- Space Grotesk display, Inter body/UI, JetBrains Mono for technical labels, if already available.
- Angular / chamfered primary panel frames and restrained mechanical details.
- Small, purposeful status markers; no decorative data readouts.

Card hierarchy:
- Selected operational card: clear accent edge, stronger title, explicit `SELECTED`.
- Other operational card: normal contrast, explicit `AVAILABLE`.
- Planned card: muted but readable, explicit `PLANNED` / `LOCKED`.
- Hover/focus: subtle frame or surface change, distinct from selection.

Avoid:
- Large glowing rings around every card.
- Random hexadecimal readouts, fake CPU values, fake activity graphs.
- Making the whole roster look disabled just because some agents are planned.
- Treating an avatar as the entire agent identity.

## 9. Motion and interaction

Use existing motion tokens where possible. Suggested starting points:
- Card hover/focus: 100–160 ms.
- Selection confirmation: 140–220 ms.
- Details panel content change: 120–200 ms.
- Respect reduced-motion preferences.
- Keep all actions responsive; do not block selection until decorative animations finish.

Interaction rules:
- Cards are buttons only when actionable.
- Disabled/locked cards expose disabled state to assistive technology.
- Keyboard focus is visible and not dependent on color alone.
- Do not put nested buttons inside a card button.
- Switching agents must not automatically start microphone capture or change voice state.
- Roster navigation must remain separate from voice state.

## 10. Component boundaries

Adapt to the current architecture; reuse existing components and stores where available.

Suggested responsibilities:
- `AgentRosterPage`: workspace layout and roster/detail composition.
- `AgentCard`: agent identity, availability, selected state, and selection action.
- `AgentDetailsPanel`: selected agent's verified role/capabilities and optional current Skin.
- `AgentRosterModel` or typed configuration: separates known operational agents from planned agents.
- Existing agent service/state: authoritative current mode and mode-switch operation.
- Existing navigation state: route/panel visibility.

Keep the roster's agent definitions typed. Avoid duplicate sources of truth for the selected agent. Do not introduce a new router, global store, or backend abstraction unless the current implementation demonstrably requires it.

## 11. Implementation boundaries — do not do these in Phase 4

Do not:
- Implement new agents or claim Researcher/Coder are operational without backend support.
- Implement Skin editor, Skin marketplace, or per-agent Skin assignment flows.
- Implement User Profile or connected-services management.
- Implement Calendar, Memory workspace, activation sequence, or new chat features.
- Add agent creation, installation, unlock purchase, or subscription flows.
- Add new backend endpoints or change `/mode` semantics.
- Invent agent analytics, metrics, activity, capabilities, or roadmap dates.
- Redesign the global palette, Home, radial navigation, or Chat.
- Rewrite the voice pipeline or agent orchestration.
- Add dependencies without explaining the need and receiving approval.

If the existing backend cannot support a requested card action, present the limitation honestly and leave the feature unavailable.

## 12. Acceptance checklist

- [ ] Agents workspace opens from the existing navigation / radial Agents item.
- [ ] Executive Supervisor and Operations Specialist map to actual backend modes.
- [ ] Current agent selection reflects real application/backend state.
- [ ] Selecting an available agent uses the existing `/mode` path.
- [ ] Failed mode switching does not falsely show success.
- [ ] Researcher and Coder are visibly planned/locked unless verified implemented.
- [ ] Locked cards cannot trigger unsupported backend calls.
- [ ] Selected-agent details contain only verified information.
- [ ] Agent and Skin identities are visually and semantically distinct.
- [ ] Roster works at the default 420 × 640 window and expanded desktop size.
- [ ] Keyboard, focus, disabled states, and reduced motion are handled.
- [ ] Switching agents does not start/stop voice capture by itself.
- [ ] Existing tests/type checks/lint/build pass, or failures are reported.
- [ ] No later-phase workspace or backend feature was implemented.

## 13. Required coding-AI report

After implementation, ask the coding AI to report:
1. Files changed and component boundaries.
2. How it determines the authoritative current agent.
3. The exact `/mode` contract it used and how failures are handled.
4. Which agents are operational versus planned in the actual repository.
5. How the Skin is represented separately from the Agent.
6. Behavior at 420 × 640 and expanded desktop size.
7. Tests, type checks, lint, and build results.
8. Any missing backend capability or unresolved question.
9. Confirmation that it stopped after Phase 4.

## 14. Ready-to-copy implementation prompt

> Implement **Poiesis Phase 4 — Agent Roster Visual Foundation** using `poiesis_phase4_visual_foundation.md`.
>
> Before editing, inspect the approved Phase 1, Phase 2, and Phase 3 implementations and read the design system, UI architecture, wireframes, and all earlier phase foundation documents.
>
> Build the Agent Roster workspace only. Preserve the established visual system and navigation. The roster must clearly distinguish the Agent role from its Skin/personality and from the user's Profile.
>
> Inspect the actual backend and current frontend state. The known operational modes are `manager` (Executive Supervisor) and `organizer` (Operations Specialist). Verify that against the current repository. Researcher and Coder must remain planned/locked cards unless their implementations are confirmed. Never send unsupported mode names to the backend.
>
> Use the existing `/mode` contract for switching agents. Reflect the new selection only after success or authoritative state confirmation; handle errors without lying about the active agent. Do not couple agent switching to voice activation or Skin changes unless the existing implementation explicitly does so.
>
> Reuse existing design tokens, icons, components, API/state patterns, and navigation. Do not install dependencies without explaining the need and receiving approval. Do not add agents, new endpoints, analytics, unlock flows, Skin editing, Profile, Calendar, Memory, or activation behavior.
>
> Run relevant tests, type checks, lint, and build. Report changed files, authoritative state handling, actual agent availability, mode-switch behavior, responsive behavior at 420 × 640 and expanded desktop, and any gaps. Stop after Phase 4 and wait for review.
