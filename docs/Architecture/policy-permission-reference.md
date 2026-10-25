# Policy & Permission Complete Reference

**Version:** V1.2  
**Source files:** `src/poiesis/policy/permissions.py`, `src/poiesis/policy/policy_engine.py`, `src/poiesis/policy/models.py`

---

## 1. Four-Tier Permission System

```mermaid
flowchart LR
    T1["Tier 1 — Low Risk\nSilent execution\nNo feedback"]
    T2["Tier 2 — Medium Risk\nExecute immediately\n+ voice confirmation"]
    T3["Tier 3 — High Risk\nBlock until explicit\nverbal or UI confirmation"]
    T4["Tier 4 — Critical\nStrong confirmation\n(typed yes or GUI click)"]

    T1 --> T2 --> T3 --> T4
```

| Tier | IntEnum Value | Risk Level | Execution | Feedback | `FeedbackMode` |
|---|---|---|---|---|---|
| **Tier 1** | `1` | Low | Immediate, silent | None | `SILENT` |
| **Tier 2** | `2` | Medium | Immediate | Brief voice confirmation (`"Done."`) | `VOICE_FEEDBACK` |
| **Tier 3** | `3` | High | **Blocked** — waits for confirmation | Spoken or UI confirmation prompt | `CONFIRMATION` |
| **Tier 4** | `4` | Critical | **Blocked** — strong confirmation | Typed "yes" or GUI button click | `STRONG_CONFIRMATION` |

### `PermissionTier` (from `models.py`)

```python
class PermissionTier(IntEnum):
    TIER_1 = 1  # Low Risk: silent reads
    TIER_2 = 2  # Medium Risk: single writes + voice ack
    TIER_3 = 3  # High Risk: explicit confirmation required
    TIER_4 = 4  # Very High Risk: strong confirmation (clear_database, financial ops)
```

### `FeedbackMode` (from `permissions.py`)

```python
class FeedbackMode(str, Enum):
    SILENT = "silent"
    VOICE_FEEDBACK = "voice_feedback"
    CONFIRMATION = "confirmation"
    STRONG_CONFIRMATION = "strong_confirmation"
```

> [!IMPORTANT]
> **V1.2 Bug:** `FeedbackMode` is fully defined in code but **not wired to any TTS or UI consumer**. It is computed in `PermissionAssessment` but no downstream code reads `.feedback_mode` to decide how to respond. Wiring this is V1.2 Phase 8 (Policy hardening).

---

## 2. Tool-to-Tier Registry

Every tool must have an assigned tier. The `PermissionEvaluator` infers tier from naming conventions if a tool does not declare one explicitly.

### System & Hardware Tools (Tier 1 by default — reads)

| Tool | Tier | Notes |
|---|---|---|
| `get_volume` | 1 | Read |
| `get_brightness` | 1 | Read |
| `get_battery` | 1 | Read |
| `get_wifi_status` | 1 | Read |
| `get_system_info` | 1 | Read |
| `set_volume` | 2 | Single write, reversible |
| `set_brightness` | 2 | Single write, reversible |
| `mute_audio` | 2 | Immediately reversible |
| `take_screenshot` | 2 | Capture only — not destructive |
| `launch_app` | 2 | Reversible by user |

### Task & Todo Tools

| Tool | Tier | Notes |
|---|---|---|
| `get_tasks` / `list_tasks` / `get_task` | 1 | Reads |
| `create_task` | 2 | Single create — undoable |
| `update_task` | 2 | Single update — undoable |
| `complete_task` | 2 | State change — undoable |
| `delete_task` (single) | 2 | Executes immediately + `offer_verbal_undo=True` |
| `delete_task` (bulk / `all=True`) | 3 | Escalated — requires explicit confirmation |

### Reminder Tools

| Tool | Tier | Notes |
|---|---|---|
| `get_reminders` / `list_reminders` | 1 | Reads |
| `create_reminder` | 2 | Undoable |
| `update_reminder` | 2 | Undoable |
| `mark_reminder_done` | 2 | Undoable |
| `delete_reminder` (single) | 2 | `offer_verbal_undo=True` |
| `delete_reminder` (bulk) | 3 | Confirmation required |

