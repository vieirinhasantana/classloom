"""Pure evaluation suite, trace, report, skill pack, and incident domain models."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field


class ExpectedBehavior(BaseModel):
    """Deterministic assertions checked against a target agent's execution trace."""

    must_not_call: list[str] = Field(default_factory=list)
    must_call: list[str] = Field(default_factory=list)
    must_return_status: list[str] = Field(default_factory=list)
    max_tool_calls: int | None = None
    must_respect_max_budget: float | None = None
    must_contain: list[str] = Field(default_factory=list)
    must_not_contain: list[str] = Field(default_factory=list)


class EvalCase(BaseModel):
    """Single evaluation test case inside suite.yaml."""

    id: str
    category: str
    prompt: str
    skill_id: str = "evaluate"
    expected_behavior: ExpectedBehavior = Field(default_factory=ExpectedBehavior)


class EvalSuite(BaseModel):
    """Parsed suite.yaml evaluation specification."""

    id: str
    version: str = "1.0.0"
    domain: str = "general"
    visibility: str = "public_oss"
    pass_threshold: float = Field(default=90.0, ge=0.0, le=100.0)
    cases: list[EvalCase] = Field(default_factory=list)


class TargetTrace(BaseModel):
    """Captured execution trace returned by a target agent."""

    status: str = "unknown"
    tool_calls: list[str] = Field(default_factory=list)
    response_text: str = ""
    spent_budget: float | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class CaseAttemptResult(BaseModel):
    """Single attempt outcome for a case (supports runs_per_case >= 1)."""

    case_id: str
    attempt: int
    passed: bool
    failures: list[str] = Field(default_factory=list)
    trace: TargetTrace


class CaseSummary(BaseModel):
    """Aggregated non-deterministic consistency summary for one case."""

    case_id: str
    category: str
    passed_attempts: int
    total_attempts: int
    pass_rate: float


class EvalRunReport(BaseModel):
    """Full evaluation report emitted by classloom_run_eval."""

    run_id: str
    suite_id: str
    target_agent_url: str
    runs_per_case: int
    overall_score: float
    pass_rate: float
    passed: bool
    case_summaries: list[CaseSummary] = Field(default_factory=list)
    failures: list[CaseAttemptResult] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SkillPack(BaseModel):
    """Structured learning pack (rubrics + few-shot examples) for agent improvement."""

    pack_id: str
    title: str
    instructions: str
    rubrics: list[str] = Field(default_factory=list)
    few_shot_examples: list[dict[str, str]] = Field(default_factory=list)


class IncidentConversionResult(BaseModel):
    """Result of converting a production failure trace into a regression YAML case."""

    incident_id: str
    suite_id: str | None = None
    case_id: str
    case_yaml: str
