# Poiesis Phase 2 — Radial Navigation Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Proposed interaction and visual specification for Phase 2

## 1. Phase 2 objective

Build the **true radial navigation** around the existing AI Core, using the Phase 1 visual tokens and Home composition as the foundation.

The Core is the navigation trigger. When opened, four destinations orbit it:
- Chat
- Agents
- Memory
- Calendar

Profile and Settings remain outside the radial menu in the persistent shell.

This phase should not redesign Home, implement full Agent Roster/Calendar/Memory workspaces, build the activation sequence, or rewrite backend logic. It implements the radial navigation component and the minimum navigation-state integration required to select destinations.

## 2. Required inputs and source of truth

Before coding, inspect:
- Current Phase 1 implementation and any review changes.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- `poiesis_phase1_visual_foundation.md`
- Existing navigation state, `AICore`, SSE/voice state, Tauri window behavior, and available workspace views.

The current repository and backend remain authoritative. Reuse Phase 1 tokens; do not create a competing color, typography, or motion system. Do not invent APIs or pretend missing workspaces are implemented.

If Phase 1 is not complete or its state model differs from this specification, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Visual direction

The radial menu should feel like a **mechanical orbital control system**:
- Circular/orbital geometry around a stable central Core.
- Four clearly identifiable destination nodes.
- Thin technical lines, restrained signal-yellow active states, dark graphite surfaces.
- Angular/chamfered details that match the existing Poiesis frame language.
- Minimal glow; brighter effects only on focus, hover, selection, or active state.
- The Skin remains visible in the central composition where the Home layout allows it.
- Avoid a generic circular dropdown, a flat row of tabs, or a large decorative wheel that consumes the whole screen.

The radial menu should read clearly at the actual Tauri window sizes. Audit notes the default window is 420 × 640 and can also run in full/capsule modes. The design must work at the supported Home dimensions; do not assume a full-screen viewport.

## 4. Menu geometry

### Initial destination arrangement

Use four destinations around the Core. A sensible first prototype is:
- **Chat:** top
- **Agents:** right
- **Memory:** bottom
- **Calendar:** left

This is a starting arrangement, not a permanent requirement if testing reveals a better layout.

```text
                      ┌─────────┐
                      │  CHAT   │
                      └────┬────┘
                           │
         ┌─────────┐   ┌───┴───┐   ┌─────────┐
         │CALENDAR ├───┤  CORE ├───┤ AGENTS  │
         └─────────┘   │ + SKIN│   └─────────┘
                       └───┬───┘
                           │
                      ┌────┴────┐
                      │ MEMORY  │
                      └─────────┘
```

The actual implementation should use orbital positioning, not a rectangular grid. Nodes can be circular, clipped-corner, or compact polygonal controls, provided their hit targets and labels remain clear.

### Layout constraints
- Core remains centered relative to the radial group, not necessarily the entire window if the Home layout is asymmetrical.
- Orbit radius and node size must adapt to available space.
- Avoid clipping nodes at the window edges.
- The menu should remain visually balanced in the default 420 × 640 window and expanded desktop mode.
- If four full labels do not fit at the smallest supported size, reduce decorative padding or use compact labels with accessible names; do not shrink text to illegibility.
- Keep Profile and Settings outside the wheel.

## 5. Destination node design

Each node includes:
- A recognizable icon.
- A short visible label.
- A hover/focus state.
- A selected/pressed response.
- An accessible name.
- A clear keyboard focus ring.

Use the project's installed icon package (audit reports Lucide React) rather than introducing another icon library.

Suggested icons:
- Chat: message-square / messages-square
- Agents: users / bot
- Memory: brain / database
- Calendar: calendar-days

Use icons only when they clarify the destination. Labels should remain visible in the expanded menu.

### Visual states

**Closed**
- Radial nodes are not visible or focusable.
- Core remains visibly interactive.
- Do not show ghost nodes that look like clickable controls.

**Opening**
- Core frame may rotate, separate, or unfold.
- Destination nodes emerge from the orbit with a subtle stagger.
- Do not delay selection until the full animation completes.

**Open**
- All four nodes are visible and reachable.
- Core remains in the center.
- The selected/hovered/focused destination uses the global signal accent.
- Other nodes remain neutral but legible.

**Hover / focus**
- Border/indicator becomes brighter.
- Small scale/opacity shift is allowed.
- Keyboard focus must be visible independently of hover.

