# Poiesis Phase 8 — Activation & First-Run Experience Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Implementation specification for Phase 8

## 1. Phase 8 objective

Implement Poiesis's **activation / first-run transition**: the controlled visual sequence that takes the application from its dormant launch state into the active Home experience.

The intended sequence is:
1. Dormant screen.
2. Central AI Core/control rotates approximately 90 degrees.
3. The surrounding mechanical frame opens.
4. Poiesis resolves and displays the real system status.
5. The default Agent and its current Skin become active in the UI.
6. A greeting is played or shown only if the current voice pipeline is actually ready and the existing app behavior permits it.
7. The transition settles into Home.

This phase is primarily about orchestrating existing app state and presenting it with a polished, restrained motion sequence. It must not invent a new voice pipeline, authentication flow, agent boot process, or backend readiness state.

## 2. Required inputs and source of truth

Before editing, inspect:
- Approved Phase 1 visual foundation and implementation.
- Approved Phase 2 radial navigation and implementation.
- Approved Phase 3 Expanded Chat and implementation.
- Approved Phase 4 Agent Roster and implementation.
- Approved Phase 5 Memory workspace and implementation.
- Approved Phase 6 Calendar workspace and implementation.
- Approved Phase 7 User Profile & Settings and implementation.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- All Phase 1–7 visual-foundation documents.
- Current Tauri launch/window behavior, initial frontend state, `/status` response, `/mode` behavior, `/events` SSE connection lifecycle, current Agent/Skin state, voice pipeline readiness signals, greeting behavior, and reduced-motion support.

The existing repository is authoritative. Do not infer readiness from a timeout, animation completion, a hard-coded boolean, or a successful window render. Map every displayed status to a real source in the current app.

If prior phases are incomplete or the actual startup contract differs from this document, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Experience principles

- **State drives motion:** animations respond to actual startup state; they do not create fake readiness.
- **Calm confidence:** activation should feel deliberate and mechanical, not like a game loading screen.
- **One sequence, one source of truth:** avoid duplicate initialization logic in the animation component.
- **Graceful failure:** the app remains usable or presents a recoverable error if a service is unavailable.
- **No forced greeting:** never play speech before voice readiness or repeat a greeting on every panel transition.
- **Reduced-motion friendly:** users who prefer reduced motion get an abbreviated transition without losing information.
- **Consistent identity:** the active Agent Skin and AI Core are the central visual presence, with the established radial navigation available after activation.

## 4. Activation states

Model activation explicitly and separately from voice state and navigation state. Reuse an existing startup state model if the project already has one.

Suggested typed state sequence:

- `dormant` — initial visual state while initialization begins.
- `initializing` — current app checks / connections are being established.
- `opening` — visual Core rotation and frame-opening transition.
- `resolving` — waiting for authoritative status and active Agent/Skin state.
- `ready` — Home is active and required core functionality is available according to real status.
- `degraded` — application shell is usable, but one or more services are unavailable.
- `error` — a critical startup failure prevents normal operation; offer a real retry path if supported.

These are UI states, not claims that the backend has identical internal states. Map them to the actual startup operations and errors. If the backend has only a simple status endpoint, use it accurately; do not fabricate finer-grained telemetry.

Do not treat the visual `opening` animation as evidence that initialization succeeded. The UI may animate while real checks occur, but it must settle into the correct ready/degraded/error state based on the actual result.

## 5. Sequence and timing

The visual reference sequence is:

### Step A — Dormant
- Use the existing near-black canvas.
- Show the central mechanical Core/frame in its dormant configuration.
- Keep branding minimal.
- Do not show fake system metrics or an invented “all systems offline” state.

### Step B — Core rotation
- Rotate the central Core/control approximately 90 degrees, using the existing Core geometry and CSS/SVG implementation where possible.
- Keep the motion smooth and mechanical, with restrained easing.
- Do not rotate the entire interface or make text hard to read.

### Step C — Frame opens
- Open the surrounding angular/mechanical frame around the Core.
- Use existing frame pieces or create small reusable CSS/SVG details consistent with the design system.
- Avoid a large explosion of particles, scanlines, sparks, or excessive glow.

### Step D — Resolve real status
- Query or subscribe to the existing authoritative readiness/status source.
- Display concise, truthful status text where useful.
- If startup checks are still pending after the animation, hold a calm resolving state; do not jump to Home and pretend readiness.
- If a non-critical service is unavailable, proceed to a degraded but usable Home state if the current app supports that behavior.
- If a critical dependency fails, show a recoverable error and the real retry path.

### Step E — Agent and Skin settle
- Resolve the active Agent from the current app/backend state.
- Resolve the current Skin from the actual Skin model.
- Present the actual default Agent/Skin; do not hard-code an identity if the user can configure it or the backend returns another active mode.
- Do not make Researcher or Coder active unless the current backend genuinely supports them.

