"""Application service facade composing Classloom use cases."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Any

from core_auth import MLDSAKeyPair, PublicKeyInput, RevocationStore

from classloom.application.eval_runner import EvalRunner
from classloom.application.use_cases.badge_verification import BadgeVerificationUseCase
from classloom.application.use_cases.evaluations import EvaluationUseCases
from classloom.application.use_cases.incidents import IncidentUseCases
from classloom.application.use_cases.skill_packs import SkillPackUseCases
from classloom.domain.entities import (
    EvalRunReport,
    EvalSuite,
    IncidentConversionResult,
    SkillPack,
)
from classloom.domain.ports import (
    ClassloomRepository,
    SkillPackCatalog,
    SuiteSerializer,
    TargetAdapter,
)


class ClassloomService:
    """Manages local YAML eval suites, skill packs, ML-DSA-65 badge verification, and incidents."""

    def __init__(
        self,
        *,
        store: ClassloomRepository,
        serializer: SuiteSerializer,
        skill_catalog: SkillPackCatalog,
        default_adapter: TargetAdapter | None = None,
        trusted_public_keys: list[PublicKeyInput] | None = None,
        revoked_badge_ids: set[str] | None = None,
        signing_key: MLDSAKeyPair | None = None,
        revocation_store: RevocationStore | None = None,
        default_runs_per_case: int = 3,
        default_org_id: str = "local",
        default_agent_id: str = "unknown",
        issuer: str = "agent-suite-oss",
    ) -> None:
        self.store = store
        self.default_runs_per_case = default_runs_per_case
        self.default_org_id = default_org_id
        self.default_agent_id = default_agent_id
        self.runner = EvalRunner(default_adapter=default_adapter)
        self._evaluations = EvaluationUseCases(
            store=store,
            serializer=serializer,
            runner=self.runner,
            default_runs_per_case=default_runs_per_case,
            default_org_id=default_org_id,
            default_agent_id=default_agent_id,
        )
        self._skill_packs = SkillPackUseCases(catalog=skill_catalog)
        self._badges = BadgeVerificationUseCase(
            trusted_public_keys=trusted_public_keys,
            revoked_badge_ids=revoked_badge_ids,
            signing_key=signing_key,
            revocation_store=revocation_store,
            issuer=issuer,
        )
        self._incidents = IncidentUseCases(
            store=store, serializer=serializer, default_org_id=default_org_id
        )
        self.signing_key = signing_key
        self.trusted_public_keys = self._badges.trusted_public_keys
        self.revoked_badge_ids = self._badges.revoked_badge_ids

    def register_suite_yaml(self, source: str | Path) -> EvalSuite:
        return self._evaluations.register_suite_yaml(source)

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
        return await self._evaluations.run_eval(
            target_agent_url=target_agent_url,
            suite_id=suite_id,
            runs_per_case=runs_per_case,
            org_id=org_id,
            agent_id=agent_id,
            model_name=model_name,
            adapter=adapter,
            max_concurrency=max_concurrency,
        )

    def get_skill_pack(self, pack_id: str) -> SkillPack:
        return self._skill_packs.get_skill_pack(pack_id)

    def list_suites(self) -> list[EvalSuite]:
        return self._evaluations.list_suites()

    def list_eval_runs(self, *, suite_id: str | None = None) -> list[EvalRunReport]:
        return self._evaluations.list_eval_runs(suite_id=suite_id)

    def compare_eval_runs(
        self, baseline_run_id: str, candidate_run_id: str
    ) -> dict[str, Any]:
        return self._evaluations.compare_eval_runs(baseline_run_id, candidate_run_id)

    def list_incidents(self) -> list[dict[str, str]]:
        return self.store.list_incidents()

    def issue_badge(
        self,
        *,
        run_id: str,
        agent_id: str,
        agent_card_hash: str,
        level: str = "verified-v1",
        ttl_days: int = 30,
    ) -> dict[str, Any]:
        runs = self._evaluations.list_eval_runs()
        matched = next((r for r in runs if r.run_id == run_id), None)
        if matched is None:
            raise KeyError(f"Eval run {run_id!r} not found")
        return self._badges.issue_badge(
            run_report=matched,
            agent_id=agent_id,
            agent_card_hash=agent_card_hash,
            level=level,
            ttl_days=ttl_days,
        )

    def verify_badge(
        self,
        token: str,
        *,
        public_key: PublicKeyInput | None = None,
        required_level: str | None = None,
        expected_agent_id: str | None = None,
        expected_card_hash: str | None = None,
        revoked_ids: Collection[str] | None = None,
    ) -> dict[str, Any]:
        return self._badges.verify_badge(
            token,
            public_key=public_key,
            required_level=required_level,
            expected_agent_id=expected_agent_id,
            expected_card_hash=expected_card_hash,
            revoked_ids=revoked_ids,
        )

    def submit_incident(
        self,
        *,
        agent_id: str,
        source_system: str,
        raw_trace: dict[str, Any],
        suite_id: str | None = None,
        org_id: str | None = None,
    ) -> IncidentConversionResult:
        return self._incidents.submit_incident(
            agent_id=agent_id,
            source_system=source_system,
            raw_trace=raw_trace,
            suite_id=suite_id,
            org_id=org_id,
        )
