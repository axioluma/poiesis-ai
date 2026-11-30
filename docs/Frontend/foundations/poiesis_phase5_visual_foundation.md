# Poiesis Phase 5 — Memory Workspace Visual Foundation
**Version:** 1.0  
**Date:** 2026-10-29  
**Status:** Implementation specification for Phase 5

## 1. Phase 5 objective

Implement the **Memory workspace**: a clear, trustworthy interface for inspecting, searching, and deleting memories that Poiesis actually stores.

Memory is foundational to Poiesis feeling context-aware, but the interface must be honest about what the current backend supports. The known V1.1 API supports listing memories, searching through a query parameter, and deleting memories. It does not currently expose edit or pin endpoints according to the existing audit. Verify the current repository before implementation.

This phase must not invent memory editing, pinning, memory categories, graph relationships, memory importance scores, automatic extraction states, or persistence guarantees that the backend does not provide.

## 2. Required inputs and source of truth

Before editing, inspect:
- The approved Phase 1 implementation and design tokens.
- The approved Phase 2 radial navigation.
- The approved Phase 3 Chat experience.
- The approved Phase 4 Agent Roster.
- `poiesis_design_system.md`
- `poiesis_ui_system_architecture.md`
- `poiesis_ui_wireframes.md`
- `poiesis_phase1_visual_foundation.md`
- `poiesis_phase2_visual_foundation.md`
- `poiesis_phase3_visual_foundation.md`
- `poiesis_phase4_visual_foundation.md`
- Existing memory API/service code, memory data models, search/query behavior, delete flow, and any confirmation-dialog patterns.

The existing repository is authoritative. Verify the memory API's response shape, supported query parameters, identifiers required for deletion, and current error behavior before building UI. If an endpoint or behavior described here is absent or has changed, document the discrepancy and implement only what the current code supports.

If earlier phases are incomplete or the component contracts differ, report the mismatch and propose the smallest safe adaptation before editing.

## 3. Experience principles

- **Trust over spectacle:** memory should feel like a precise personal knowledge interface, not a fake brain visualization.
- **Readable and inspectable:** users can understand what is stored without decorative noise.
- **Search first:** provide a clear way to find existing memories.
- **Destructive actions are deliberate:** deletion requires clear intent and honest success/failure feedback.
- **Source-grounded labels:** display only metadata actually returned by the backend.
- **Design continuity:** reuse Phase 1 graphite surfaces, signal accent, typography, angular frames, and restrained motion.
- **No invented intelligence:** do not imply that memory is editable, pinned, linked, categorized, or automatically updating unless confirmed by implementation.

## 4. Workspace layout