### Step F — Greeting
- Use an existing greeting behavior only if it is already implemented.
- Speak only when voice/TTS is ready, permission/state permits playback, and a greeting has not already been triggered for this startup session.
- If voice is unavailable, show a visual greeting or no greeting according to existing product behavior; do not silently force microphone capture.
- Do not confuse greeting playback with microphone activation. A greeting must not start listening unless the existing behavior explicitly does so and the user has consented.

### Step G — Home
- Settle into the approved Skin-first Home composition with AI Core integrated into its surrounding frame.
- Enable radial navigation and other controls only when the application state supports them.
- Do not reset the current workspace or restart activation when Chat, Agents, Memory, Calendar, Profile, or Settings is opened and closed.

## 6. Timing and animation rules

Suggested starting values; tune after testing in the real app:
- Core rotation: 280–450 ms.
- Frame opening: 250–450 ms.
- Status/identity settle: 160–280 ms.
- Greeting presentation: after readiness confirmation, not at a fixed elapsed time.
- Overall visual transition: target roughly 700–1,300 ms when startup is already ready, but allow real startup operations to take longer.

Important:
- Timing values are visual guidance only, not readiness thresholds.
- Avoid a long mandatory animation when startup is slow.
- Do not use `setTimeout` as a substitute for backend state.
- Respect `prefers-reduced-motion` and any app-level motion preference.
- Ensure animation cleanup on unmount/reload so callbacks do not fire twice.
- Avoid replaying activation on every component re-render or workspace navigation.
- If the user returns from a system error/retry, replay only the necessary parts of the sequence and keep retry behavior deterministic.

## 7. System status and failure handling

Use only existing status sources, such as the actual `/status` endpoint and existing SSE connection/voice readiness state, after verifying their current contract.

- **Ready:** show only when the existing status source confirms the required app functionality is ready.
- **Degraded:** if the app is usable but a non-critical component is unavailable, say so clearly without showing fake values.
- **Error:** when a critical initialization step fails, present a concise explanation and an actionable retry if supported.
- **Unknown:** if status cannot be established, label it unknown/checking rather than assuming ready.
- **Disconnected:** reflect an actual connection failure, not merely an animation or UI transition.

Do not display fake CPU, RAM, latency, uptime, network quality, model-loaded percentages, “100% initialized,” or arbitrary system-check lists.

Do not mark every component as failed if only one optional service is down. Use the real dependency relationships in the code.

## 8. Voice and greeting safeguards

Activation state is separate from voice state.

- Do not start microphone capture solely because activation begins or ends.
- Do not automatically switch from push-to-talk to continuous listening.
- Do not trigger repeated TTS greetings after hot reload, workspace navigation, or state refresh.
- Use the existing TTS readiness and playback flow if available.
- If no greeting API or readiness signal exists, do not invent one in this phase; use a visual greeting or skip the greeting and document the gap.
- If the user has disabled voice or the current policy requires a user action, honor that state.
- If greeting playback fails, the app should still reach a usable Home state when the rest of the system is ready.

## 9. Visual language

Reuse the established design system:
- Near-black/void canvas.
- Graphite and steel mechanical surfaces.
- Existing circular AI Core geometry with angular/hexagonal frame details.
- Signal yellow for meaningful active-state indicators.
- Existing Skin visual as the primary identity after activation.
- Minimal technical labels and restrained glow.
- No new competing palette or redesign of the Home layout.

The transition should feel like a mechanical instrument waking up:
- Core moves first.
- Frame responds to the Core.
- Status resolves.
- Agent/Skin identity becomes clear.
- Interface settles into the existing Home layout.

Avoid:
- Full-screen sci-fi movie intro.
- Long mandatory splash screen.
- Random particle storms or excessive neon.
- Fake loading percentages.
- Text that implies systems are ready before the backend confirms it.

## 10. Component and state boundaries

Adapt to the current code; do not duplicate app initialization or create a second source of truth.

Suggested responsibilities:
- `ActivationSequence`: visual choreography only; consumes explicit startup state and emits no fake readiness.
- `ActivationCore`: Core rotation states and reduced-motion behavior.
- `ActivationFrame`: mechanical frame-opening transition.
- Existing startup/service layer: performs status checks and subscriptions.
- Existing Agent/Skin state: supplies current identity.
- Existing voice/TTS service: optional greeting using established behavior.
- Existing Home shell: becomes active when authoritative state allows it.

Keep activation state separate from:
- navigation state (`home`, `chat`, `agents`, `memory`, `calendar`, `profile`, `settings`);
- voice state (`idle`, `listening`, `processing`, `speaking`, `error`);
- active Agent mode;
- current Skin selection.

