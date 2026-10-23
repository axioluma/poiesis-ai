"""
Dynamic Permission Tier System (PRD Section 16 & 17, TASK-019).
Evaluates tool permissions based on Action + Scope + Reversibility + Impact.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from poiesis.core.context import ExecutionContext
from poiesis.core.tool import BaseTool, PermissionTier as CorePermissionTier
from poiesis.policy.models import PermissionTier


def normalize_permission_tier(tier: Union[PermissionTier, CorePermissionTier, str, int]) -> PermissionTier:
    """Normalize any permission tier representation to the canonical PermissionTier IntEnum."""
    if isinstance(tier, PermissionTier):
        return tier
    if isinstance(tier, int):
        try:
            return PermissionTier(tier)
        except ValueError:
            return PermissionTier.TIER_2
    if isinstance(tier, CorePermissionTier):
        tier_str = tier.value.lower()
    else:
        tier_str = str(tier).lower().strip()

    mapping = {
        "low": PermissionTier.TIER_1,
        "tier_1": PermissionTier.TIER_1,
        "1": PermissionTier.TIER_1,
        "medium": PermissionTier.TIER_2,
        "tier_2": PermissionTier.TIER_2,
        "2": PermissionTier.TIER_2,
        "high": PermissionTier.TIER_3,
        "tier_3": PermissionTier.TIER_3,
        "3": PermissionTier.TIER_3,
        "critical": PermissionTier.TIER_4,
        "tier_4": PermissionTier.TIER_4,
        "4": PermissionTier.TIER_4,
    }
    return mapping.get(tier_str, PermissionTier.TIER_2)


class FeedbackMode(str, Enum):
    """How the assistant communicates the result of an action to the user."""
    SILENT = "silent"                            # Tier 1: Execute silently without interruption
    VOICE_FEEDBACK = "voice_feedback"            # Tier 2: Execute immediately + speak brief confirmation ("Done.")
    CONFIRMATION = "confirmation"                # Tier 3: Blocked until explicit verbal or UI confirmation
    STRONG_CONFIRMATION = "strong_confirmation"  # Tier 4: Strong confirmation (password, GUI click, typed "yes")


@dataclass
class PermissionAssessment:
    """
    Comprehensive evaluation of a tool invocation's permission tier and feedback mode.
    Never raises an exception for policy or permission blocks.
    """
    tier: PermissionTier
    allowed: bool
    requires_confirmation: bool
    feedback_mode: FeedbackMode
    confirmation_prompt: Optional[str] = None
    offer_verbal_undo: bool = False
    verbal_response: Optional[str] = None
    reason: Optional[str] = None


class PermissionEvaluator:
    """
    Evaluates tool execution risk dynamically based on:
    - Action: Read vs Write vs Delete vs External Action
    - Scope: Single item vs Bulk / Multiple items
    - Reversibility: Reversible with undo vs Permanent
    - Impact: Local low-impact vs External irreversible (email, shell) vs High-risk
    """

    BULK_INDICATORS = {"all", "*", "bulk", "everything"}

    def is_bulk_scope(self, args: Dict[str, Any]) -> bool:
        """Detect whether arguments indicate a multi-item or bulk operation."""
        if args.get("all") is True or args.get("bulk") is True:
            return True

        # Check for wildcard or bulk string identifiers
        for key in ("task_id", "id", "event_id", "target"):
            val = args.get(key)
            if isinstance(val, str) and val.lower().strip() in self.BULK_INDICATORS:
                return True

        # Check for list of multiple target IDs
        for key in ("task_ids", "ids", "event_ids", "targets"):
            val = args.get(key)
            if isinstance(val, list) and len(val) > 1:
                return True

        return False

    def evaluate(
        self,
        tool: Union[BaseTool, str],
        args: Dict[str, Any],
        context: Optional[ExecutionContext] = None,
        base_tier_override: Optional[Union[PermissionTier, str, int]] = None,
    ) -> PermissionAssessment:
        """
        Evaluate final permission tier and confirmation requirements.
        Each tool declares its baseline risk in its definition (permission_tier).
        """
        tool_name = tool.name if isinstance(tool, BaseTool) else str(tool)

        # 1. Determine baseline tier from the tool definition
        if base_tier_override is not None:
            baseline_tier = normalize_permission_tier(base_tier_override)
        elif isinstance(tool, BaseTool) and hasattr(tool, "permission_tier"):
            baseline_tier = normalize_permission_tier(tool.permission_tier)
        else:
            # Fallback based on naming convention
            baseline_tier = self._infer_baseline_tier(tool_name)

        # 2. Dynamic Scope & Reversibility Evaluation
        # Special case: delete_task, delete_routine, delete_reminder, delete_event (Single vs Bulk - PRD Section 17)
        if tool_name in ("delete_task", "delete_routine", "delete_reminder", "delete_event"):
            return self._evaluate_delete_task(args, tool_name=tool_name)

        # Special case: bulk deletion tools
        if tool_name.startswith("bulk_") or "delete_all" in tool_name or "clear_" in tool_name:
            is_all_tasks = bool(args.get("all_tasks")) or (
                isinstance(args.get("all_tasks"), str) and args.get("all_tasks").lower() in ("true", "1", "yes")
            )
            if tool_name == "bulk_delete_tasks" and args.get("status") in ("done", "completed") and not is_all_tasks:
                # Clearing completed tasks is safe housekeeping: Tier 2 (executes with verbal summary)
                return PermissionAssessment(
                    tier=PermissionTier.TIER_2,
                    allowed=True,
                    requires_confirmation=False,
                    feedback_mode=FeedbackMode.VOICE_FEEDBACK,
                    verbal_response="Cleared completed tasks.",
                )
            return PermissionAssessment(
                tier=PermissionTier.TIER_4,
                allowed=False,
                requires_confirmation=True,
                feedback_mode=FeedbackMode.STRONG_CONFIRMATION,
                confirmation_prompt="This will permanently delete all tasks. Are you sure?",
                reason="Bulk destructive operations require strong confirmation (Tier 4)",
            )

        # Special case: send_email (External side effect)
        if tool_name == "send_email":
            recipient = args.get("recipient", "the recipient")
            subject = args.get("subject", "")
            prompt = f"Are you sure you want to send this email to {recipient}?"
            if subject:
                prompt = f"Are you sure you want to send this email to {recipient} with subject '{subject}'?"
            return PermissionAssessment(
                tier=PermissionTier.TIER_3,
                allowed=False,
                requires_confirmation=True,
                feedback_mode=FeedbackMode.CONFIRMATION,
                confirmation_prompt=prompt,
                reason="Sending an email has external side-effects and requires confirmation (Tier 3)",
            )

        # Special case: shell execution
        if tool_name in ("execute_shell_command", "run_terminal_command", "bash"):
            cmd = args.get("command", "")
            return PermissionAssessment(
                tier=PermissionTier.TIER_3,
                allowed=False,
                requires_confirmation=True,
                feedback_mode=FeedbackMode.CONFIRMATION,
                confirmation_prompt=f"Are you sure you want to execute shell command '{cmd}'?" if cmd else "Execute shell command?",
                reason="Shell execution requires explicit confirmation (Tier 3)",
            )

        # 3. Check for dynamic bulk escalation on write/modify actions
        is_bulk = self.is_bulk_scope(args)
        if is_bulk and baseline_tier == PermissionTier.TIER_2:
            # Escalate bulk writes from Tier 2 to Tier 3
            return PermissionAssessment(
                tier=PermissionTier.TIER_3,
                allowed=False,
                requires_confirmation=True,
                feedback_mode=FeedbackMode.CONFIRMATION,
                confirmation_prompt=f"This operation will affect multiple items. Are you sure you want to proceed with {tool_name}?",
                reason=f"Bulk scope escalates {tool_name} to Tier 3 confirmation",
            )

        # 4. Standard Tier-based Resolution
        if baseline_tier == PermissionTier.TIER_1:
            return PermissionAssessment(
                tier=PermissionTier.TIER_1,
                allowed=True,
                requires_confirmation=False,
                feedback_mode=FeedbackMode.SILENT,
                verbal_response=None,
            )

        if baseline_tier == PermissionTier.TIER_2:
            # Standard single write: executes immediately with verbal feedback
            return PermissionAssessment(
                tier=PermissionTier.TIER_2,
                allowed=True,
                requires_confirmation=False,
                feedback_mode=FeedbackMode.VOICE_FEEDBACK,
                verbal_response="Done.",
            )

        if baseline_tier == PermissionTier.TIER_3:
            return PermissionAssessment(
                tier=PermissionTier.TIER_3,
                allowed=False,
                requires_confirmation=True,
                feedback_mode=FeedbackMode.CONFIRMATION,
                confirmation_prompt=f"Are you sure you want to proceed with {tool_name}?",
                reason=f"{tool_name} requires explicit confirmation (Tier 3)",
            )

        # Tier 4 — Critical
        return PermissionAssessment(
            tier=PermissionTier.TIER_4,
            allowed=False,
            requires_confirmation=True,
            feedback_mode=FeedbackMode.STRONG_CONFIRMATION,
            confirmation_prompt=f"High-impact operation '{tool_name}' requires confirmation. Proceed?",
            reason=f"{tool_name} is a Tier 4 high-impact operation requiring confirmation",
        )

    def _evaluate_delete_task(self, args: Dict[str, Any], tool_name: str = "delete_task") -> PermissionAssessment:
        """
        Evaluate delete_task/delete_routine specifically adhering to PRD Section 17:
        - Single task/routine delete: executes immediately + offers verbal undo
        - Bulk task/routine delete: blocked until user confirms
        """
        task_id = args.get("reminder_id") or args.get("routine_id") or args.get("task_id") or args.get("event_id") or args.get("id")
        task_ids = args.get("reminder_ids") or args.get("routine_ids") or args.get("task_ids") or args.get("event_ids") or args.get("ids")
        title = args.get("title") or args.get("title_query")
        is_all = args.get("all", False)

        is_bulk = False
        if is_all:
            is_bulk = True
        elif isinstance(task_id, str) and task_id.lower().strip() in self.BULK_INDICATORS:
            is_bulk = True
        elif isinstance(task_ids, list) and len(task_ids) > 1:
            is_bulk = True
        elif task_id is None and not task_ids and not title:
            # Empty filter with neither ID nor title implies delete all
            is_bulk = True

        item_label = "reminders" if "reminder" in tool_name else "routines" if "routine" in tool_name else "events" if "event" in tool_name else "tasks"
        if is_bulk:
            count_str = f"{len(task_ids)} {item_label}" if isinstance(task_ids, list) and task_ids else f"all {item_label}"
            return PermissionAssessment(
                tier=PermissionTier.TIER_3,
                allowed=False,
                requires_confirmation=True,
                feedback_mode=FeedbackMode.CONFIRMATION,
                confirmation_prompt=f"That will delete {count_str}. Are you sure?",
                reason=f"Bulk {item_label} deletion requires explicit confirmation",
            )

        # Single item deletion: execute immediately + verbal undo
        return PermissionAssessment(
            tier=PermissionTier.TIER_2,
            allowed=True,
            requires_confirmation=False,
            feedback_mode=FeedbackMode.VOICE_FEEDBACK,
            offer_verbal_undo=True,
            verbal_response="Deleted. Say undo if you want to reverse it.",
            reason=f"Single {item_label[:-1]} deletion executes immediately with verbal undo",
        )

    def _infer_baseline_tier(self, tool_name: str) -> PermissionTier:
        """Infer tier for unregistered tools based on action prefix."""
        name = tool_name.lower()
        if any(name.startswith(p) for p in ("get_", "list_", "read_", "search_", "check_")):
            return PermissionTier.TIER_1
        if any(name.startswith(p) for p in ("create_", "add_", "update_", "set_", "edit_")):
            return PermissionTier.TIER_2
        if any(name.startswith(p) for p in ("delete_", "remove_", "send_", "execute_")):
            return PermissionTier.TIER_3
        if any(name.startswith(p) for p in ("bulk_", "clear_", "wipe_", "transfer_")):
            return PermissionTier.TIER_4
        return PermissionTier.TIER_2
