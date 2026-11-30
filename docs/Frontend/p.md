These documents define the intended visual design and UI architecture and wire frame. Treat them as product specifications, but verify all technical assumptions against the existing repository.

Your task

Inspect and analyze the current repository. Do not implement the UI yet.

1. Inspect the existing application

Identify the frontend framework, desktop framework, backend, and current architecture.

Locate the current entry points, routing, components, styles, and design tokens.

Identify existing voice, agent, skin, memory, task, permission, and notification integrations.

Determine which existing components can be reused.

2. Compare the repository with the design documents

Identify:

Requirements already implemented.

Requirements partially implemented.

Missing functionality.

Conflicts with the current architecture.

Features that depend on backend work.

Features that can be implemented independently in the frontend.

3. Propose the UI architecture

Recommend a component structure and state-management approach that fit the existing codebase.

Account for:

Activation screen and opening animation.

Hexagonal AI Core and Skin animations.

Executive Supervisor and Personal Operations Specialist.

Agent Roster with selected, available, and locked states.

Traditional chat and agent activity.

Calendar, tasks, and routines.

Memory management.

Settings and system status.

Notifications, system tray, and floating widget.

Do not assume that every feature requires a new component, dependency, service, or state store.

4. Identify backend integration requirements

For each existing capability, identify the actual API, event, or interface available in the repository. If something does not exist, mark it as missing instead of inventing an endpoint or pretending it is implemented.

Keep backend permissions and business logic authoritative.

5. Produce an implementation plan

Break the work into small, testable phases. For each phase, specify:

Files or components likely to change.

Dependencies.

Acceptance criteria.

Tests required.

Risks and unresolved decisions.

Prioritize the activation experience, AI Core, and Home screen before secondary screens.

Constraints

Preserve the existing V1.1 functionality.

Do not rewrite the application or replace its framework without a justified reason.

Do not change backend behavior during this audit.

Do not install dependencies or modify source files during this phase.

Do not implement the entire UI in one pass.

Reuse existing functionality wherever practical.

Flag contradictions between the design documents and actual code.

Deliverable

Return a repository-grounded audit, a list of unresolved decisions, and a phased implementation plan.

Stop after presenting the findings. Wait for my approval before making code changes.