### Calendar & Event Tools

| Tool | Tier | Notes |
|---|---|---|
| `get_calendar` / `list_events` | 1 | Reads |
| `create_event` | 2 | Undoable |
| `update_event` | 2 | Undoable |
| `delete_event` (single) | 2 | `offer_verbal_undo=True` |
| `delete_event` (bulk) | 3 | Confirmation required |

### Routine Tools

| Tool | Tier | Notes |
|---|---|---|
| `get_routines` / `list_routines` | 1 | Reads |
| `create_routine` | 2 | Undoable |
| `update_routine` | 2 | Undoable |
| `delete_routine` (single) | 2 | `offer_verbal_undo=True` |
| `delete_routine` (bulk) | 3 | Confirmation required |

### Email Tools

| Tool | Tier | Notes |
|---|---|---|
| `search_email` / `read_email` / `list_email_drafts` | 1 | Reads |
| `compose_email` / `draft_email` | 2 | Writes draft only — does not send |
| `send_email` | 3 | External irreversible action — always Tier 3. Cannot be undone once sent. |
| `discard_draft` | 2 | Undoable (can recreate draft) |

### Memory Tools

| Tool | Tier | Notes |
|---|---|---|
| `recall_memory` / `list_memories` | 1 | Reads |
| `store_memory` / `store_preference` | 2 | Undoable |
| `delete_memory` (single) | 2 | `offer_verbal_undo=True` |
| `delete_memory` (bulk) | 3 | Confirmation required |

### Future / High-Impact Tools (V1.2+)

| Tool | Tier | Notes |
|---|---|---|
| `install_integration` | 3 | System change — confirmation required |
| `uninstall_integration` | 3 | Reversible but impactful |
| `enable_integration` / `disable_integration` | 2 | Reversible state toggle |
| `clear_all_tasks` | 4 | Destructive — strong confirmation |
| `reset_user_data` | 4 | Catastrophic — strong confirmation |

---

## 3. Bulk Scope Escalation

`PermissionEvaluator.is_bulk_scope()` detects bulk operations and escalates Tier 2 → Tier 3:

**Bulk triggers:**
- `args.get("all") is True`
- `args.get("bulk") is True`
- `args["task_id"]` (or `id`, `event_id`, `target`) value is one of `{"all", "*", "bulk", "everything"}`
- `args["task_ids"]` (or `ids`, `event_ids`, `targets`) is a list with `len > 1`

**Escalation rule:** Any Tier 2 tool with bulk scope → promoted to Tier 3 with confirmation prompt `"That will delete {count} {items}. Are you sure?"`.

---

## 4. `PermissionAssessment` Fields

```python
@dataclass
class PermissionAssessment:
    tier: PermissionTier
    allowed: bool                      # False = blocked until confirmed
    requires_confirmation: bool        # True = Tier 3/4
    feedback_mode: FeedbackMode        # How to communicate result (see Section 1)
    confirmation_prompt: Optional[str] # Spoken/displayed to user before execution
    offer_verbal_undo: bool = False    # True = speak "Say undo to reverse"
    verbal_response: Optional[str]     # TTS string to speak after execution
    reason: Optional[str]             # Debug reason string
```

---

## 5. `FeedbackMode` Wiring Plan (V1.2)

Currently computed but not consumed. V1.2 must wire each mode to the appropriate output:

| Mode | Required Implementation |
|---|---|
| `SILENT` | Tool executes → no TTS output; event bus gets a `ToolExecuted` event only |
| `VOICE_FEEDBACK` | Tool executes → speak `assessment.verbal_response` via TTS immediately |
| `CONFIRMATION` | Tool blocked → speak `assessment.confirmation_prompt` → wait for "yes" / "no" / UI click → execute or cancel |
| `STRONG_CONFIRMATION` | Tool blocked → show GUI confirmation dialog with typed "yes" requirement → 30s timeout → cancel if not confirmed |

**Wiring location:** `OrganizerAgent` after `PolicyEngine.evaluate_tool()` returns `PermissionAssessment`. Check `assessment.feedback_mode` and dispatch accordingly.