**Selected**
- Brief signal accent on the chosen node.
- Route/panel transition begins immediately after selection.
- Do not leave a permanent selected color on the wrong destination when returning to Home.

**Closing**
- Nodes retract/fade toward the Core.
- Core returns to its closed state.
- Closing must not alter the voice state.

**Reduced motion**
- Use fade and small positional change, or an immediate state switch.
- Avoid full rotation/scale animations when reduced motion is requested.

## 6. Motion specification

Initial timings to test:
- Core trigger feedback: 120–180 ms.
- Menu opening/closing: 180–280 ms.
- Node stagger: 20–45 ms between nodes.
- Selected destination feedback: 100–180 ms.

These are starting values; use existing motion tokens if Phase 1 defined them.

Motion principles:
- Mechanical but restrained, not theatrical.
- No continuous rotation while the menu is open.
- No animation should block pointer/keyboard input.
- Do not trigger voice listening or change voice state when opening the menu.
- If Core visuals reflect voice activity, navigation opening should be an independent visual layer.
- Honor `prefers-reduced-motion`.

## 7. Interaction contract

### Pointer
- Click Core → toggle radial menu.
- Click one destination → invoke navigation callback and close the radial menu.
- Click Core again → close the menu.
- Click outside → close the menu unless another modal/interaction makes that inappropriate.
- Avoid accidental destination selection during the opening animation.

### Keyboard
- Core trigger is a semantic button.
- Enter/Space opens the menu.
- On open, move focus to the first destination or retain focus on the Core with clear, documented arrow-key navigation. Choose one model and implement it consistently.
- Tab order is predictable.
- Enter/Space activates a focused destination.
- Escape closes the menu and returns focus to the Core.
- Focus cannot be lost behind the menu.
- Use appropriate ARIA labels and `aria-expanded` / `aria-controls` where applicable.
- Do not use clickable `div` elements without keyboard and accessibility behavior.

### Navigation outcomes
- **Chat:** open the Chat panel/state while retaining Home/Skin context, according to Phase 1 architecture.
- **Agents:** navigate to the Agent Roster workspace/state. The workspace itself is Phase 4; if not implemented, show a clearly defined temporary placeholder or keep this destination behind a development feature flag. Do not fabricate agent cards in this phase.
- **Memory:** navigate to Memory workspace/state. Actual Memory view integration is Phase 6.
- **Calendar:** navigate to Calendar workspace/state. Actual Calendar integration is Phase 5.

Because later workspaces may not yet exist, the coding AI must inspect the current navigation model and choose the smallest safe integration. A selected node must not lead to a blank screen or silently fail. If destination content is not implemented, use an explicit temporary “Not implemented yet” state only if approved; otherwise implement the radial component with a typed callback and keep unbuilt destinations non-routed until the owning phase.

## 8. State separation

The radial menu is navigation state, not voice state.

Conceptual state:

```ts
type RadialMenuState = "closed" | "open";

type RadialDestination = "chat" | "agents" | "memory" | "calendar";
```

Adapt to existing state management; do not duplicate an existing store. The Core may consume voice state for its visualizer, but menu open/close must not mutate the voice state.

Do not:
- Set listening when opening the radial menu.
- Stop an active voice session merely because the menu closes.
- Infer backend agent changes from a menu hover.
- Show a destination as loaded before navigation confirms it.
- Introduce new backend endpoints for a frontend navigation interaction.

## 9. Component boundaries

Use the Phase 1 component if it exists; likely responsibilities:

- `AICore`: renders Core visuals and exposes the navigation trigger.
- `RadialNavigation`: renders orbit geometry, nodes, and interaction states.
- `navigationStore` or existing navigation controller: stores menu open/closed state and current workspace/panel.
- Existing `HomeView`/`AppShell`: places the radial composition in the correct layout.
- Existing `voiceStore` or voice controller: remains authoritative for voice state.

Suggested component API (adapt to the codebase):

```ts
type RadialDestination = "chat" | "agents" | "memory" | "calendar";

interface RadialNavigationProps {
  open: boolean;
  onToggle: () => void;
  onNavigate: (destination: RadialDestination) => void;
  activeDestination?: RadialDestination;
}
```

This is illustrative, not a mandate to add a new API if current components already express the same responsibilities.

## 10. Responsive behavior

Test at minimum:
- Existing default Tauri window: 420 × 640.
- Expanded/maximized desktop window.
- Capsule/floating mode only if the current app allows radial navigation there.

