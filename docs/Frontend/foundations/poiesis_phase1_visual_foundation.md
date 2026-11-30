# Poiesis Phase 1 — Visual Foundation & Design Tokens
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Proposed visual decisions for review before implementation

This document translates the Phase 0 repository audit into a concrete visual foundation for Phase 1. These are proposed design decisions, not facts already implemented in the repository. Validate the result in the actual Tauri window before extending the system.

## 1. Direction

**Design character:** industrial intelligence — dark, precise, mechanical, companion-first.

Poiesis should feel like a sophisticated machine built around an intelligent companion, not a generic cyberpunk dashboard. The Agent Skin provides personality. The AI Core provides control. The interface provides clear structure.

Rules:
- Neutral dark surfaces dominate.
- Signal yellow marks important interaction and focus.
- Angular frames and circular mechanical geometry coexist.
- Typography is technical but remains readable.
- Motion communicates real state or user interaction.
- Every status label and telemetry element must correspond to real application data.
- Avoid permanent neon glow, decorative fake metrics, excessive grids, and unreadably tiny labels.

## 2. Color tokens

### Base palette

| Token | Value | Intended use |
|---|---|---|
| `--p-void` | `#080909` | Main application background |
| `--p-graphite` | `#111312` | Main surface |
| `--p-steel` | `#1B1E1B` | Elevated surface / selected panel background |
| `--p-frame` | `#343A34` | Neutral frame and border |
| `--p-frame-muted` | `#252925` | Inactive frame and divider |
| `--p-text` | `#E5E7E0` | Primary text |
| `--p-text-secondary` | `#A6ABA2` | Secondary text |
| `--p-text-muted` | `#7C847A` | Muted labels; check contrast at small sizes |
| `--p-signal` | `#E5C84B` | Main accent, active controls, selected items |
| `--p-signal-bright` | `#F2F000` | Short-lived focus / high-priority Core highlights |
| `--p-signal-ink` | `#17170D` | Text/icons on yellow fills |
| `--p-kairo` | `#0EA5E9` | Kairo identity accent only, not the global accent |
| `--p-success` | `#63B783` | Confirmed healthy/success state |
| `--p-warning` | `#E5A84B` | Warning state |
| `--p-error` | `#D65A55` | Error/critical state |

### Color semantics

- Signal yellow is the global Poiesis accent.
- Bright yellow is reserved for small, high-priority highlights and focus moments. Avoid using it for large surfaces.
- Kairo cyan is an agent identity accent. Do not let it compete with the global accent.
- Other agents may receive their own identity accents only when their identities are defined. Keep the base UI neutral.
- Red, amber, and green must communicate real warning/error/success states, not decoration.
- Do not use color as the only indicator of status. Include text, icon, shape, or focus treatment.
- Verify text/background contrast in the running application, especially for secondary labels.

## 3. Typography

Use three roles, not three competing visual styles.

### Recommended font roles

1. **Display / major headings: `Space Grotesk`**  
   Use for the Poiesis wordmark fallback, Home greeting, workspace titles, and short prominent text. It feels geometric and contemporary without turning every heading into a sci-fi game logo.

2. **Interface / body: `Inter`**  
   Use for conversation, descriptions, controls, forms, menus, and longer readable text. Readability takes priority over stylization.

3. **Technical / data: `JetBrains Mono`**  
   Use for system labels, timestamps, short IDs, event names, status readouts, and compact technical metadata. Do not use it for long prose or tiny unreadable decoration.

Use fonts already available in the repository if these are already bundled. Otherwise, prefer locally bundled/static font assets or an existing project font-loading approach. Do not introduce a runtime dependency or remote font request without approval. If a font is unavailable, use a suitable system fallback.

### Font stack proposal

```css
:root {
  --font-display: "Space Grotesk", "Segoe UI", sans-serif;
  --font-ui: "Inter", "Segoe UI", sans-serif;
  --font-mono: "JetBrains Mono", "Cascadia Mono", monospace;
}
```

### Type scale

