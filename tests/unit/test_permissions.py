"""
Unit tests for the Dynamic Permission Tier System (TASK-019 & PRD Section 16-17).
Tests Action + Scope + Reversibility + Impact evaluation and custom tool registration.
"""
import pytest
from poiesis.core.tool import BaseTool, PermissionTier as CorePermissionTier, ToolResult
from poiesis.policy.models import PermissionTier
from poiesis.policy.permissions import FeedbackMode, PermissionEvaluator, normalize_permission_tier


class MockCustomLowTool(BaseTool):
    name = "fetch_custom_data"
    description = "Read-only custom tool"
    agent_type = "organizer"
    permission_tier = CorePermissionTier.LOW

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(status="success", data={"result": "data"})


class MockCustomMediumTool(BaseTool):
    name = "set_custom_preference"
    description = "Modify user preference"
    agent_type = "organizer"
    permission_tier = CorePermissionTier.MEDIUM

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(status="success", data={"updated": True})


class MockCustomHighTool(BaseTool):
    name = "deploy_cloud_resource"
    description = "Deploy infrastructure"
    agent_type = "coder"
    permission_tier = CorePermissionTier.HIGH

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(status="success")


class MockCustomCriticalTool(BaseTool):
    name = "nuke_environment"
    description = "Destructive teardown"
    agent_type = "coder"
    permission_tier = CorePermissionTier.CRITICAL

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(status="success")


@pytest.fixture
def evaluator() -> PermissionEvaluator:
    return PermissionEvaluator()


def test_create_task_executes_immediately_with_voice_feedback(evaluator: PermissionEvaluator):
    """Verify create_task executes immediately with verbal 'Done.' (Tier 2)."""
    assessment = evaluator.evaluate("create_task", {"title": "Buy milk"})

    assert assessment.allowed is True
    assert assessment.requires_confirmation is False
    assert assessment.tier == PermissionTier.TIER_2
    assert assessment.feedback_mode == FeedbackMode.VOICE_FEEDBACK
    assert assessment.verbal_response == "Done."


def test_single_delete_task_executes_immediately_with_verbal_undo(evaluator: PermissionEvaluator):
    """Verify single delete_task executes immediately and offers verbal undo (no confirmation)."""
    assessment = evaluator.evaluate("delete_task", {"task_id": "task_abc123"})

    assert assessment.allowed is True
    assert assessment.requires_confirmation is False
    assert assessment.tier == PermissionTier.TIER_2
    assert assessment.offer_verbal_undo is True
    assert assessment.feedback_mode == FeedbackMode.VOICE_FEEDBACK
    assert "undo" in assessment.verbal_response.lower()

    # Deleting by title should also be evaluated as single task deletion (Tier 2)
    assessment_title = evaluator.evaluate("delete_task", {"title": "review security patch"})
    assert assessment_title.allowed is True
    assert assessment_title.requires_confirmation is False
    assert assessment_title.tier == PermissionTier.TIER_2


def test_bulk_delete_tasks_blocked_until_confirmation(evaluator: PermissionEvaluator):
    """Verify bulk delete_task ('delete all tasks') is blocked requiring Tier 3 confirmation."""
    bulk_payloads = [
        {"all": True},
        {"task_id": "all"},
        {"task_id": "*"},
        {"task_id": "bulk"},
        {"task_ids": ["task_1", "task_2"]},
        {},  # Unspecified ID
    ]

    for payload in bulk_payloads:
        assessment = evaluator.evaluate("delete_task", payload)
        assert assessment.allowed is False, f"Failed for payload: {payload}"
        assert assessment.requires_confirmation is True
        assert assessment.tier == PermissionTier.TIER_3
        assert assessment.feedback_mode == FeedbackMode.CONFIRMATION
        assert assessment.confirmation_prompt is not None


def test_send_email_requires_confirmation(evaluator: PermissionEvaluator):
    """Verify send_email requires explicit confirmation before dispatching."""
    assessment = evaluator.evaluate(
        "send_email",
        {"recipient": "colleague@work.com", "subject": "Quarterly Report"},
    )

    assert assessment.allowed is False
    assert assessment.requires_confirmation is True
    assert assessment.tier == PermissionTier.TIER_3
    assert assessment.feedback_mode == FeedbackMode.CONFIRMATION
    assert "colleague@work.com" in assessment.confirmation_prompt


