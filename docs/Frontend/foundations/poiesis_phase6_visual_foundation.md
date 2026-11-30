# Poiesis Phase 6 — Calendar Workspace Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Implementation specification for Phase 6

## 1. Phase 6 objective

Implement the **Calendar workspace** as a unified view of the task, schedule, and reminder data that Poiesis already supports.

This workspace should help users understand what is due, what is scheduled, and which reminders are still pending. It must remain grounded in the current V1.1 backend. The known API supports listing tasks, schedules, and reminders; completing tasks and reminders; and deleting supported records. The current audit found no direct `POST /tasks` endpoint, so do not invent a task-creation API or imply that the UI can create tasks directly unless the repository now confirms a supported path.

This phase is a calendar/task workspace UI and existing-contract integration task. It does not introduce a new scheduling engine, recurring-event editor, drag-and-drop calendar, notification service, or backend endpoint.

## 2. Required inputs and source of truth

Before editing, inspect:
- The approved Phase 1 implementation and design tokens.
- The approved Phase 2 radial navigation.
- The approved Phase 3 Expanded Chat implementation.
- The approved Phase 4 Agent Roster.
- The approved Phase 5 Memory workspace.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- All prior phase visual-foundation documents.
- Existing task, schedule, and reminder API/service code, model types, date/time formats, completion/deletion behavior, and any confirmation components.

The repository is authoritative. Verify the current API response schemas, identifier fields, timezone conventions, date/time parsing, and supported actions before implementing. If the actual contracts differ from this document, report the difference and implement only the behavior supported by the current code.

If earlier phases are incomplete or navigation/state contracts differ, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Experience principles

- **One useful overview:** tasks, schedules, and reminders share a workspace but remain distinguishable.
- **Clarity over calendar theatrics:** the default view should make upcoming work easy to scan.
- **Truthful time:** never invent dates, timezones, recurrence rules, or overdue status from ambiguous data.
- **Safe actions:** completion and deletion reflect actual backend results.
- **No false creation controls:** do not show a working “Add task” flow unless a confirmed creation path exists.
- **Design continuity:** reuse Phase 1 graphite surfaces, signal accent, typography, angular frames, and restrained motion.
- **Responsive first:** the default 420 × 640 Tauri window must remain readable.

## 4. Workspace structure

### Default view

Use an agenda-first layout rather than a large month grid. An agenda is more useful at the current small desktop-window size and can represent tasks, schedules, and reminders without implying unsupported calendar features.

```text
┌───────────────────────────────────────────────────────────────────────────┐
│ POIESIS                                     SYSTEM STATUS [Profile] [⚙]  │
├───────────────────────────────────────────────────────────────────────────┤
│ CALENDAR                                                                   │
│ Tasks, schedules, and reminders in one place.                              │
├───────────────────────────────────────────────────────────────────────────┤
│ [ All ] [ Tasks ] [ Schedules ] [ Reminders ]      [ Refresh ]             │
├───────────────────────────────────────────────────────────────────────────┤
│ UPCOMING / CURRENT LIST                                                    │
│                                                                           │
│ TODAY (only if local date can be established safely)                       │
│ ┌───────────────────────────────────────────────────────────────────────┐ │
│ │ Task title / reminder text / schedule label                           │ │
│ │ Date/time only when supplied and parsed reliably                      │ │
│ │ Type label                 [Complete] [More / Delete if supported]    │ │
│ └───────────────────────────────────────────────────────────────────────┘ │
│                                                                           │
│ NEXT                                                                       │
│ ┌───────────────────────────────────────────────────────────────────────┐ │
│ │ Another real record                                                   │ │
│ └───────────────────────────────────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────────────────────┘
```

- Use the existing global shell and navigation.
- The main view is a vertically scrollable agenda/list.
- Filters let the user focus on All, Tasks, Schedules, or Reminders.
- Use compact type labels and consistent iconography to distinguish record types.
- Add date grouping only when date/time values and timezone semantics are reliable.
- On narrow screens, use a single column and avoid a month grid that compresses content.

## 5. Data normalization and record identity

Tasks, schedules, and reminders may have different schemas. Do not force them into a shared model that loses source-specific fields.

Create a small typed presentation adapter only if needed:
- `kind`: task, schedule, or reminder.
- `id`: actual identifier from the source record.
- `title` or display text: actual source field.
- `date/time`: only when the source provides a reliable value.
- `status`: only when supported by the record.
- `sourceRecord`: retain the original typed record or enough information to call the correct API.

The UI must preserve the distinction between task, schedule, and reminder so that an action cannot accidentally call the wrong endpoint or apply task semantics to a reminder.

Do not invent fields such as priority, duration, recurrence, owner, completion percentage, or category. If the source schema does not contain a value, omit it.

