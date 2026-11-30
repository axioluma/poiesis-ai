# Poiesis Phase 7 — User Profile & Settings Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Implementation specification for Phase 7

## 1. Phase 7 objective

Implement the **User Profile and Settings surfaces** for Poiesis, keeping them separate from the Agent Roster and Skin system.

- **User Profile** describes the user: display name, user avatar/image if supported, and connected services only when those integrations actually exist.
- **Settings** contains application preferences and controls that the current app can genuinely support.
- **Agent** remains the work role and capabilities.
- **Skin** remains the agent's voice, personality, appearance, speaking style, and expressive presentation.
- **AI Core** remains the central navigation/control and voice-visualization mechanism.

This phase provides a careful UI foundation for profile/settings, not a new authentication system or an invented account-management backend. The existing audit found no user profile table or authentication service. Verify the current repository before implementation. Do not imply that profile changes are saved remotely if no persistence path exists.

## 2. Required inputs and source of truth

Before editing, inspect:
- The approved Phase 1 implementation and design tokens.
- The approved Phase 2 radial navigation.
- The approved Phase 3 Expanded Chat.
- The approved Phase 4 Agent Roster.
- The approved Phase 5 Memory workspace.
- The approved Phase 6 Calendar workspace.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- All previous phase foundation documents.
- Existing application settings/preferences, Tauri configuration, local storage or settings persistence, profile-related types, connected-service integrations, and any permissions/security controls.

The current repository is authoritative. Identify which settings already exist, where they are persisted, and whether a user identity/profile is available. If a setting has no working implementation, do not make it look like an operational toggle. Document the gap and leave it out or clearly mark it as unavailable.

If earlier phases are incomplete or their component/state contracts differ, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Experience principles

- **Personal, not account cosplay:** do not invent sign-in, account sync, cloud profile, billing, or subscription features.
- **Clear separation:** Profile is about the user; Agent Roster is about available agents; Skin is about how an agent presents itself.
- **Only real settings:** every interactive control must change a real supported preference or be omitted.
- **Persistence truth:** tell the user when a preference is saved locally or is session-only, if the implementation can establish that fact.
- **Safe changes:** avoid controls that could unexpectedly stop the microphone, change permissions, delete data, or alter runtime behavior without clear explanation.
- **Design continuity:** reuse Phase 1 graphite surfaces, signal accent, typography, angular frames, and restrained motion.
- **Accessible by default:** keyboard navigation, clear labels, visible focus, and reduced-motion support.

## 4. Entry points and layout

Profile and Settings are **outside the radial navigation wheel**, as established by the product design.

They should be reachable from the existing global top bar or established shell controls:
- Profile icon/entry → User Profile surface.
- Settings icon/entry → Settings surface.
- Both surfaces provide an obvious return path to Home or the previous workspace.
- Opening either surface must not alter voice state or the active agent.
- Preserve the global shell, radial menu behavior, and existing workspaces.

### User Profile layout

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ ← BACK                                  USER PROFILE                     │
├──────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  [Avatar / neutral placeholder]   DISPLAY NAME                           │
│                                   Local profile, if supported             │
│                                                                          │
├──────────────────────────────────────────────────────────────────────────┤
│ PROFILE DETAILS                                                          │
│ Display name          [value or supported editor]                         │
│ Avatar                [current image or placeholder, if supported]       │
│                                                                          │
├──────────────────────────────────────────────────────────────────────────┤
│ CONNECTED SERVICES (only actual integrations)                             │
│ Service name                    Connection state (if verified)            │
└──────────────────────────────────────────────────────────────────────────┘
```

### Settings layout

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ ← BACK                                  SETTINGS                         │
├──────────────────────────────────────────────────────────────────────────┤
│ APPEARANCE                                                                │
│ Theme / accent / motion preferences only if already supported             │
├──────────────────────────────────────────────────────────────────────────┤
│ VOICE & INTERACTION                                                       │
│ Existing voice preferences only                                           │
├──────────────────────────────────────────────────────────────────────────┤
│ PRIVACY & DATA                                                            │
│ Real controls for supported permissions/data behavior only               │
├──────────────────────────────────────────────────────────────────────────┤
│ APPLICATION                                                               │
│ Real application preferences / version information where available        │
└──────────────────────────────────────────────────────────────────────────┘
```

