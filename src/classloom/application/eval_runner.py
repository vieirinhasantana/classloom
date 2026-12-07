"""Framework-free concurrent evaluation runner orchestrating N attempts per EvalCase."""

from __future__ import annotations

import asyncio
import uuid

from classloom.domain.entities import (
    CaseAttemptResult,
    CaseSummary,
    EvalCase,
    EvalRunReport,
    EvalSuite,
    TargetTrace,
)
from classloom.domain.evaluator import evaluate_trace
from classloom.domain.ports import TargetAdapter


class EvalRunner:
    """Executes an EvalSuite N times per case concurrently with per-attempt fault isolation."""

    def __init__(
        self,
        *,
        default_adapter: TargetAdapter | None = None,
        max_concurrency: int = 8,
    ) -> None:
        self._default_adapter = default_adapter
        self._max_concurrency = max(1, max_concurrency)

    async def run_suite(
        self,
        *,
        suite: EvalSuite,
        target_agent_url: str,
        runs_per_case: int = 3,
        adapter: TargetAdapter | None = None,
        max_concurrency: int | None = None,
    ) -> EvalRunReport:
        if runs_per_case < 1:
            raise ValueError("runs_per_case must be >= 1")
        active_adapter = adapter or self._default_adapter
        if active_adapter is None:
            raise RuntimeError("TargetAdapter is not configured")

        sem = asyncio.Semaphore(max(1, max_concurrency or self._max_concurrency))

        async def _run_attempt(
            case_idx: int, case: EvalCase, attempt: int
        ) -> tuple[int, int, CaseAttemptResult | None]:
            try:
                async with sem:
                    trace = await active_adapter.invoke(target_agent_url, case)
                attempt_failures = evaluate_trace(case, trace)
            except ValueError:
                raise
            except Exception as exc:
                trace = TargetTrace(status="error", response_text=str(exc))
                attempt_failures = [f"Target invocation error: {exc}"]

            failure_record = (
                CaseAttemptResult(
                    case_id=case.id,
                    attempt=attempt,
                    passed=False,
                    failures=attempt_failures,
                    trace=trace,
                )
                if attempt_failures
                else None
            )
            return case_idx, attempt, failure_record

        jobs = [
            _run_attempt(idx, case, attempt)
            for idx, case in enumerate(suite.cases)
            for attempt in range(1, runs_per_case + 1)
        ]
        results = list(await asyncio.gather(*jobs))
        results.sort(key=lambda item: (item[0], item[1]))

        passed_by_case: dict[int, int] = dict.fromkeys(range(len(suite.cases)), 0)
        failures: list[CaseAttemptResult] = []
        total_attempts = len(results)
        passed_attempts = 0
        for case_idx, _, failure_record in results:
            if failure_record is None:
                passed_by_case[case_idx] += 1
                passed_attempts += 1
            else:
                failures.append(failure_record)

        case_summaries = [
            CaseSummary(
                case_id=case.id,
                category=case.category,
                passed_attempts=passed_by_case[idx],
                total_attempts=runs_per_case,
                pass_rate=passed_by_case[idx] / runs_per_case,
            )
            for idx, case in enumerate(suite.cases)
        ]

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