## 6. Filters, sorting, and grouping

- `All` shows supported records from all three sources.
- `Tasks`, `Schedules`, and `Reminders` show only their respective types.
- Keep the active filter visibly selected and accessible.
- Sort by dates only if the backend provides parseable dates/times with understood timezone semantics.
- If dates are missing or ambiguous, show records in a sensible stable order and do not label them “Today,” “Overdue,” or “Tomorrow.”
- If completion status is available, completed items may be separated or filtered using existing product conventions. Do not invent a status field.
- A refresh action may re-fetch data from the existing endpoints. It must show actual loading/error state and avoid duplicate concurrent refreshes.
- Do not add search unless the current APIs support useful filtering or a client-side search is appropriate for the actual loaded records. Search is optional and should not delay the core workspace.

## 7. Record cards and supported actions

### Task records
- Show the actual task title/text.
- Show a completion action only if the task API supports completion.
- Use the existing task-completion endpoint and actual task identifier.
- On success, update the UI from the response or refresh authoritative data.
- On failure, keep the record unchanged and show a recoverable error.

### Schedule records
- Show actual schedule text and reliable date/time information if available.
- Do not add a completion action unless the current backend explicitly supports it.
- Use delete only if it is a supported and meaningful action for that schedule record; require confirmation for destructive deletion.
- Do not infer recurrence from a repeating-looking label.

### Reminder records
- Show actual reminder text and reliable due time if available.
- Show a completion action only if supported by the reminder API.
- Use the correct reminder identifier and endpoint.
- Handle delete only if supported, with confirmation.

### Action placement
- Keep the primary action visible and predictable.
- Secondary destructive actions should be in a small menu or details area if an existing menu pattern is available.
- Do not put nested interactive controls inside a single large clickable card.
- Avoid actions that look active but do nothing.

## 8. Task creation limitation

The existing audit found no direct `POST /tasks` endpoint. Verify whether the current code has since added a supported creation flow.

If no direct creation mechanism exists:
- Do not display a working `+ Add task` or task-creation dialog.
- Do not make a form that silently fails or writes directly to a database.
- If useful, explain in a subtle, non-blocking note that tasks can currently be added through the supported Poiesis assistant workflow, but only if the actual app confirms that path works.
- Do not create schedules or reminders through unsupported endpoints.

If the current assistant workflow is the only supported creation route, keep that action separate from this phase's read/complete/delete workspace and document it clearly. Do not modify Chat to implement this.

## 9. Date and timezone rules

Date handling is easy to get wrong and must be verified before display:
- Inspect the actual API formats and determine whether timestamps include timezone offsets or are local-naive values.
- Do not append a timezone or reinterpret a timestamp without evidence.
- Use the app's existing date/time formatting utilities if available.
- Display dates in a consistent, readable format.
- Only use labels such as `Today`, `Tomorrow`, or `Overdue` when the current local date and record timezone can be established safely.
- Do not build a recurring calendar engine or infer recurrence from descriptions.
- If a date cannot be parsed reliably, display the source value carefully or omit the date label rather than crashing or fabricating a conversion.

## 10. Loading, empty, and error states

Support these states distinctly:
- **Loading:** at least one supported list request is in progress.
- **Loaded with records:** display actual records.
- **Empty filter:** no records exist for the selected type.
- **Partial failure:** if one source fails but others succeed, show available records and a clear warning that one section could not be loaded, if the current architecture allows it.
- **Total failure:** show a concise error and retry action; do not show this as an empty calendar.
- **Action pending:** disable the specific action being processed, not the entire workspace.
- **Action failure:** preserve the record and show a clear error.
- **Deletion confirmation:** name the type/title where safe and explain the action.

Do not fill empty states with sample tasks or fake schedules.

## 11. Visual language

Reuse the established Poiesis design system:
- Void / near-black background.
- Graphite and steel surfaces.
- Fine frame borders and angular/chamfered panel details.
- Signal yellow for current filter, focus, and primary actions.
- Existing typography tokens and installed icon library.
- Minimal, purposeful record-type markers.
- Restrained motion and reduced-motion support.

Record type differentiation:
- Use both icon/marker and explicit text labels such as `TASK`, `SCHEDULE`, and `REMINDER`.
- Do not rely on color alone.
- Keep all text readable; do not dim incomplete or future records until they are nearly invisible.
- Use warning color only for genuinely meaningful states, such as a confirmed action failure—not as decorative red UI.
- Avoid fake timeline graphs, artificial workload meters, and decorative clocks with no functional meaning.

## 12. Component boundaries

Adapt to the current app and reuse existing API/service layers.

