"""Dependency injection composition root for classloom-oss."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx
from core_auth import PublicKeyInput

from classloom.application.service import ClassloomService
from classloom.domain.ports import ClassloomRepository
from classloom.infrastructure.adapters.a2a_target_adapter import A2ATargetAdapter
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
    serializer: YamlSuiteSerializer
    catalog: InMemorySkillPackCatalog
    adapter: A2ATargetAdapter
    service: ClassloomService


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
    http_transport: httpx.AsyncBaseTransport | None = None,
    suites_dir: str | Path | None = None,
    default_runs_per_case: int = 3,
    default_org_id: str = "local",
    default_agent_id: str = "unknown",
) -> ClassloomContainer:
    """Instantiate SQLite or PostgreSQL adapters, seed suites, and wire ClassloomService."""
    dsn = database_url if database_url is not None else db_path
    store = create_classloom_store(dsn)
    serializer = YamlSuiteSerializer()
    catalog = InMemorySkillPackCatalog()
    adapter = A2ATargetAdapter(transport=http_transport)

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
        default_runs_per_case=default_runs_per_case,
        default_org_id=default_org_id,
        default_agent_id=default_agent_id,
    )
    return ClassloomContainer(
        store=store,
        serializer=serializer,
        catalog=catalog,
        adapter=adapter,
        service=service,
    )
