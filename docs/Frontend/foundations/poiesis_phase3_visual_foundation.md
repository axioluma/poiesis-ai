# Poiesis Phase 3 — Expanded Chat Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Implementation specification for Phase 3

## 1. Phase 3 objective

Implement the **expanded Chat experience** that opens from Home while preserving Poiesis's Skin-first identity. Chat should feel like the conversation surface of the same assistant—not a separate SaaS dashboard.

The active Agent Skin and AI Core remain present in a reduced, meaningful Home area. The Chat panel becomes the primary space for reading and writing messages.

This phase covers the expanded/collapsed Chat panel, message presentation, composer, and truthful loading/error states using existing backend behavior. It does **not** implement the Agent Roster, Calendar, Memory workspace, Profile, Settings, activation sequence, or new backend features.

## 2. Required inputs and source of truth

Before coding, inspect:
- The current Phase 1 implementation and any review changes.
- The current Phase 2 radial navigation implementation and any review changes.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- `poiesis_phase1_visual_foundation.md`
- `poiesis_phase2_visual_foundation.md`
- Existing `App.tsx`, conversation/message state, `/message` contract, SSE `/events` handlers, voice state, and Tauri window sizing/modes.

The existing V1.1 repository and backend remain authoritative. The audit describes a FastAPI backend with `POST /message` and SSE at `GET /events`; verify the exact request/response schema and current frontend usage before implementing. Do not assume there is a conversation-history endpoint or durable message storage unless the repository confirms it.

If Phase 1 or Phase 2 is incomplete, or their state model differs from this document, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Experience principles

- **Skin continuity:** Chat opens beside the active Skin/Core composition; it must not feel like the Skin disappeared.
- **Conversation first:** Messages and composer get the strongest hierarchy inside the Chat panel.
- **Quiet precision:** Use Phase 1's graphite surfaces, signal accent, typography, frame language, and motion tokens.
- **Readable by default:** Conversation text takes priority over sci-fi decoration.
- **Honest state:** Display only messages, streaming events, errors, and activity that are actually available.
- **State preservation:** Collapsing Chat should not erase the current in-memory conversation state.
- **No backend invention:** Do not add endpoints, fake history, fabricated tool events, or pretend streaming is occurring.

## 4. Layout and responsive behavior

### Expanded desktop layout

