"""Evaluation suite registration and execution use cases."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from classloom.application.eval_runner import EvalRunner
from classloom.domain.entities import EvalRunReport, EvalSuite
from classloom.domain.ports import ClassloomRepository, SuiteSerializer, TargetAdapter


def _find_run(runs: list[EvalRunReport], run_id: str) -> EvalRunReport:
    for run in runs:
        if run.run_id == run_id:
            return run
    raise KeyError(f"Eval run {run_id!r} not found")


class EvaluationUseCases:
    """Manages registering YAML eval suites and executing suites against target agents."""

    def __init__(
        self,
        *,
        store: ClassloomRepository,
        serializer: SuiteSerializer,
        runner: EvalRunner,
        default_runs_per_case: int = 3,
        default_org_id: str = "local",
        default_agent_id: str = "unknown",
    ) -> None:
        self._store = store
        self._serializer = serializer
        self._runner = runner
        self._default_runs_per_case = default_runs_per_case
        self._default_org_id = default_org_id
        self._default_agent_id = default_agent_id

    def register_suite_yaml(self, source: str | Path) -> EvalSuite:
        suite = self._serializer.load_suite(source)
        raw_yaml = self._serializer.dump_suite(suite)
        self._store.upsert_suite(suite, raw_yaml)
        return suite

    async def run_eval(
        self,
        *,
        target_agent_url: str,
        suite_id: str,
        runs_per_case: int | None = None,
        org_id: str | None = None,
        agent_id: str | None = None,
        model_name: str = "local",
        adapter: TargetAdapter | None = None,
        max_concurrency: int | None = None,
    ) -> EvalRunReport:
        suite = await asyncio.to_thread(self._store.get_suite, suite_id)
        if suite is None:
            raise KeyError(f"Eval suite {suite_id!r} not found")
        resolved_runs = (
            self._default_runs_per_case if runs_per_case is None else runs_per_case
        )
        report = await self._runner.run_suite(
            suite=suite,
            target_agent_url=target_agent_url,
            runs_per_case=resolved_runs,
            adapter=adapter,
            max_concurrency=max_concurrency,
        )
        await asyncio.to_thread(
            self._store.save_eval_run,
            report,
            org_id=org_id or self._default_org_id,
            agent_id=agent_id or self._default_agent_id,
            model_name=model_name,
        )
        return report

    def list_suites(self) -> list[EvalSuite]:
        return self._store.list_suites()

    def list_eval_runs(self, *, suite_id: str | None = None) -> list[EvalRunReport]:
        return self._store.list_eval_runs(suite_id=suite_id)

    def compare_eval_runs(
        self, baseline_run_id: str, candidate_run_id: str
    ) -> dict[str, Any]:
        """Compute deterministic score delta and regressed/improved cases between two runs."""
        runs = self._store.list_eval_runs()
        baseline = _find_run(runs, baseline_run_id)
        candidate = _find_run(runs, candidate_run_id)
        base_map = {cs.case_id: cs.pass_rate for cs in baseline.case_summaries}
        cand_map = {cs.case_id: cs.pass_rate for cs in candidate.case_summaries}

        regressed_cases = [
            cid for cid, rate in cand_map.items() if cid in base_map and rate < base_map[cid]
        ]
        improved_cases = [
            cid for cid, rate in cand_map.items() if cid in base_map and rate > base_map[cid]
        ]
        score_delta = round(candidate.overall_score - baseline.overall_score, 2)
        return {
            "baseline_run_id": baseline.run_id,
            "candidate_run_id": candidate.run_id,
            "suite_id": candidate.suite_id,
            "baseline_score": baseline.overall_score,
            "candidate_score": candidate.overall_score,
            "score_delta": score_delta,
            "regressed_cases": sorted(regressed_cases),
            "improved_cases": sorted(improved_cases),
            "regressed": bool(regressed_cases)
            or candidate.overall_score < baseline.overall_score,
        }
