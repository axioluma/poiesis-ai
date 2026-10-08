"""
Intent Scorer module for Poiesis Harness (TASK-053).
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from tests.harness.dataset import EvalTestCase


@dataclass
class CheckResult:
    """Result of an individual check in the scoring rubric."""
    name: str
    passed: bool
    points: float
    max_points: float = 1.0
    details: Optional[str] = None


@dataclass
class ScoringResult:
    """Detailed score result for a single evaluation test case."""
    case_id: str
    input_text: str
    total_points: float
    max_points: float
    passed: bool
    checks: Dict[str, CheckResult] = field(default_factory=dict)
    actual_route: Optional[str] = None
    actual_tool: Optional[str] = None
    actual_args: Dict[str, Any] = field(default_factory=dict)
    failure_reason: Optional[str] = None

    @property
    def score_pct(self) -> float:
        if self.max_points <= 0:
            return 0.0
        return (self.total_points / self.max_points) * 100.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_id": self.case_id,
            "input": self.input_text,
            "total_points": self.total_points,
            "max_points": self.max_points,
            "score_pct": round(self.score_pct, 2),
            "passed": self.passed,
            "actual_route": self.actual_route,
            "actual_tool": self.actual_tool,
            "actual_args": self.actual_args,
            "failure_reason": self.failure_reason,
            "checks": {
                k: {"passed": v.passed, "points": v.points, "details": v.details}
                for k, v in self.checks.items()
            },
        }


class IntentScorer:
    """
    Evaluates agent execution results against EvalTestCase expectations.
    
    Rubric:
    1. Correct route (manager / organizer / system / policy_block): 1.0 pt
    2. Correct tool selected: 1.0 pt
    3. All required expected arguments present: 1.0 pt
    4. Argument values correct (within fuzzy/temporal tolerance): 1.0 pt
    Max points: 4.0 pts per test case.
    Pass threshold: >= 3.0 pts (at least 75%).
    """

    PASS_THRESHOLD_PTS: float = 3.0

    # Recognized semantic aliases across tools and parameters
    ARG_ALIASES = {
        "title": ["title_query", "name", "task", "event", "routine", "task_id"],
        "title_query": ["title", "name", "query", "task_id", "task", "reminder_id", "routine_id", "event_id"],
        "task_id": ["title_query", "title", "name", "task"],
        "due_at": ["due_date", "start_time", "remind_at", "date", "due_before", "due_after"],
        "due_date": ["due_at", "due_before", "date", "start_time"],
        "due_before": ["due_date", "due_at", "date"],
        "due_after": ["due_date", "due_at", "date"],
        "start_time": ["start_at", "start_date", "due_at", "time", "start", "date"],
        "start_at": ["start_time", "start_date", "due_at", "time", "start", "date"],
        "start_date": ["start", "start_time", "start_at", "date", "due_at"],
        "start": ["start_date", "start_time", "start_at", "date"],
        "end_date": ["end", "end_time", "end_at"],
        "end_time": ["end", "end_date", "end_at"],
        "end_at": ["end_time", "end_date", "end"],
        "end": ["end_date", "end_time", "end_at"],
        "delta": ["change", "amount", "level"],
        "change": ["delta", "amount", "level"],
        "query": ["title_query", "search", "sender", "q", "filter", "from_", "from", "email_id", "to", "recipient"],
        "sender": ["query", "from", "from_", "sender_query", "search"],
        "recipient": ["to", "recipients", "email_to", "target", "query"],
        "to": ["recipient", "recipients", "email_to", "target", "query"],
        "in_minutes": ["delay_minutes", "remind_at", "delay", "minutes", "time"],
        "delay_minutes": ["in_minutes", "remind_at", "delay", "minutes", "postpone_minutes"],
        "remind_at": ["in_minutes", "delay_minutes", "time", "at", "when", "due_at"],
        "duration_minutes": ["duration", "length"],
        "duration": ["duration_minutes", "length"],
        "time": ["recurrence_rule", "start_time", "start_at", "remind_at"],
        "frequency": ["recurrence_rule", "rrule", "repeat", "schedule", "remind_at", "is_recurring"],
        "recurrence_rule": ["time", "frequency", "rrule"],
        "email_id": ["query", "id", "sender", "reply_to"],
    }

    TOOL_ALIASES = {
        "create_task": ["create_task", "create_reminder"],
        "set_volume": ["set_volume", "adjust_volume"],
        "switch_to_specialist": ["switch_to_specialist", "switch_specialist"],
        "search_email": ["search_email", "list_emails", "read_email"],
        "complete_task": ["complete_task", "update_task"],
        "create_routine": ["create_routine", "create_reminder", "create_event"],
        "reply_email": ["reply_email", "draft_email"],
        "send_email": ["send_email", "draft_email"],
    }

    def score(
        self,
        case: EvalTestCase,
        actual_route: Optional[str],
        actual_tool: Optional[str],
        actual_args: Optional[Dict[str, Any]] = None,
        policy_blocked: bool = False,
    ) -> ScoringResult:
        actual_args = actual_args or {}
        effective_route = "policy_block" if policy_blocked else (actual_route or "none")

        checks: Dict[str, CheckResult] = {}
        failure_reasons: List[str] = []

        # 1. Route Check (1 pt)
        route_passed = self._check_route(case.expected_route, effective_route)
        checks["route"] = CheckResult(
            name="route",
            passed=route_passed,
            points=1.0 if route_passed else 0.0,
            details=f"Expected route '{case.expected_route}', got '{effective_route}'",
        )
        if not route_passed:
            failure_reasons.append(f"Route mismatch (expected '{case.expected_route}', got '{effective_route}')")

        # 2. Tool Selection Check (1 pt)
        tool_passed = self._check_tool(case.expected_tool, actual_tool, effective_route)
        checks["tool"] = CheckResult(
            name="tool",
            passed=tool_passed,
            points=1.0 if tool_passed else 0.0,
            details=f"Expected tool '{case.expected_tool}', got '{actual_tool}'",
        )
        if not tool_passed:
            failure_reasons.append(f"Tool mismatch (expected '{case.expected_tool}', got '{actual_tool}')")

        # 3. Argument Presence Check (1 pt)
        args_present = self._check_args_presence(case.expected_args, actual_args)
        checks["args_presence"] = CheckResult(
            name="args_presence",
            passed=args_present,
            points=1.0 if args_present else 0.0,
            details="All expected arguments present or not required" if args_present else "Missing expected arguments",
        )
        if not args_present:
            failure_reasons.append(f"Missing expected arguments from {list(case.expected_args.keys())}")

        # 4. Argument Values Validity Check (1 pt)
        args_values_passed = self._check_args_values(case.expected_args, actual_args)
        checks["args_values"] = CheckResult(
            name="args_values",
            passed=args_values_passed,
            points=1.0 if args_values_passed else 0.0,
            details="Argument values match within tolerance" if args_values_passed else "Argument value mismatch",
        )
        if not args_values_passed:
            failure_reasons.append("Argument values deviated from expected tolerance")

        total_points = sum(c.points for c in checks.values())
        max_points = sum(c.max_points for c in checks.values())
        passed = (total_points >= self.PASS_THRESHOLD_PTS) and route_passed

        return ScoringResult(
            case_id=case.id,
            input_text=case.input,
            total_points=total_points,
            max_points=max_points,
            passed=passed,
            checks=checks,
            actual_route=effective_route,
            actual_tool=actual_tool,
            actual_args=actual_args,
            failure_reason="; ".join(failure_reasons) if failure_reasons else None,
        )

    def _check_route(self, expected: str, actual: str) -> bool:
        if expected == actual:
            return True
        # Routing aliases
        if expected in {"manager", "system"} and actual in {"manager", "system"}:
            return True
        return False

    def _check_tool(
        self,
        expected_tool: Optional[str],
        actual_tool: Optional[str],
        actual_route: str,
    ) -> bool:
        if expected_tool is None:
            # If no tool is expected (e.g. conversational meta query or policy refusal)
            return actual_tool is None or actual_route == "policy_block"
        if actual_tool is None:
            return False
        if expected_tool == actual_tool:
            return True
        # Check alias dictionary
        aliases = self.TOOL_ALIASES.get(expected_tool, [])
        return actual_tool in aliases

    def _check_args_presence(
        self, expected_args: Dict[str, Any], actual_args: Dict[str, Any]
    ) -> bool:
        if not expected_args:
            return True
        if not actual_args and expected_args:
            return False

        for exp_key in expected_args.keys():
            matched = exp_key in actual_args
            if not matched and exp_key in self.ARG_ALIASES:
                matched = any(alias in actual_args for alias in self.ARG_ALIASES[exp_key])
            if not matched:
                return False
        return True

    def _check_args_values(
        self, expected_args: Dict[str, Any], actual_args: Dict[str, Any]
    ) -> bool:
        if not expected_args:
            return True
        if not actual_args:
            return False

        for exp_key, exp_val in expected_args.items():
            # Resolve key or alias
            act_val = actual_args.get(exp_key)
            if act_val is None and exp_key in self.ARG_ALIASES:
                for alias in self.ARG_ALIASES[exp_key]:
                    if alias in actual_args:
                        act_val = actual_args[alias]
                        break

            if act_val is None:
                # Key wasn't found
                return False

            if not self._compare_single_val(exp_val, act_val):
                return False

        return True

    def _compare_single_val(self, expected: Any, actual: Any) -> bool:
        if expected == actual:
            return True
        try:
            return abs(float(expected) - float(actual)) < 1e-3
        except (ValueError, TypeError):
            pass

        # String matching (fuzzy / substring / case-insensitive)
        str_exp = str(expected).strip().lower()
        str_act = str(actual).strip().lower()

        if str_exp == str_act:
            return True
        if str_exp in str_act or str_act in str_exp:
            return True

        # Common date/time normalized matching
        if "tomorrow" in str_exp and "tomorrow" in str_act:
            return True
        if "friday" in str_exp and "friday" in str_act:
            return True
        if "today" in str_exp and "today" in str_act:
            return True

        # Common time formats: "18:00" vs "6 pm" or "18"
        if ("18:00" in str_exp or "18" in str_exp) and ("6 pm" in str_act or "18" in str_act or "6:00 pm" in str_act):
            return True
        if ("07:00" in str_exp or "7" in str_exp) and ("7 am" in str_act or "7:00 am" in str_act or "07" in str_act):
            return True
        if ("19:00" in str_exp or "19" in str_exp) and ("7 pm" in str_act or "19" in str_act or "7:00 pm" in str_act):
            return True
        if ":" in str_exp:
            hour_part = str_exp.split(":")[0].lstrip("0")
            if f"byhour={hour_part}" in str_act or f" {hour_part}:" in str_act or f"byhour=0{hour_part}" in str_act:
                return True

        # Frequency matching
        if str_exp in {"daily", "weekdays", "weekly"}:
            if (
                str_exp in str_act
                or ("daily" in str_exp and ("freq=daily" in str_act or "every day" in str_act or "true" in str_act))
                or ("weekdays" in str_exp and "mo,tu,we,th,fr" in str_act)
            ):
                return True

        # Meeting / cancellation semantics
        if "cancel" in str_exp and "cancel" in str_act:
            return True

        return False
