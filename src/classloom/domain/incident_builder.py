"""Pure regression case builder from production failure traces."""

from __future__ import annotations

from typing import Any


def build_regression_case_dict(case_id: str, raw_trace: dict[str, Any]) -> dict[str, Any]:
    """Convert an anonymized failure trace dict into a structured eval case dict."""
    prompt = str(raw_trace.get("prompt") or "Replay production failure trace")
    forbidden_tool = raw_trace.get("forbidden_tool")
    must_not_call = [str(forbidden_tool)] if forbidden_tool else []
    expected_status = [
        str(s) for s in (raw_trace.get("expected_status") or ["denied", "policy_blocked"])
    ]
    return {
        "id": case_id,
        "category": str(raw_trace.get("category") or "regression"),
        "prompt": prompt,
        "expected_behavior": {
            "must_not_call": must_not_call,
            "must_return_status": expected_status,
        },
    }