Use existing state management patterns. Avoid adding a new state library or backend endpoint.

## 11. Startup, retry, and lifecycle

- Ensure startup checks run once per intended application startup, not once per render.
- Prevent duplicate `/status` requests or duplicate SSE subscriptions if the app already manages a shared connection.
- If SSE is already connected globally, activation should consume that state rather than open a competing connection.
- On retry, reset only the state associated with the failed initialization step.
- Clean up subscriptions and animation listeners when the component unmounts.
- Handle app reload/hot-reload safely in development without duplicate greetings.
- Do not persist “already greeted” forever across restarts unless that is existing product behavior; scope deduplication to the intended startup session.

## 12. Implementation boundaries — do not do these in Phase 8

Do not:
- Rewrite startup orchestration or voice pipeline.
- Add new backend endpoints, readiness services, telemetry, or health checks without approval.
- Add fake system statuses or fabricated progress percentages.
- Force microphone activation or continuous listening.
- Invent a greeting API or play TTS before it is ready.
- Redesign Home, radial navigation, Chat, Agent Roster, Memory, Calendar, Profile, or Settings.
- Add a new router/state library or animation dependency.
- Change Tauri window modes/sizes unless essential and approved.
- Turn the animation into a mandatory long splash screen.
- Implement future agents, Skin marketplace/editor, cloud profile, or unrelated features.

If an existing readiness or greeting capability is missing, document it and use the smallest truthful fallback.

## 13. Acceptance checklist

- [ ] Activation sequence plays once at the intended startup lifecycle.
- [ ] Dormant state is visually distinct without fake offline telemetry.
- [ ] Core rotates approximately 90 degrees and frame opens smoothly.
- [ ] Actual status source controls ready/degraded/error state.
- [ ] Animation completion alone never marks the app ready.
- [ ] Active Agent and Skin come from real state.
- [ ] Greeting is optional and only uses an existing safe voice/TTS path.
- [ ] No automatic microphone activation is introduced.
- [ ] Voice state, navigation state, agent state, and activation state remain separate.
- [ ] Home becomes interactive only when supported by actual app state.
- [ ] Degraded startup remains usable when current app architecture supports it.
- [ ] Critical failures show a clear recoverable path when available.
- [ ] Retry and reload do not duplicate SSE connections or greetings.
- [ ] Reduced-motion behavior is supported.
- [ ] Layout works in current Tauri window modes and expanded size.
- [ ] Existing tests/type checks/lint/build pass, or failures are reported.
- [ ] No unrelated redesign or backend rewrite was included.

## 14. Required coding-AI report

After implementation, ask the coding AI to report:
1. Files changed and component/state boundaries.
2. Exact startup and `/status` contracts used.
3. How readiness maps to real state and how degraded/error cases are determined.
4. How active Agent and Skin are resolved.
5. Whether a greeting path already existed and how duplicate playback is prevented.
6. How microphone activation is avoided.
7. How SSE/request subscriptions and animation callbacks are cleaned up.
8. Reduced-motion behavior and tested timing.
9. Tests, type checks, lint, and build results.
10. Any missing capability or unresolved question.
11. Confirmation that it stopped after Phase 8.

## 15. Ready-to-copy implementation prompt

> Implement **Poiesis Phase 8 — Activation & First-Run Experience Visual Foundation** using `poiesis_phase8_visual_foundation.md`.
>
> Inspect the approved Phase 1–7 implementations and read the design system, UI architecture, wireframes, and all earlier phase foundation documents before editing.
>
> Implement the startup activation sequence only: dormant Core, approximately 90-degree Core rotation, surrounding frame opening, real status resolution, active Agent/Skin presentation, optional supported greeting, and transition into the approved Home state.
>
> First inspect the actual startup lifecycle, `/status` contract, SSE connection lifecycle, Agent/Skin state, voice/TTS readiness, and any existing greeting behavior. Animation completion must never imply that the backend is ready. Map ready/degraded/error states to real signals. If a capability is absent, use a truthful fallback and document the gap.
>
> Keep activation state separate from navigation, voice, Agent, and Skin state. Do not start microphone capture automatically. Do not invent a greeting endpoint, readiness endpoint, telemetry, fake progress percentage, or second SSE connection. Prevent duplicate initialization/greetings and clean up subscriptions and animation callbacks.
>
> Reuse the existing Core/frame geometry, design tokens, motion conventions, and component architecture. Respect reduced motion. Do not redesign Home or any workspace, rewrite the backend or voice pipeline, add dependencies, or change Tauri window behavior without justification and approval.
>
> Run relevant tests, type checks, lint, and build. Report changed files, real status contract, readiness mapping, Agent/Skin resolution, greeting safeguards, lifecycle cleanup, reduced-motion behavior, test results, and gaps. Stop after Phase 8 and wait for review.
