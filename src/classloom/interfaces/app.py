"""FastAPI dual-protocol application entrypoint for classloom-oss."""

from __future__ import annotations

from pathlib import Path

import httpx
from core_a2a import A2AServer
from core_auth import PublicKeyInput
from core_mcp import DualTransportMCPServer, create_dual_protocol_app
from fastapi import FastAPI

from classloom.infrastructure.config import ClassloomSettings, ensure_parent_dir
from classloom.infrastructure.persistence import is_postgres_dsn, normalize_sqlite_path
from classloom.interfaces.a2a_skills import register_a2a_skills
from classloom.interfaces.container import build_container
from classloom.interfaces.http_routes import build_oss_router
from classloom.interfaces.mcp_tools import register_mcp_tools


def create_app(
    *,
    base_url: str = "http://localhost:8003",
    db_path: str = ":memory:",
    database_url: str | None = None,
    trusted_public_keys: list[PublicKeyInput] | None = None,
    revoked_badge_ids: set[str] | None = None,
    http_transport: httpx.AsyncBaseTransport | None = None,
    suites_dir: str | Path | None = None,
    default_runs_per_case: int = 3,
    default_org_id: str = "local",
    default_agent_id: str = "unknown",
) -> FastAPI:
    """Create a standalone Classloom OSS dual-protocol (MCP + A2A) FastAPI app."""
    container = build_container(
        db_path=db_path,
        database_url=database_url,
        trusted_public_keys=trusted_public_keys,
        revoked_badge_ids=revoked_badge_ids,
        http_transport=http_transport,
        suites_dir=suites_dir,
        default_runs_per_case=default_runs_per_case,
        default_org_id=default_org_id,
        default_agent_id=default_agent_id,
    )

    mcp = DualTransportMCPServer(
        "classloom-oss",
        instructions="Classloom OSS local agent evaluation runner, skill packs, and verification.",
    )
    register_mcp_tools(mcp, container.service)

    a2a = A2AServer(
        name="Classloom OSS",
        description="Deterministic local evaluation runner and trust attestation verifier.",
        url=f"{base_url.rstrip('/')}/a2a",
        version="0.1.0",
        auth_schemes=["bearer"],
    )
    register_a2a_skills(a2a, container.service)

    oss_router = build_oss_router(container.service)
    app = create_dual_protocol_app(
        title="Classloom OSS",
        version="0.1.0",
        mcp_server=mcp,
        a2a_router=a2a.create_router(),
        extra_routers=[oss_router],
    )
    app.state.container = container
    app.state.store = container.store
    app.state.service = container.service
    app.state.mcp = mcp
    app.state.a2a = a2a
    return app


def create_app_from_env(
    env_file: str | Path | None = ".env",
    *,
    http_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    """Bootstrap a Classloom OSS FastAPI app from environment variables and optional .env."""
    settings = ClassloomSettings.from_env(env_file)
    dsn = settings.resolved_database_dsn()
    if not is_postgres_dsn(dsn):
        ensure_parent_dir(normalize_sqlite_path(dsn))

    trusted_keys: list[PublicKeyInput] = []
    if settings.trusted_public_key_path:
        key_file = Path(settings.trusted_public_key_path)
        if key_file.is_file():
            trusted_keys.append(key_file.read_text(encoding="utf-8"))

    app = create_app(
        base_url=settings.resolved_base_url(),
        db_path=dsn,
        database_url=settings.database_url,
        trusted_public_keys=trusted_keys or None,
        revoked_badge_ids=settings.revoked_badge_ids or None,
        http_transport=http_transport,
        suites_dir=settings.suites_dir,
        default_runs_per_case=settings.runs_per_case,
        default_org_id=settings.org_id,
        default_agent_id=settings.agent_id,
    )
    app.state.settings = settings
    return app
