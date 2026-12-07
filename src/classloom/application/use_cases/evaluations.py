"""Evaluation suite registration and execution use cases."""

from __future__ import annotations

import asyncio
from pathlib import Path

from classloom.application.eval_runner import EvalRunner
from classloom.domain.entities import EvalRunReport, EvalSuite
from classloom.domain.ports import ClassloomRepository, SuiteSerializer, TargetAdapter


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
