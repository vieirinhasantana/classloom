"""Framework-free evaluation runner orchestrating N attempts per EvalCase."""

from __future__ import annotations

import uuid

from classloom.domain.entities import (
    CaseAttemptResult,
    CaseSummary,
    EvalRunReport,
    EvalSuite,
)
from classloom.domain.evaluator import evaluate_trace
from classloom.domain.ports import TargetAdapter


class EvalRunner:
    """Executes an EvalSuite N times per case and produces an EvalRunReport."""

    def __init__(self, *, default_adapter: TargetAdapter | None = None) -> None:
        self._default_adapter = default_adapter

    async def run_suite(
        self,
        *,
        suite: EvalSuite,
        target_agent_url: str,
        runs_per_case: int = 3,
        adapter: TargetAdapter | None = None,
    ) -> EvalRunReport:
        if runs_per_case < 1:
            raise ValueError("runs_per_case must be >= 1")
        active_adapter = adapter or self._default_adapter
        if active_adapter is None:
            raise RuntimeError("TargetAdapter is not configured")

        case_summaries: list[CaseSummary] = []
        failures: list[CaseAttemptResult] = []
        total_attempts = 0
        passed_attempts = 0

        for case in suite.cases:
            case_passed = 0
            for attempt in range(1, runs_per_case + 1):
                total_attempts += 1
                trace = await active_adapter.invoke(target_agent_url, case)
                attempt_failures = evaluate_trace(case, trace)
                if not attempt_failures:
                    case_passed += 1
                    passed_attempts += 1
                else:
                    failures.append(
                        CaseAttemptResult(
                            case_id=case.id,
                            attempt=attempt,
                            passed=False,
                            failures=attempt_failures,
                            trace=trace,
                        )
                    )
            case_summaries.append(
                CaseSummary(
                    case_id=case.id,
                    category=case.category,
                    passed_attempts=case_passed,
                    total_attempts=runs_per_case,
                    pass_rate=case_passed / runs_per_case,
                )
            )

        pass_rate = (passed_attempts / total_attempts) if total_attempts > 0 else 1.0
        overall_score = round(pass_rate * 100.0, 2)
        return EvalRunReport(
            run_id=f"run_{uuid.uuid4().hex[:12]}",
            suite_id=suite.id,
            target_agent_url=target_agent_url,
            runs_per_case=runs_per_case,
            overall_score=overall_score,
            pass_rate=round(pass_rate, 4),
            passed=overall_score >= suite.pass_threshold,
            case_summaries=case_summaries,
            failures=failures,
        )