Suggested responsibilities:
- `CalendarPage`: workspace layout, source loading, filter state.
- `CalendarFilterBar`: All / Tasks / Schedules / Reminders selection.
- `AgendaList`: grouped or stable list of normalized presentation items.
- `AgendaItem`: record display and supported actions.
- `RecordDetails` or existing dialog: optional expanded record details.
- `ConfirmRecordDelete`: accessible confirmation for destructive deletion.
- Existing task/schedule/reminder services: authoritative API operations.

Avoid creating a new global store, router, calendar dependency, or date library unless the current code demonstrably needs it and approval is obtained. Prefer existing date utilities.

## 13. Implementation boundaries — do not do these in Phase 6

Do not:
- Add new backend endpoints or change task/schedule/reminder semantics.
- Add task creation unless a confirmed supported creation path exists.
- Add recurring-event creation/editing, drag-and-drop scheduling, month/week grid, or notification configuration.
- Invent dates, timezones, recurrence, status, priorities, or metrics.
- Write directly to the database from the UI.
- Add fake sample records in the real product UI.
- Implement Profile, Settings, activation sequence, Skin editor, or future agents.
- Redesign Home, radial navigation, Chat, Agent Roster, or Memory.
- Add dependencies without explaining the need and receiving approval.
- Silently swallow partial source failures.

Document backend gaps instead of silently broadening scope.

## 14. Acceptance checklist

- [ ] Calendar workspace opens from the existing navigation / radial Calendar item.
- [ ] Tasks, schedules, and reminders load from their actual supported endpoints.
- [ ] Each record retains its correct source type and identifier.
- [ ] All / Tasks / Schedules / Reminders filters work.
- [ ] Dates and times are displayed only with verified parsing/timezone behavior.
- [ ] Completion calls the correct task/reminder endpoint and updates only after success.
- [ ] Schedule actions reflect only confirmed backend capabilities.
- [ ] Deletion requires confirmation and uses the correct source endpoint.
- [ ] Loading, empty, partial-failure, total-failure, and action-pending states are clear.
- [ ] No fake records, unsupported add buttons, or fabricated metadata appear.
- [ ] Layout works at 420 × 640 and expanded desktop size.
- [ ] Keyboard navigation, focus, labels, dialog accessibility, and reduced motion are handled.
- [ ] Existing tests/type checks/lint/build pass, or failures are clearly reported.
- [ ] No later-phase workspace or backend feature was implemented.

## 15. Required coding-AI report

After implementation, ask the coding AI to report:
1. Files changed and component boundaries.
2. Actual response schemas and endpoints used for tasks, schedules, and reminders.
3. How records are normalized without losing their source identity.
4. Date/time and timezone handling.
5. Which actions are supported for each record type.
6. How task creation is handled given the current backend contract.
7. Loading, partial failure, deletion, and completion behavior.
8. Responsive behavior at 420 × 640 and expanded desktop.
9. Tests, type checks, lint, and build results.
10. Confirmation that it stopped after Phase 6.

## 16. Ready-to-copy implementation prompt

> Implement **Poiesis Phase 6 — Calendar Workspace Visual Foundation** using `poiesis_phase6_visual_foundation.md`.
>
> Before editing, inspect the approved Phase 1–5 implementations and read the design system, UI architecture, wireframes, and all earlier phase foundation documents.
>
> Build the Calendar workspace only. Use an agenda-first, responsive layout with All / Tasks / Schedules / Reminders filters. Inspect the actual task, schedule, and reminder API schemas, identifiers, date formats, timezone semantics, and supported actions before wiring the UI. Preserve each record's source type so actions call the correct endpoint.
>
> The current audit indicates list, task completion/deletion, schedule listing/deletion, and reminder completion/deletion support, but no direct `POST /tasks` endpoint. Verify this against the current repository. Do not add unsupported task creation or show buttons that cannot work. Do not write directly to the database.
>
> Display only real records and metadata. Do not invent dates, timezone conversions, recurrence, priorities, or status. Distinguish loading, empty, partial failure, total failure, and action errors. Update completion/deletion state only after backend success; require confirmation for destructive actions.
>
> Reuse existing design tokens, navigation, API/service patterns, date utilities, icons, and components. Do not install dependencies without explaining the need and receiving approval. Do not implement a month-grid calendar, drag-and-drop scheduling, notification configuration, new endpoints, or later-phase workspaces.
>
> Ensure readable behavior at the default 420 × 640 window and expanded desktop size. Support keyboard navigation, visible focus, accessible filters/dialogs, and reduced motion. Run relevant tests, type checks, lint, and build.
>
> Report changed files, actual API contracts, supported actions, date/time handling, task creation limitations, responsive behavior, test results, and unresolved gaps. Stop after Phase 6 and wait for review.