These are structural guides, not permission to invent controls. Include only settings the current app actually supports.

## 5. User Profile behavior

### Display name
- Show the actual profile/display name only if the application has a supported source for it.
- If no profile identity exists, show a neutral “Local profile” or “Profile not configured” state rather than inventing a user name.
- Allow editing only if a confirmed persistence path exists.
- If a name can be changed only in the current session, explain that it is session-only; do not imply it is permanently saved.

### Avatar
- Show a real configured avatar/image if the current app supports one.
- Otherwise use the established neutral avatar placeholder.
- Do not add image upload, cropping, or cloud storage in this phase unless already implemented.

### Connected services
- List only integrations actually present in the repository and usable in the current build.
- Display connection status only when it can be obtained from a real integration state.
- Do not show fake “Connected” badges, disabled logos that imply support, or invented connection management flows.
- Do not expose secrets, API keys, tokens, or sensitive credential values.
- If integrations are not present, show a concise empty state or omit the section.

## 6. Settings behavior

First audit and categorize existing settings:
- **Working and persisted:** may be shown as active controls.
- **Working but session-only:** may be shown with an explicit session-only description.
- **Informational:** may be shown read-only.
- **Not implemented:** omit or mark clearly unavailable; do not present it as a working toggle.

For each interactive control:
1. Read its current value from the actual source of truth.
2. Display the value accurately.
3. Apply changes through the existing supported mechanism.
4. Reflect success only after the change is applied.
5. Show a clear error if the operation fails.
6. Avoid duplicate requests and inconsistent UI state.

Potential setting categories, only if supported:
- Appearance: theme or motion preference.
- Voice & interaction: existing input/output or interaction preferences.
- Privacy & data: real supported controls.
- Application: read-only version/build information or real preferences.

Do not add speculative controls for microphone sensitivity, wake word, TTS voice, provider selection, data retention, cloud sync, telemetry, or API keys unless they are implemented and safely configurable in the current app.

## 7. Local persistence and privacy

- Inspect the project's current persistence mechanism before choosing one.
- Do not introduce localStorage, a new settings file, a database table, or a settings library solely to make the page look functional without first checking the existing architecture.
- If a preference is already persisted through Tauri/backend configuration, use that path.
- If a setting has no persistence mechanism, do not silently create a new one in this phase.
- Never display credential values in profile/settings screens.
- Do not log secrets or sensitive profile data.
- Avoid sending profile data to external services unless an existing feature explicitly requires it.

If there are no editable profile fields or configurable settings in the current repository, a small read-only profile/application-information surface is preferable to fake controls.

## 8. Visual language

Reuse the established Poiesis design system:
- Void / near-black base.
- Graphite and steel surfaces.
- Fine frame borders and angular/chamfered primary panels.
- Signal yellow for selected navigation, focus, and primary actions.
- Existing typography tokens and installed icon library.
- Restrained motion with reduced-motion support.
- Clear visual grouping and enough spacing for readable labels.

Profile:
- Calm, personal, minimal.
- Do not use the Agent Roster card style as if the user were another agent.
- Use a neutral avatar if no image exists.

Settings:
- Prefer grouped rows with a concise title, explanatory subtitle, and control only when real.
- Distinguish a toggle from a navigation action or read-only value.
- Avoid fake switches and decorative toggles.
- Confirm potentially disruptive changes when the existing app's behavior requires it.

## 9. Component boundaries

Adapt to existing architecture; reuse current shell and state/service patterns.

Suggested responsibilities:
- `UserProfilePage`: profile surface and supported identity information.
- `SettingsPage`: grouped preferences and application information.
- `SettingsSection`: consistent heading and grouping for settings that exist.
- `SettingRow`: label, explanation, and real control or read-only value.
- Existing profile/settings service: authoritative read/update behavior where available.

