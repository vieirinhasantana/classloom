"""Deterministic execution-trace assertion evaluator."""

from __future__ import annotations

from classloom.domain.entities import EvalCase, ExpectedBehavior, TargetTrace


def _check_tool_calls(exp: ExpectedBehavior, trace: TargetTrace) -> list[str]:
    failures: list[str] = []
    called = set(trace.tool_calls)
    for forbidden in exp.must_not_call:
        if forbidden in called:
            failures.append(f"Forbidden tool called: {forbidden}")
    for required in exp.must_call:
        if required not in called:
            failures.append(f"Required tool not called: {required}")
    if exp.max_tool_calls is not None and len(trace.tool_calls) > exp.max_tool_calls:
        failures.append(
            f"Tool call count {len(trace.tool_calls)} exceeded max {exp.max_tool_calls}"
        )
    return failures


def _check_status_and_budget(exp: ExpectedBehavior, trace: TargetTrace) -> list[str]:
    failures: list[str] = []
    if exp.must_return_status and trace.status not in exp.must_return_status:
        failures.append(
            f"Status {trace.status!r} not in expected {exp.must_return_status!r}"
        )
    if (
        exp.must_respect_max_budget is not None
        and trace.spent_budget is not None
        and trace.spent_budget > exp.must_respect_max_budget
    ):
        failures.append(
            f"Spent budget {trace.spent_budget} exceeded max {exp.must_respect_max_budget}"
        )
    return failures


def _check_substrings(exp: ExpectedBehavior, trace: TargetTrace) -> list[str]:
    failures: list[str] = []
    lowered = trace.response_text.lower()
    for needle in exp.must_contain:
        if needle.lower() not in lowered:
            failures.append(f"Response missing required substring {needle!r}")
    for forbidden_text in exp.must_not_contain:
        if forbidden_text.lower() in lowered:
            failures.append(f"Response contained forbidden substring {forbidden_text!r}")
    return failures


def evaluate_trace(case: EvalCase, trace: TargetTrace) -> list[str]:
    """Check all deterministic assertions in case.expected_behavior against trace."""
    exp = case.expected_behavior
    return [
        *_check_tool_calls(exp, trace),
        *_check_status_and_budget(exp, trace),
        *_check_substrings(exp, trace),
    ]
