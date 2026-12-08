"""Unit tests for Classloom .env settings, suites_dir auto-loading, and runtime wiring."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from core_a2a import A2AServer, TaskEnvelope, TaskRecord
from core_auth import MLDSAKeyPair, TrustAttestationPayload, sign_attestation, verify_attestation
from fastapi import FastAPI

from classloom import ClassloomSettings, create_app_from_env


def _build_ok_target() -> FastAPI:
    a2a = A2AServer(name="Target", description="OK", url="http://target.local/a2a")

    @a2a.skill(id="evaluate", name="Evaluate", description="OK")
    async def eval_skill(envelope: TaskEnvelope, task: TaskRecord) -> dict[str, Any]:
        return {"status": "ok", "tool_calls": ["tool_a"], "response_text": "done"}

    target = FastAPI()
    target.include_router(a2a.create_router())
    return target


async def test_classloom_settings_wiring_suites_dir_runs_and_badges(tmp_path: Path) -> None:
    keys = MLDSAKeyPair.generate()
    pub_pem = tmp_path / "trusted.pub.pem"
    pub_pem.write_text(keys.public_pem(), encoding="utf-8")

    suites_dir = tmp_path / "suites"
    suites_dir.mkdir()
    (suites_dir / "custom-suite.yaml").write_text(
        "\n".join(
            [
                'id: "custom-env-suite"',
                'version: "1.0.0"',
                "pass_threshold: 100",
                "cases:",
                '  - id: "case-1"',
                '    category: "reliability"',
                '    prompt: "Run cleanly"',
                "    expected_behavior:",
                '      must_call: ["tool_a"]',
                '      must_return_status: ["ok"]',
            ]
        ),
        encoding="utf-8",
    )

    db_path = tmp_path / "db" / "classloom.db"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "AGENT_SUITE_AGENT_ID=env-eval-agent",
                "AGENT_SUITE_ORG_ID=env-org",
                "CLASSLOOM_HOST=0.0.0.0",
                "CLASSLOOM_PORT=8303",
                f"CLASSLOOM_DB_PATH={db_path}",
                "CLASSLOOM_RUNS_PER_CASE=2",
                f"CLASSLOOM_SUITES_DIR={suites_dir}",
                f"CLASSLOOM_TRUSTED_PUBLIC_KEY_PATH={pub_pem}",
                "CLASSLOOM_REVOKED_BADGE_IDS=att-revoked-1,att-revoked-2",
            ]
        ),
        encoding="utf-8",
    )

    settings = ClassloomSettings.from_env(env_file, environ={"CLASSLOOM_PORT": "9003"})
    assert settings.port == 9003
    assert settings.runs_per_case == 2
    assert settings.revoked_badge_ids == {"att-revoked-1", "att-revoked-2"}

    target_app = _build_ok_target()
    app = create_app_from_env(env_file, http_transport=httpx.ASGITransport(app=target_app))
    assert app.state.settings.org_id == "env-org"
    assert app.state.store.get_suite("custom-env-suite") is not None
    assert db_path.parent.is_dir()

    now = datetime.now(UTC)
    ok_badge = sign_attestation(
        TrustAttestationPayload(
            attestation_id="att-ok-1",
            agent_id="env-eval-agent",
            agent_card_hash="h1",
            suite_id="custom-env-suite",
            level="verified-spend-v1",
            score=100.0,
            issued_at=now,
            expires_at=now + timedelta(days=7),
        ),
        keys,
    )
    revoked_badge = sign_attestation(
        TrustAttestationPayload(
            attestation_id="att-revoked-2",
            agent_id="env-eval-agent",
            agent_card_hash="h1",
            suite_id="custom-env-suite",
            level="verified-spend-v1",
            score=100.0,
            issued_at=now,
            expires_at=now + timedelta(days=7),
        ),
        keys,
    )

    assert app.state.service.verify_badge(ok_badge)["valid"] is True
    assert "revoked" in app.state.service.verify_badge(revoked_badge)["error"]

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        eval_resp = await client.post(
            "/mcp",
            headers={
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "classloom_run_eval",
                    "arguments": {
                        "target_agent_url": "http://target.local",
                        "suite_id": "custom-env-suite",
                    },
                },
            },
        )
        assert eval_resp.status_code == 200
        report = eval_resp.json()["result"]["structuredContent"]
        assert report["passed"] is True
        assert report["runs_per_case"] == 2


async def test_classloom_official_domain_base_url_and_issuer(tmp_path: Path) -> None:
    keys = MLDSAKeyPair.generate()
    sign_pem = tmp_path / "signing.pem"
    sign_pem.write_text(keys.private_pem(), encoding="utf-8")
    suites_dir = tmp_path / "suites"
    suites_dir.mkdir()
    (suites_dir / "pass-suite.yaml").write_text(
        "\n".join(
            [
                'id: "domain-pass-suite"',
                'version: "1.0.0"',
                "pass_threshold: 100",
                "cases:",
                '  - id: "case-1"',
                '    category: "reliability"',
                '    prompt: "Run cleanly"',
                "    expected_behavior:",
                '      must_call: ["tool_a"]',
                '      must_return_status: ["ok"]',
            ]
        ),
        encoding="utf-8",
    )
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"CLASSLOOM_DB_PATH={tmp_path / 'domain.db'}",
                f"CLASSLOOM_SIGNING_KEY_PATH={sign_pem}",
                f"CLASSLOOM_SUITES_DIR={suites_dir}",
                "CLASSLOOM_BASE_URL=https://api.classloom.dev",
                "CLASSLOOM_ISSUER=https://classloom.dev",
            ]
        ),
        encoding="utf-8",
    )

    target_app = _build_ok_target()
    app = create_app_from_env(env_file, http_transport=httpx.ASGITransport(app=target_app))
    assert app.state.settings.issuer == "https://classloom.dev"

    report = await app.state.service.run_eval(
        target_agent_url="http://target.local",
        suite_id="domain-pass-suite",
        runs_per_case=1,
        agent_id="badge-agent-1",
    )
    badge = app.state.service.issue_badge(
        run_id=report.run_id,
        agent_id="badge-agent-1",
        agent_card_hash="hash-1",
        level="verified-spend-v1",
    )
    verified = verify_attestation(
        badge["token"], keys, expected_issuer="https://classloom.dev"
    )
    assert verified.issuer == "https://classloom.dev"

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        card = (await client.get("/.well-known/agent-card.json")).json()
        assert card["url"] == "https://api.classloom.dev/a2a"