### Expanded desktop layout

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ POIESIS                                        SYSTEM STATUS [Profile] [⚙] │
├────────────────────────────────────────────────────────────────────────────┤
│ MEMORY                                                                      │
│ Inspect and search what Poiesis remembers.                                  │
├────────────────────────────────────────────────────────────────────────────┤
│ [ Search memories............................................. ] [Clear]    │
├──────────────────────────────────────────────┬─────────────────────────────┤
│ MEMORY LIST                                  │ MEMORY DETAILS              │
│                                              │                             │
│ ┌──────────────────────────────────────────┐ │ Selected memory text        │
│ │ Memory content preview                   │ │                             │
│ │ Available metadata only                  │ │ Available metadata only     │
│ └──────────────────────────────────────────┘ │                             │
│ ┌──────────────────────────────────────────┐ │ [Delete memory]             │
│ │ Memory content preview                   │ │                             │
│ └──────────────────────────────────────────┘ │                             │
│                                              │                             │
└──────────────────────────────────────────────┴─────────────────────────────┘
```

- Use the established global shell and navigation.
- Provide a page title, short description, and search control.
- Use a list-first layout with a selected-memory detail region on wide screens.
- On narrow windows, use a single-column list and show details in a compact panel or selected-memory view.
- Keep search and list scrolling usable at 420 × 640.
- Do not create fake memory cards to make the workspace appear populated.

## 5. Memory list

Each memory item should display:
- A readable preview of the actual stored content.
- A selected state when chosen.
- Metadata only if it is present in the API response and its meaning is clear.

Do not assume every memory has a category, timestamp, source, confidence score, agent owner, or importance value. If these fields are absent, omit them rather than showing placeholders that look like real data.

Long memory content may be truncated in the list, but selecting the item should allow the user to inspect the full content returned by the backend.

### Empty states

Support these states distinctly:
- **No memories exist:** explain that there are no stored memories available.
- **No search matches:** explain that the query found no results and provide a clear way to clear the search.
- **Loading:** use a restrained loading state tied to the actual request.
- **Error:** show a concise error and a retry path where safe.

Do not treat a failed API request as an empty memory store.

## 6. Search behavior

- Use the existing memory query parameter and service method.
- Verify whether search is substring, semantic, or another kind of match; do not label it “semantic search” unless the backend actually performs semantic retrieval.
- Keep the query visible while results load and when no matches are found.
- Debounce requests only if appropriate for the existing API and project conventions; avoid adding a dependency.
- Prevent stale search responses from overwriting newer results. Use an existing request-cancellation or request-order pattern where available.
- A clear action empties the query and reloads the default memory list.
- Do not fabricate search suggestions or suggested memories.

## 7. Memory detail panel

When a memory is selected:
- Display its full content as returned by the backend.
- Show only metadata supported by the response schema.
- Provide a clearly labeled delete action if the memory has a valid identifier and the backend supports deletion.
- If no item is selected, show a neutral instruction such as “Select a memory to inspect it.”
- On narrow windows, preserve an obvious way to return to the list.

Do not add edit, pin, merge, export, share, relationship graph, or “why Poiesis remembered this” actions in this phase unless those capabilities are already implemented and confirmed. If the user expects one of these features, list it as a future capability rather than making a nonfunctional button.

## 8. Deletion flow

Deletion is destructive and must be deliberate:
1. User selects a memory.
2. User activates Delete.
3. Show a confirmation step naming the action clearly. Use the project's existing dialog/confirmation pattern if available.
4. Only proceed after explicit confirmation.
5. Call the existing delete API using the actual memory identifier.
6. On success, remove the deleted memory from the visible list and clear or update the detail selection.
7. On failure, keep the memory visible and show an honest error.
8. Prevent repeated delete requests while one is pending.

Do not claim deletion succeeded before the backend confirms it. If the project has no confirmation component, implement a small accessible confirmation dialog consistent with existing patterns; do not add a UI dependency just for this.

## 9. Visual language

Reuse the approved design system:
- Void / near-black base.
- Graphite / steel panel surfaces.
- Fine frame borders and clipped primary-panel corners.
- Signal yellow for focus, selection, and primary actions.
- Existing typography tokens.
- Minimal, purposeful icons from the installed icon library.
- Restrained animation with reduced-motion support.

Memory list cards should prioritize text legibility:
- Use a strong content preview and subtle selected frame.
- Avoid large icons that compete with memory content.
- Use a technical label only when the underlying data justifies it.
- Avoid decorative neural networks, brain scans, or moving nodes that imply a graph or inference process that does not exist.

Deletion should use a clear warning treatment, but avoid making the entire page red. The confirm action should be visually distinct from cancel.

## 10. State and component boundaries

Adapt to the current architecture and reuse existing state/service layers. Do not create duplicate state stores.

Suggested responsibilities:
- `MemoryPage`: workspace composition and page-level loading/error states.
- `MemorySearch`: controlled query and clear action.
- `MemoryList`: results, empty states, and selected item.
- `MemoryListItem`: content preview and selected treatment.
- `MemoryDetails`: full selected content and supported metadata.
- `DeleteMemoryDialog`: confirmation and pending/error state.
- Existing memory service/state: list, search, and delete operations.

Keep types aligned with the real API response. If the current API uses a different data model, follow that model rather than imposing an invented schema.

## 11. Implementation boundaries — do not do these in Phase 5

Do not:
- Add memory editing or pinning without backend support.
- Add vector search, embeddings, a graph database, or memory clustering.
- Add memory categories, tags, importance/confidence scores, or timestamps unless supplied by the API.
- Add memory creation or extraction controls unless implemented already.
- Add fake memories, fabricated metadata, or mock telemetry in production UI.
- Change backend endpoints or memory semantics.
- Redesign the global shell, radial navigation, Chat, or Agent Roster.
- Implement Calendar, Profile, Settings, activation sequence, or Skin editor.
- Add dependencies without explaining the need and receiving approval.
- Change the backend's memory deletion behavior.

If the current API lacks an essential capability, document the gap. Do not silently extend scope to implement it.

## 12. Acceptance checklist

- [ ] Memory workspace opens from the existing navigation / radial Memory item.
- [ ] Default list uses real memory API data.
- [ ] Search uses the current supported query behavior.
- [ ] Stale search results do not replace newer results.
- [ ] Empty store, no matches, loading, and error are distinct states.
- [ ] Selected memory displays full returned content.
- [ ] Metadata is displayed only when actually present.
- [ ] Delete requires explicit confirmation.
- [ ] Successful deletion updates the list only after backend confirmation.
- [ ] Failed deletion leaves the memory visible and shows an error.
- [ ] No edit/pin/graph/category features are implied without support.
- [ ] Layout works at 420 × 640 and expanded desktop sizes.
- [ ] Keyboard, focus, dialog accessibility, and reduced motion are handled.
- [ ] Existing tests/type checks/lint/build pass, or failures are clearly reported.
- [ ] No later-phase workspace or backend feature was implemented.

## 13. Required coding-AI report

After implementation, ask the coding AI to report:
1. Files changed and component boundaries.
2. Actual memory response schema and supported metadata.
3. Exact search semantics and query behavior.
4. How stale requests are prevented from overwriting current results.
5. How deletion confirmation and API failure are handled.
6. Responsive behavior at 420 × 640 and expanded desktop size.
7. Tests, type checks, lint, and build results.
8. Missing backend capabilities or unresolved questions.
9. Confirmation that it stopped after Phase 5.

## 14. Ready-to-copy implementation prompt

> Implement **Poiesis Phase 5 — Memory Workspace Visual Foundation** using `poiesis_phase5_visual_foundation.md`.
>
> Inspect the approved Phase 1–4 implementations and read the design system, UI architecture, wireframes, and all prior phase foundation documents before editing.
>
> Build the Memory workspace only. Use the existing memory list/search/delete API and verify the real response schema, identifiers, query behavior, and error handling before implementing UI. The current audit indicates list, query-based search, and delete are supported, while edit and pin are not; verify this against the current repository.
>
> Show actual stored memories only. Render only metadata the API really returns. Distinguish no memories, no search results, loading, and API failure. Prevent stale search responses from replacing current results. Deletion must require explicit confirmation and update the UI only after backend success.
>
> Reuse the established design tokens, navigation, API/service patterns, icon library, and existing components. Do not install dependencies without explaining the need and receiving approval. Do not add edit, pin, graph visualization, tags, fake metadata, memory creation, new endpoints, Calendar, Profile, Settings, or any later-phase feature.
>
> Ensure responsive behavior at the default 420 × 640 window and expanded desktop size, with accessible search, selection, dialog, keyboard focus, and reduced-motion support. Run relevant tests, type checks, lint, and build.
>
> Report changed files, actual API schema/search semantics, stale-request handling, deletion flow, responsive behavior, test results, and gaps. Stop after Phase 5 and wait for review.