| Role | Size | Weight | Notes |
|---|---:|---:|---|
| Home greeting | 30–36 px | 500–600 | One clear focal heading |
| Workspace title | 24–28 px | 600 | Keep readable, avoid all-caps paragraphs |
| Section heading | 16–20 px | 600 | Consistent hierarchy |
| Body / conversation | 14–16 px | 400–500 | Never sacrifice readability for style |
| Button / navigation | 13–15 px | 500–600 | Clear labels |
| Technical label | 11–12 px | 500 | Mono or UI font; use sparingly |
| Micro-label | 10 px minimum, occasional | 500–600 | Only nonessential metadata; avoid for important controls |

### Typography rules

- Use uppercase and letter spacing mainly for short technical labels such as `SYSTEM STATUS` or `AGENT / ACTIVE`.
- Do not use all-caps for long descriptions or chat messages.
- Use display type sparingly. The greeting and main workspace title are enough.
- Do not use a decorative sci-fi font for body text.
- Keep line height comfortable: roughly 1.45–1.65 for body text.
- Ensure the interface remains legible in the default 420 × 640 Tauri window and in expanded desktop mode.

## 4. Shape and frame language

Use a consistent mix of angular frames and circular Core geometry.

- **Core:** concentric circles/arcs with a mechanical outer frame; hexagonal or chamfered details can be integrated into the inner structure.
- **Primary panels:** rectangular surfaces with clipped/chamfered corners or stepped corner lines.
- **Secondary containers:** simpler squared-off surfaces with restrained borders.
- **Buttons:** clear hit area; clipped corners only where they do not harm usability.
- **Status indicators:** small circles/squares plus text; color alone is insufficient.
- **Dividers:** thin, low-contrast lines.
- **Background decoration:** optional faint grid or technical linework, at low contrast and never behind dense text.

Do not apply the same elaborate frame to every element. Reserve the strongest frame treatment for the AI Core, primary workspace, active selection, and important confirmation panels.

### Initial geometry tokens

```css
:root {
  --p-border-width: 1px;
  --p-frame-cut: 10px;
  --p-frame-cut-small: 5px;
  --p-space-1: 4px;
  --p-space-2: 8px;
  --p-space-3: 12px;
  --p-space-4: 16px;
  --p-space-5: 24px;
  --p-space-6: 32px;
  --p-focus-ring: 2px;
}
```

These values are starting points. Adjust after viewing the real window; do not create CSS shapes that clip text or reduce hit targets.

## 5. Effects and depth

- Prefer solid dark surfaces and thin borders over heavy glassmorphism.
- Use a subtle surface difference to distinguish layers.
- Glow belongs mainly to the Core and active/selected states.
- Avoid strong `backdrop-filter` on large regions unless performance is verified in Tauri.
- Do not add scanning lines, particles, fake percentages, fake coordinates, or animated telemetry unless they represent a real feature/state.
- Keep inactive UI quiet; active UI earns the brightest luminance.

## 6. Motion

- Typical interaction transitions: start around 180–320 ms.
- Hover/focus feedback should feel immediate.
- Core state transitions may use restrained ring rotation, opacity, or scale.
- Do not let decorative motion block input.
- Respect `prefers-reduced-motion`.
- Voice states and navigation states are separate. Opening the radial menu must not imply listening or change voice state.

## 7. Phase 1 layout rules

The repository audit says the current Tauri window defaults to 420 × 640 and can run in full or capsule modes. Phase 1 must be designed to work in the existing window behavior rather than assuming a full-screen browser viewport.

### Home closed-menu state
- Brand and compact real system status.
- Profile and Settings triggers outside the radial menu.
- Active agent / Skin label.
- Greeting.
- Skin-first central composition with the AI Core integrated into its frame.
- Talk and Open Chat controls.
- Recent activity only if real and useful; do not fill space with fake activity.

### Core behavior in Phase 1
- The Core must look interactive and be a separate component.
- For Phase 1, it may expose a working click/pressed state or call the agreed navigation-state callback. The full orbital destinations are Phase 2.
- Do not implement the entire radial menu early unless explicitly approved.

### Skin behavior in Phase 1
- Reuse the current AgentAvatar/skin rendering if suitable; audit found an existing circular AgentAvatar with a simple CSS pulse.
- Improve the composition and frame first. Do not invent an unsupported new avatar renderer.
- Keep Skin identity separate from the Core and active Agent.