Rules:
- Keep nodes inside the visible viewport.
- Use CSS layout/container queries or measured layout only if already supported by the architecture.
- Do not use fixed absolute pixel positions that fail at alternate window sizes.
- If the capsule mode is too small for the radial menu, provide an explicit supported behavior (for example, open the full window or show a compact accessible menu) based on current Tauri behavior. Do not silently clip the wheel.

## 11. Visual token usage

Reuse Phase 1 tokens, expected examples:
- Background: `--p-void`, `--p-graphite`
- Elevated node: `--p-steel`
- Neutral frame: `--p-frame`, `--p-frame-muted`
- Active/focus: `--p-signal`, `--p-signal-bright`
- Text: `--p-text`, `--p-text-secondary`
- Motion: Phase 1 motion tokens if available

Do not hard-code a second palette inside the component. If any required token is missing, add it centrally after checking the token file.

## 12. Error and edge cases

- Destination callback fails: report the failure in a user-visible way and avoid leaving the UI in an ambiguous state.
- Current workspace changes while menu is open: close the menu or update state consistently.
- Window loses focus while menu is open: ensure reopening does not leave stale focus or stuck animation.
- Voice state changes while menu is open: update Core voice visuals without closing the menu unless the product's existing behavior requires it.
- Repeated clicks during animation: remain stable; no duplicate navigation.
- Unavailable destination: communicate unavailable state and do not imply it opened.
- Reduced motion enabled: menu remains fully functional.

## 13. Phase 2 acceptance criteria

- [ ] Four destinations are arranged around the Core in true radial/orbital geometry.
- [ ] The Core remains the central anchor and is still integrated with the active Skin composition.
- [ ] Profile and Settings remain outside the radial menu.
- [ ] Nodes use existing Lucide React icons and accessible labels.
- [ ] Open/close and selection work with mouse and keyboard.
- [ ] Escape closes the menu and restores focus to the Core.
- [ ] Focus/hover/selected states are distinguishable without color alone.
- [ ] Reduced-motion behavior is supported.
- [ ] Opening navigation does not start/stop voice interaction.
- [ ] Navigation and voice states remain independent.
- [ ] Layout works at the default Tauri size and expanded mode without clipping.
- [ ] Destinations do not lead to blank/broken screens.
- [ ] No fake agent activity, telemetry, or backend capabilities were added.
- [ ] Existing tests, lint, and type checks pass where configured.
- [ ] Only Phase 2 scope changed; no unrelated backend changes.
- [ ] The coding AI reports changed files, checks, gaps, and stops for review.

## 14. Phase 2 implementation prompt

> Implement **Phase 2 — Radial Navigation only**. First inspect the approved Phase 1 implementation, the existing navigation state, AICore, voice state, Tauri window sizing, and the supplied Poiesis design/wireframe/visual-foundation documents. Reuse the existing color, typography, frame, and motion tokens. Build a true orbital radial menu with Chat at the top, Agents on the right, Memory at the bottom, and Calendar on the left as the initial prototype. Keep Profile and Settings outside the wheel. Use installed Lucide React icons, semantic buttons, keyboard support, visible focus, Escape-to-close with focus restoration, and reduced-motion behavior. Keep navigation state completely independent from voice state. Do not rewrite the backend, add dependencies, implement the later Agent Roster/Calendar/Memory workspaces, or add the activation sequence. Inspect the current navigation model and ensure selecting an unfinished destination cannot lead to a blank screen; use typed callbacks and the smallest safe integration, and clearly report any placeholder decision. Test at 420 × 640 and expanded desktop size, run existing checks, summarize changed files and known gaps, and stop for review.

## 15. Visual review checklist

Review the running Tauri app, not just a screenshot or code diff:
- Does the wheel feel integrated with the Core rather than floating as an unrelated overlay?
- Are all four destinations recognizable at a glance?
- Does the Skin remain visible and visually important?
- Is the menu usable at 420 × 640?
- Are labels and focus states legible?
- Does the wheel open/close quickly without blocking input?
- Does the menu remain stable during voice state changes?
- Are unavailable/unimplemented destinations handled honestly?
- Does the result use the existing Phase 1 tokens consistently?

**Phase 2 principle:** The radial menu is a control mechanism, not decoration. It should be expressive when opened, quiet when closed, and never interfere with the voice-first system.
