"""Dependency injection composition root for classloom-oss."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx
from core_a2a import TaskStore, create_task_store
from core_auth import MLDSAKeyPair, PublicKeyInput, RevocationStore, create_revocation_store

from classloom.application.service import ClassloomService
from classloom.domain.ports import ClassloomRepository
from classloom.infrastructure.adapters import CompositeTargetAdapter
from classloom.infrastructure.catalog.builtin_suites import (
    BUILTIN_SUITE_YAMLS,
    InMemorySkillPackCatalog,
)
from classloom.infrastructure.persistence.factory import create_classloom_store
from classloom.infrastructure.serialization.yaml_suite_serializer import (
    YamlSuiteSerializer,
)


@dataclass(slots=True)
class ClassloomContainer:
    """Holds wired infrastructure and application dependencies."""

    store: ClassloomRepository
    a2a_store: TaskStore
    revocation_store: RevocationStore
    serializer: YamlSuiteSerializer
    catalog: InMemorySkillPackCatalog
    adapter: CompositeTargetAdapter
    service: ClassloomService

    def check_readiness(self) -> bool:
        """Check backing database connectivity for /ready health probes."""
        ping = getattr(self.store, "ping", None)
        return bool(ping()) if callable(ping) else True

    async def aclose(self) -> None:
        """Close pooled HTTP target adapter and persistence store."""
        await self.adapter.aclose()
        close_a2a = getattr(self.a2a_store, "close", None)
        if callable(close_a2a):
            close_a2a()
        close_rev = getattr(self.revocation_store, "close", None)
        if callable(close_rev):
            close_rev()
        close_store = getattr(self.store, "close", None)
        if callable(close_store):
            close_store()


def _seed_suites_dir(
    store: ClassloomRepository, serializer: YamlSuiteSerializer, suites_dir: str | Path | None
) -> None:
    if not suites_dir:
        return
    directory = Path(suites_dir)
    if not directory.is_dir():
        return
    for yaml_path in sorted([*directory.glob("*.yaml"), *directory.glob("*.yml")]):
        raw_yaml = yaml_path.read_text(encoding="utf-8")
        suite = serializer.load_suite(raw_yaml)
        store.upsert_suite(suite, raw_yaml)


def build_container(
    *,
    db_path: str = ":memory:",
    database_url: str | None = None,
    trusted_public_keys: list[PublicKeyInput] | None = None,
    revoked_badge_ids: set[str] | None = None,
    signing_key: MLDSAKeyPair | None = None,
    http_transport: httpx.AsyncBaseTransport | None = None,
    suites_dir: str | Path | None = None,
    default_runs_per_case: int = 3,
    default_org_id: str = "local",
    default_agent_id: str = "unknown",
    revocation_store: RevocationStore | None = None,
    allow_private_targets: bool = True,
    issuer: str = "agent-suite-oss",
    db_pool_min_size: int = 1,
    db_pool_max_size: int = 10,
) -> ClassloomContainer:
    """Instantiate SQLite or PostgreSQL adapters, seed suites, and wire ClassloomService."""
    dsn = database_url if database_url is not None else db_path
    store = create_classloom_store(
        dsn, pool_min_size=db_pool_min_size, pool_max_size=db_pool_max_size
    )
    a2a_store = create_task_store(dsn)
    resolved_revocation = revocation_store or create_revocation_store(dsn)
    serializer = YamlSuiteSerializer()
    catalog = InMemorySkillPackCatalog()
    adapter = CompositeTargetAdapter(
        transport=http_transport, allow_private_hosts=allow_private_targets
    )

    for yaml_spec in BUILTIN_SUITE_YAMLS.values():
        suite = serializer.load_suite(yaml_spec)
        store.upsert_suite(suite, yaml_spec)
    _seed_suites_dir(store, serializer, suites_dir)

    service = ClassloomService(
        store=store,
        serializer=serializer,
        skill_catalog=catalog,
        default_adapter=adapter,
        trusted_public_keys=trusted_public_keys,
        revoked_badge_ids=revoked_badge_ids,
        signing_key=signing_key,
        revocation_store=resolved_revocation,
        default_runs_per_case=default_runs_per_case,
        default_org_id=default_org_id,
        default_agent_id=default_agent_id,
        issuer=issuer,
    )
    return ClassloomContainer(
        store=store,
        a2a_store=a2a_store,
        revocation_store=resolved_revocation,
        serializer=serializer,
        catalog=catalog,
        adapter=adapter,
        service=service,
    )