## 8. Accessibility and UI quality

- Keyboard focus must be visible.
- Interactive targets should be comfortably clickable, even if the visible frame is small.
- Do not rely on hover alone to expose actions.
- Maintain contrast for text and controls.
- Support reduced motion.
- Provide accessible names for icon-only controls.
- Make loading, disconnected, unavailable, and error states explicit.
- Do not claim the system is ready unless the real backend/status endpoint confirms it.

## 9. Agent identity accents

The global shell stays consistent. Agent identity is a layer, not a different theme for every screen.

- The active agent may apply a restrained accent to its avatar frame, selected roster card, and small identity indicator.
- Inactive agents use neutral borders.
- Locked/unavailable agents are muted and marked with text/icon.
- Agent color does not determine permissions or availability.
- Keep Kairo cyan as a limited identity accent, not the overall interface accent.
- Define additional agent colors only when the corresponding agents and their roles actually exist.

## 10. Suggested CSS token file

This is a proposed token baseline. Adapt it to existing Tailwind/CSS conventions rather than replacing existing setup blindly.

```css
:root {
  color-scheme: dark;

  --p-void: #080909;
  --p-graphite: #111312;
  --p-steel: #1b1e1b;
  --p-frame: #343a34;
  --p-frame-muted: #252925;

  --p-text: #e5e7e0;
  --p-text-secondary: #a6aba2;
  --p-text-muted: #7c847a;

  --p-signal: #e5c84b;
  --p-signal-bright: #f2f000;
  --p-signal-ink: #17170d;

  --p-kairo: #0ea5e9;
  --p-success: #63b783;
  --p-warning: #e5a84b;
  --p-error: #d65a55;

  --font-display: "Space Grotesk", "Segoe UI", sans-serif;
  --font-ui: "Inter", "Segoe UI", sans-serif;
  --font-mono: "JetBrains Mono", "Cascadia Mono", monospace;

  --p-border-width: 1px;
  --p-frame-cut: 10px;
  --p-frame-cut-small: 5px;

  --p-space-1: 4px;
  --p-space-2: 8px;
  --p-space-3: 12px;
  --p-space-4: 16px;
  --p-space-5: 24px;
  --p-space-6: 32px;

  --p-motion-fast: 180ms;
  --p-motion-standard: 260ms;
}
```

## 11. Phase 1 implementation prompt

> Implement Phase 1 only, using the approved Poiesis UI Wireframes, UI System Architecture, Design System, and this Visual Foundation document. Before editing, inspect existing CSS/Tailwind setup, installed font assets, Tauri window constraints, AgentAvatar, App.tsx state, SSE/status handling, PTT controls, and current views. Preserve the existing V1.1 backend and voice pipeline. Apply the proposed visual tokens and typography using the project's existing conventions; do not add dependencies or remote font loading without approval. Build the shared shell and Home closed-menu state with the active Skin, integrated AI Core, greeting, actual system status, Talk, and Open Chat. Keep navigation state independent of voice state. Do not implement the full radial menu, Agent Roster, activation sequence, or unrelated workspaces in this phase. Do not fabricate live activity or status. Reuse existing components where possible, report any token/font contrast or layout issues found, run existing checks, summarize changed files, and stop for review.

## 12. Review checklist

Before approving Phase 1:
- [ ] Color tokens are centralized and consistently used.
- [ ] Typography roles are distinct and readable.
- [ ] No remote font dependency was added without approval.
- [ ] Core, Skin, active Agent, navigation state, and voice state remain separate.
- [ ] Home works in the actual Tauri window dimensions and expanded mode.
- [ ] System status is real, or shown as unknown/disconnected.
- [ ] Talk and Open Chat controls work or report unavailable state.
- [ ] No fake activity or decorative telemetry implies live data.
- [ ] Keyboard focus, accessible labels, and reduced-motion behavior are present where applicable.
- [ ] Existing lint/type/test checks pass where configured.
- [ ] No unrelated backend changes were made.

**Decision summary:** Global signal yellow; Kairo cyan reserved for agent identity; Space Grotesk for display, Inter for UI/body, JetBrains Mono for technical labels; graphite dark surfaces; restrained angular frames; Core-first motion with Skin-first Home.