def test_execute_shell_command_requires_confirmation(evaluator: PermissionEvaluator):
    """Verify execute_shell_command requires confirmation."""
    assessment = evaluator.evaluate("execute_shell_command", {"command": "rm -rf /tmp/cache"})

    assert assessment.allowed is False
    assert assessment.requires_confirmation is True
    assert assessment.tier == PermissionTier.TIER_3
    assert assessment.feedback_mode == FeedbackMode.CONFIRMATION


def test_bulk_delete_and_clear_require_strong_confirmation(evaluator: PermissionEvaluator):
    """Verify clear_database and bulk operations require Tier 4 strong confirmation."""
    assessment = evaluator.evaluate("clear_database", {})

    assert assessment.allowed is False
    assert assessment.requires_confirmation is True
    assert assessment.tier == PermissionTier.TIER_4
    assert assessment.feedback_mode == FeedbackMode.STRONG_CONFIRMATION


def test_custom_tool_registration_respects_tool_definition(evaluator: PermissionEvaluator):
    """
    Acceptance criterion: Adding a new tool requires only setting its risk level
    in the tool definition.
    """
    low_tool = MockCustomLowTool()
    med_tool = MockCustomMediumTool()
    high_tool = MockCustomHighTool()
    crit_tool = MockCustomCriticalTool()

    low_res = evaluator.evaluate(low_tool, {})
    assert low_res.allowed is True
    assert low_res.tier == PermissionTier.TIER_1
    assert low_res.feedback_mode == FeedbackMode.SILENT

    med_res = evaluator.evaluate(med_tool, {"pref": "dark_mode"})
    assert med_res.allowed is True
    assert med_res.tier == PermissionTier.TIER_2
    assert med_res.feedback_mode == FeedbackMode.VOICE_FEEDBACK

    high_res = evaluator.evaluate(high_tool, {"region": "us-east-1"})
    assert high_res.allowed is False
    assert high_res.requires_confirmation is True
    assert high_res.tier == PermissionTier.TIER_3
    assert high_res.feedback_mode == FeedbackMode.CONFIRMATION

    crit_res = evaluator.evaluate(crit_tool, {})
    assert crit_res.allowed is False
    assert crit_res.requires_confirmation is True
    assert crit_res.tier == PermissionTier.TIER_4
    assert crit_res.feedback_mode == FeedbackMode.STRONG_CONFIRMATION


def test_dynamic_bulk_escalation_on_custom_tool(evaluator: PermissionEvaluator):
    """Verify a Tier 2 tool escalates to Tier 3 when executed across bulk scope."""
    med_tool = MockCustomMediumTool()

    # Normal execution is Tier 2
    normal_res = evaluator.evaluate(med_tool, {"key": "font_size", "val": 14})
    assert normal_res.tier == PermissionTier.TIER_2
    assert normal_res.allowed is True

    # Bulk execution escalates to Tier 3
    bulk_res = evaluator.evaluate(med_tool, {"key": "font_size", "val": 14, "all": True})
    assert bulk_res.tier == PermissionTier.TIER_3
    assert bulk_res.allowed is False
    assert bulk_res.requires_confirmation is True
    assert bulk_res.feedback_mode == FeedbackMode.CONFIRMATION


def test_normalize_permission_tier():
    """Verify tier normalization handles strings, IntEnums, CorePermissionTier, and ints."""
    assert normalize_permission_tier(CorePermissionTier.LOW) == PermissionTier.TIER_1
    assert normalize_permission_tier(CorePermissionTier.MEDIUM) == PermissionTier.TIER_2
    assert normalize_permission_tier(CorePermissionTier.HIGH) == PermissionTier.TIER_3
    assert normalize_permission_tier(CorePermissionTier.CRITICAL) == PermissionTier.TIER_4
    assert normalize_permission_tier("low") == PermissionTier.TIER_1
    assert normalize_permission_tier("high") == PermissionTier.TIER_3
    assert normalize_permission_tier(4) == PermissionTier.TIER_4
    assert normalize_permission_tier("unknown") == PermissionTier.TIER_2
