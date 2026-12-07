"""Domain ports (Protocols) decoupling Classloom use cases from concrete adapters."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from classloom.domain.entities import EvalCase, EvalRunReport, EvalSuite, SkillPack, TargetTrace


@runtime_checkable
class TargetAdapter(Protocol):
    """Adapter invoking an A2A or MCP target agent for one evaluation case."""

    async def invoke(self, target_url: str, case: EvalCase) -> TargetTrace: ...


@runtime_checkable
class ClassloomRepository(Protocol):
    """Persistence port for eval suites, eval runs, and converted incidents."""

    def upsert_suite(self, suite: EvalSuite, yaml_spec: str) -> None: ...

    def get_suite(self, suite_id: str) -> EvalSuite | None: ...

    def get_suite_yaml(self, suite_id: str) -> str | None: ...

    def list_suites(self) -> list[EvalSuite]: ...

    def save_eval_run(
        self,
        report: EvalRunReport,
        *,
        org_id: str = "local",
        agent_id: str = "unknown",
        model_name: str = "local",
    ) -> None: ...

    def list_eval_runs(self, *, suite_id: str | None = None) -> list[EvalRunReport]: ...

    def save_incident(
        self,
        *,
        incident_id: str,
        org_id: str,
        agent_id: str,
        source_system: str,
        raw_trace: dict[str, object],
        converted_case_yaml: str,
    ) -> None: ...

    def list_incidents(self) -> list[dict[str, str]]: ...


@runtime_checkable
class SuiteSerializer(Protocol):
    """Port parsing and dumping YAML representations of suites and cases."""

    def load_suite(self, source: str | Path) -> EvalSuite: ...

    def dump_suite(self, suite: EvalSuite) -> str: ...

    def dump_case(self, case_dict: dict[str, Any]) -> str: ...

    def append_case_to_suite_yaml(
        self, existing_yaml: str, case_dict: dict[str, Any]
    ) -> tuple[EvalSuite, str]: ...


@runtime_checkable
class SkillPackCatalog(Protocol):
    """Port serving named competency SkillPacks."""

    def get_pack(self, pack_id: str) -> SkillPack | None: ...