**Confirmation state:** The HUD already has a 30-second countdown confirmation modal. The wiring needed is: `OrganizerAgent` must emit an SSE event that triggers the HUD modal, then await the `confirmation_response` SSE event from the frontend before proceeding.

---

## 6. `_dynamic_rules` — Dead Configuration Path

> [!WARNING]
> **Dead code:** `PolicyEngine._dynamic_rules` is populated from `rules/policies.yaml` via `yaml.safe_load()` but is **never evaluated** anywhere in the engine. The attribute is set and then never read.

**V1.2 resolution — choose one:**

**Option A (Recommended):** Remove `_dynamic_rules` entirely. The static `PermissionEvaluator` already handles all tier decisions dynamically via tool naming and argument inspection. The YAML file can remain for `system_prompt_protection`, `shell_command_protection`, and `financial_protection` patterns — those ARE evaluated.

**Option B:** Implement a rule evaluator that reads `_dynamic_rules` and applies them during `evaluate_tool()`. This adds complexity; only worth it if there are runtime-configurable policy rules that can't be expressed through tool tier declarations.

Decision must be made in V1.2 Phase 8. Until then: document this as known dead code.

---

## 7. Tier 4 Implementation Roadmap

Tier 4 (`STRONG_CONFIRMATION`) is defined in the enum and returned by `PermissionEvaluator.evaluate()` but has no implementation in the HUD or the CLI REPL.

**What needs building (V1.2 or V1.3):**

| Interface | Required Behavior |
|---|---|
| HUD (Tauri) | Modal dialog that requires the user to type "yes" exactly OR click a dedicated confirmation button. 30-second auto-cancel. Cannot be dismissed with `Esc`. |
| Voice REPL | Speak the confirmation prompt → wait for "yes" spoken explicitly → if any other phrase, cancel and say "Cancelled." |
| Text REPL | Print `[CONFIRM REQUIRED] Type 'yes' to proceed:` → read stdin → execute only if input is exactly `"yes"` |

Currently only `delete_task` bulk and `send_email` reach Tier 3 in practice. Tier 4 tooling is only needed when `clear_all_tasks` or `reset_user_data` are implemented in V1.2+.

---

## 8. `offer_verbal_undo` Connection to `UndoManager`

This is the **live bug fix** for V1.2:

| Current state | `offer_verbal_undo=True` is returned in `PermissionAssessment` but nothing calls `UndoManager` |
|---|---|
| **Required in V1.2** | After a Tier 2 single-delete tool executes successfully, OrganizerAgent checks `assessment.offer_verbal_undo` → if `True`, writes an undo record via `UndoManager.record()` |

Full spec in `docs/Architecture/undo-reversibility-spec.md`.

---

## 9. Session-Level Policy State (V1.2)

In V1.2, add **session-level confirmation memory** so the user is not asked to confirm the same low-level action repeatedly:

```python
# In ExecutionContext.metadata — new field:
ctx.metadata["confirmed_this_session"] = set()  # set of tool_names confirmed this session
```

**Behavior:** If the user confirms `create_event` with a Tier 3 confirmation prompt in this session, subsequent `create_event` calls in the same session can be downgraded to Tier 2 (execute immediately).

**Scope:** Session only — never persists across restarts.

**Exceptions (always require confirmation regardless):**
- `send_email` — always Tier 3 (irreversible)
- Any bulk operation — always Tier 3
- Any Tier 4 operation — always Tier 4

---

## 10. Policy Inference — Naming Convention

`PermissionEvaluator._infer_baseline_tier()` uses this prefix-based fallback when a tool has no explicit `permission_tier` declaration:

| Prefix | Inferred Tier |
|---|---|
| `get_`, `list_`, `read_`, `search_`, `check_` | Tier 1 |
| `create_`, `add_`, `update_`, `set_`, `edit_` | Tier 2 |
| `delete_`, `remove_`, `send_`, `execute_` | Tier 3 |
| `bulk_`, `clear_`, `wipe_`, `transfer_` | Tier 4 |
| (anything else) | Tier 2 (safe default) |

All new tools SHOULD explicitly declare their `permission_tier` in their `BaseTool` subclass definition rather than relying on inference.