Use a split composition:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ POIESIS                                     SYSTEM STATUS  [Profile] [⚙]    │
├─────────────────────────────────────────────┬───────────────────────────────┤
│ HOME / ACTIVE SKIN                          │ CHAT                          │
│                                             │ EXECUTIVE SUPERVISOR          │
│                                             │ ───────────────────────────── │
│                                             │                               │
│             Active Agent Skin               │  Conversation                 │
│                    +                        │                               │
│                  AI Core                    │  User / Agent messages        │
│                                             │                               │
│           Compact voice status              │                               │
│                                             │                               │
│                                             │                               │
│                                             │ ───────────────────────────── │
│                                             │ [Message composer]     [Send] │
└─────────────────────────────────────────────┴───────────────────────────────┘
```

- The global shell remains consistent with Phase 1.
- The Chat panel should occupy enough width for comfortable message reading and composing.
- The Home/Skin region becomes narrower, but the Skin and Core should remain recognizable and usable.
- Use a panel divider or clear frame edge rather than a thick decorative border.
- Keep the active agent's identity visible in the Chat header.
- Keep the composer anchored at the bottom of the Chat panel.
- Conversation content scrolls independently from the Home/Skin region and global shell.
- Avoid horizontal overflow at narrow sizes.

### Default 420 × 640 Tauri window

Do not force a cramped side-by-side layout if it makes messages unreadable. Inspect the current capsule/full modes and implement a deliberate responsive behavior:
- In a sufficiently wide window, use the split layout.
- In narrow/capsule mode, Chat may become a full-window conversation surface with a compact header and an explicit way to return to Home, while preserving the Skin/agent context in the header.
- If the existing product window is always narrow at this stage, prefer a well-designed full-width Chat panel over a two-column layout with illegible content.
- Do not change Tauri window dimensions or windowing behavior in this phase unless essential and explicitly justified.

The breakpoint must follow the real available content width, not an assumed desktop monitor size. Use existing project conventions; do not add a responsive-layout dependency.

## 5. Chat panel anatomy

### Header
Include:
- Chat title or compact conversation label.
- Active agent name based on the real current agent state.
- A close/collapse control with an accessible name.
- Optional truthful status indicator if the existing state model exposes one.

Do not use the Skin's name as if it were the Agent's name. Agent and Skin are separate concepts.

### Message list
- Distinguish user and assistant/agent messages through alignment, surface treatment, labels or subtle identity markers—not color alone.
- Preserve message text and order.
- Support readable line length, line breaks, code, and long messages using the project's existing renderer and dependencies.
- Avoid adding Markdown or syntax-highlighting libraries without first explaining the need and getting approval.
- Do not render raw internal traces, prompts, stack traces, or tool logs as ordinary conversation messages.
- If no conversation history is available from the backend, do not fabricate prior messages. Render the actual current-session messages held by the frontend, or a clear empty state.
- Keep scroll behavior predictable. New messages should scroll into view when appropriate, without repeatedly yanking the user away while they are reading older messages.
- If the repository already supports partial assistant output, render it as it arrives. Otherwise, do not fake token-by-token streaming.

### Empty state
When there are no messages, show a compact invitation such as:
- “Start a conversation”
- “Ask your assistant to help with something.”

Do not fill the empty state with fabricated example conversations or fake activity.

### Composer
Include:
- A multiline text input where practical.
- A Send action.
- Keyboard behavior consistent with the existing app. A sensible default is Enter to send and Shift+Enter for a newline, but inspect existing conventions and avoid trapping Enter unexpectedly.
- Disabled/loading behavior tied to the actual request state.
- Clear handling for blank input: do not submit whitespace-only messages.
- Preserve draft text if the panel closes and reopens, unless the existing product behavior intentionally resets it and that behavior is documented.
- Accessible label, visible focus, and a clear disabled state.
- If voice and text cannot run concurrently, reflect the existing policy rather than inventing simultaneous operation. Do not silently stop an active voice session just because Chat opens.

### Send and response lifecycle
1. User enters a non-empty message.
2. Send the request using the existing `/message` frontend contract.
3. Reflect the request as pending using the actual response lifecycle.
4. Display the real assistant response or the existing event-driven result.
5. On failure, show a recoverable error and preserve the user's message/draft where feasible.
6. Prevent accidental duplicate sends while the same request is pending, unless the backend explicitly supports concurrent messages.

Do not assume `POST /message` returns the final assistant text. Inspect whether the response arrives directly, through SSE events, or through another existing mechanism. Use the real contract.

## 6. Agent and voice state

- The Chat header reflects the actual active Agent, such as Executive Supervisor or Operations Specialist, based on the current app/backend state.
- Opening Chat does not itself switch the Agent.
- Chat panel open/close is separate from voice state.
- Do not automatically start listening when Chat opens.
- Do not stop an active listening/speaking session merely because the panel closes.
- If the current app exposes voice state, show it in a compact, non-dominant form only where it adds clarity.
- Do not assume voice and text are concurrent. Inspect existing behavior and preserve the current safety/policy rules.
- The AI Core may reflect voice activity using the existing state model, but its visualizer must not be repurposed as a Chat loading spinner.

## 7. Visual states

Implement only states supported by actual app state:

### Closed
- Home remains Skin-first.
- Conversation state remains available in memory.
- Closing Chat does not clear messages or the draft.

### Open / empty
- Header identifies Chat and the active Agent.
- Empty state invites the first message.
- Composer is enabled if the backend is available.

### Sending / waiting
- Send control communicates that a request is in progress.
- Prevent duplicate submission as appropriate.
- Keep the UI responsive; no full-panel blocking overlay for a normal message request.

### Receiving / streaming
- Render partial output only if the existing backend/SSE integration provides it.
- If only final responses exist, show a modest waiting indicator until the final response arrives.

### Error / disconnected
- Show a concise, human-readable error.
- Preserve the user's input where possible.
- Provide a retry path only if it can safely repeat the request; do not blindly retry potentially non-idempotent agent actions.

### Voice active while Chat is open
- Reflect actual voice state if useful.
- Do not imply that text and voice can be used simultaneously unless confirmed by current implementation.

## 8. Motion and transitions

Use Phase 1's motion tokens if defined. Suggested starting points:
- Chat opening/closing: 180–280 ms.
- Panel content fade/settle: 100–180 ms.
- Message appearance: subtle 100–160 ms, with no dramatic per-word animation.
- Respect reduced-motion preferences.
- Do not delay message sending or keyboard interaction until the animation ends.
- The Skin can scale/reposition as the panel opens, but avoid an abrupt jump or excessive parallax.
- If the current Tauri window is too narrow for a split transition, use a restrained panel transition instead of forcing a squeeze animation.

## 9. Component boundaries

Adapt these responsibilities to existing code; do not create duplicate state stores if equivalents already exist.

- `ChatPanel`: expanded panel composition and open/close callback.
- `ChatHeader`: title, actual active Agent, collapse control.
- `MessageList`: ordered current-session messages, empty state, scroll behavior.
- `MessageItem`: user/assistant presentation, using the project's existing message model.
- `MessageComposer`: controlled draft, send action, validation, pending/disabled behavior.
- Existing API/service layer: uses the current `/message` contract.
- Existing SSE/event handler: owns event interpretation if responses arrive through `/events`.
- Existing Home/App shell: coordinates the Chat expanded state without destroying Home/Skin state.

Keep component APIs typed. Prefer the existing state management and message types.

## 10. Implementation boundaries — do not do these in Phase 3

Do not:
- Implement Agent Roster or agent unlock flows.
- Implement Calendar, task creation, Memory workspace, Profile, or Settings.
- Implement the activation sequence.
- Redesign Phase 1 palette, typography, Home, or Phase 2 radial geometry.
- Add a new router/state-management library.
- Add new backend endpoints or change API semantics.
- Invent durable chat history or persistence if none exists.
- Add fake assistant messages, fake streaming, fake tool events, or fabricated system status.
- Rewrite voice, agent, or SSE logic merely to fit the Chat UI.
- Change Tauri window sizing/mode behavior without a clear need and approval.

If an important capability is missing, implement the UI against the confirmed current contract and document the gap. Do not quietly broaden scope.

## 11. Acceptance checklist

Phase 3 is ready for review when:

- [ ] Chat opens from Home / the existing navigation path.
- [ ] Home/Skin context remains present or is represented clearly in narrow-window mode.
- [ ] The active Agent is identified from real state.
- [ ] Messages are rendered from actual current-session data; no fake history.
- [ ] Sending uses the existing API/event contract.
- [ ] Pending, response, and error states reflect actual behavior.
- [ ] Empty state is clean and useful.
- [ ] Draft and current in-memory conversation survive collapse/reopen.
- [ ] Chat open/close does not change voice state.
- [ ] Voice/text concurrency follows existing implementation.
- [ ] Layout works at the default 420 × 640 window and expanded desktop size.
- [ ] Keyboard, focus, labels, and reduced motion are supported.
- [ ] Existing tests/type checks/lint/build pass, or failures are clearly reported.
- [ ] No backend rewrite or unrelated workspace implementation occurred.

## 12. Required coding-AI report

After implementation, ask the coding AI to report:
1. Files changed and component boundaries.
2. How it detected and used the actual `/message` and SSE contracts.
3. How message state survives Chat collapse/reopen.
4. How narrow-window layout differs from expanded desktop layout.
5. How voice/text concurrency was handled based on existing behavior.
6. Tests, type checks, lint, and build results.
7. Any missing backend capability or unresolved question.
8. Confirmation that it stopped after Phase 3 and did not implement later phases.

## 13. Ready-to-copy implementation prompt

> Implement **Poiesis Phase 3 — Expanded Chat Visual Foundation** using `poiesis_phase3_visual_foundation.md`.
>
> Before editing, inspect the current repository and the approved Phase 1 and Phase 2 implementations. Read `poiesis_design_system.md`, `poiesis_ui_system_architecture.md`, `poiesis_ui_wireframes.md`, `poiesis_phase1_visual_foundation.md`, `poiesis_phase2_visual_foundation.md`, and this Phase 3 document.
>
> The task is to implement the expanded Chat panel only. Preserve the Home/Skin-first experience and keep the active Agent Skin + AI Core visible in a reduced Home region when the available width supports it. In narrow/capsule mode, use a deliberate readable Chat layout with a clear return-to-Home control rather than squeezing unreadable columns.
>
> Inspect the exact `/message` request/response contract and `GET /events` behavior before wiring the composer. Use actual current-session message data and existing state. Do not assume durable history or final-response semantics that are not confirmed. Do not invent streaming, messages, tools, events, or endpoints.
>
> Keep Chat open/close state independent from voice state. Opening Chat must not start listening; closing it must not stop a voice session. Follow the existing implementation's voice/text concurrency policy.
>
> Reuse Phase 1 tokens, Phase 2 navigation, installed icons, existing message models, and project conventions. Do not install dependencies without explaining the need and receiving approval. Do not redesign the palette, radial menu, Home, backend, voice pipeline, or unrelated workspaces.
>
> Implement accessible keyboard behavior, visible focus, sensible composer validation, pending/error states, reduced-motion support, and responsive behavior. Then run the relevant tests, type checks, lint, and build.
>
> Report changed files, API/event behavior used, layout behavior at 420 × 640 and expanded desktop size, state preservation, voice interaction behavior, test results, and unresolved gaps. Stop after Phase 3 and wait for review.