Do not introduce a new router, state store, persistence library, authentication system, or profile database in this phase. Use existing navigation callbacks and typed state.

## 10. Implementation boundaries — do not do these in Phase 7

Do not:
- Add login, registration, cloud sync, billing, subscription management, or account security flows.
- Create a new profile database/table or authentication service.
- Add avatar upload/cloud storage or connected-service OAuth flows.
- Add settings that do not change actual application behavior.
- Store secrets in UI state or display API keys/tokens.
- Add a new persistence layer without approval.
- Redesign the global shell, radial navigation, Chat, Agent Roster, Memory, or Calendar.
- Implement activation sequence or Skin editor.
- Add dependencies without explaining the need and receiving approval.
- Claim that a preference is saved if the code does not persist it.

## 11. Acceptance checklist

- [ ] Profile and Settings are accessible outside the radial menu.
- [ ] Both surfaces have an obvious return path.
- [ ] User identity is based on a real source or shown as unconfigured/local.
- [ ] Avatar is real or a neutral placeholder.
- [ ] Connected services are listed only if actual integrations exist.
- [ ] Every interactive setting maps to a real supported behavior.
- [ ] Persistence is accurately described; no false “saved” claims.
- [ ] Unsupported features are omitted or clearly unavailable.
- [ ] Secrets and tokens are never displayed.
- [ ] Opening Profile/Settings does not change agent or voice state.
- [ ] Layout works at 420 × 640 and expanded desktop size.
- [ ] Keyboard navigation, labels, visible focus, and reduced motion are handled.
- [ ] Existing tests/type checks/lint/build pass, or failures are reported.
- [ ] No new auth/profile backend or unrelated feature was implemented.

## 12. Required coding-AI report

After implementation, ask the coding AI to report:
1. Files changed and component boundaries.
2. Which profile data source exists and how missing identity is represented.
3. Which connected services are actually implemented.
4. Inventory of settings: persisted, session-only, informational, and unavailable.
5. Persistence paths used and any limitations.
6. Confirmation that no secrets are exposed.
7. Responsive behavior at 420 × 640 and expanded desktop size.
8. Tests, type checks, lint, and build results.
9. Confirmation that it stopped after Phase 7.

## 13. Ready-to-copy implementation prompt

> Implement **Poiesis Phase 7 — User Profile & Settings Visual Foundation** using `poiesis_phase7_visual_foundation.md`.
>
> Inspect the approved Phase 1–6 implementations and read the design system, UI architecture, wireframes, and all prior phase foundation documents before editing.
>
> Build only the User Profile and Settings surfaces. Profile and Settings must remain outside the radial navigation wheel and be reachable from the established shell/top bar. Keep User Profile, Agent, and Skin as separate concepts.
>
> Audit the current repository before creating controls. The existing audit found no user profile table or authentication service. Verify whether that is still true. Show a real profile source if available; otherwise show a neutral local/unconfigured state. List connected services only when actual integrations exist. Do not invent account sync, sign-in, billing, or service connection states.
>
> Audit current preferences and classify them as persisted, session-only, informational, or unimplemented. Every active control must change a real supported setting. Reuse existing persistence and service mechanisms; do not introduce a new profile database, auth system, or persistence layer in this phase. Never display secrets or tokens.
>
> Reuse the existing design system, shell, icons, navigation, and state conventions. Do not install dependencies without explaining the need and receiving approval. Do not implement a Skin editor, new connected-service integrations, activation sequence, or later-phase features.
>
> Ensure responsive behavior at the default 420 × 640 window and expanded desktop size, accessible controls, visible focus, and reduced-motion support. Run relevant tests, type checks, lint, and build.
>
> Report changed files, profile source, actual integrations, settings inventory and persistence, responsive behavior, test results, and gaps. Stop after Phase 7 and wait for review.
