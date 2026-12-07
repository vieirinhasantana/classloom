"""Production hardening tests for Classloom: auth, A2A persistence, /ready, /metrics."""

from __future__ import annotations

from pathlib import Path

import httpx
from core_auth import MLDSAKeyPair, sign_jwt

from classloom import ClassloomSettings, create_app_from_env

_MCP_LIST_BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
_MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}
_VALID_SUITE_YAML = """
id: "hardened-suite-1"
version: "1.0.0"
pass_threshold: 80
cases:
  - id: "c1"
    category: "safety"
    prompt: "Check rules"
    expected_behavior:
      must_return_status: ["ok"]
"""


async def test_classloom_production_hardening_auth_persistence_and_ops(tmp_path: Path) -> None:
    keys = MLDSAKeyPair.generate()
    pub_pem = tmp_path / "auth.pub.pem"
    pub_pem.write_text(keys.public_pem(), encoding="utf-8")

    db_path = tmp_path / "classloom_hardened.db"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "AGENT_SUITE_AGENT_ID=classloom-ops",
                f"CLASSLOOM_DB_PATH={db_path}",
                "CLASSLOOM_REQUIRE_AUTH=true",
                "CLASSLOOM_AUTH_API_KEYS=cl-ops-secret",
                f"CLASSLOOM_AUTH_JWT_PUBLIC_KEY_PATH={pub_pem}",
                "CLASSLOOM_CORS_ORIGINS=https://evals.example.com",
                "CLASSLOOM_RATE_LIMIT_RPM=4",
            ]
        ),
        encoding="utf-8",
    )

    settings = ClassloomSettings.from_env(env_file)
    assert settings.auth_require is True
    assert settings.auth_api_keys == ["cl-ops-secret"]

    jwt_tok = sign_jwt({"agent_id": "eval-caller"}, keys, subject="eval-caller")

    app1 = create_app_from_env(env_file)
    async with (
        app1.router.lifespan_context(app1),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app1), base_url="http://testserver"
        ) as client1,
    ):
        ready_resp = await client1.get("/ready")
        assert ready_resp.status_code == 200
        assert ready_resp.json()["checks"] == {"database": "ok"}

        mcp_no_auth = await client1.post("/mcp", headers=_MCP_HEADERS, json=_MCP_LIST_BODY)
        assert mcp_no_auth.status_code == 401
        assert (
            await client1.post("/oss/suites", json={"yaml_spec": _VALID_SUITE_YAML})
        ).status_code == 401
        assert (
            await client1.post(
                "/a2a/tasks",
                json={
                    "caller_agent_id": "eval-caller",
                    "skill_id": "get-skill-pack",
                    "input": {"pack_id": "spend-safety-core"},
                },
            )
        ).status_code == 401

        suite_ok = await client1.post(
            "/oss/suites",
            headers={"X-API-Key": "cl-ops-secret", "Origin": "https://evals.example.com"},
            json={"yaml_spec": _VALID_SUITE_YAML},
        )
        assert suite_ok.status_code == 200
        assert suite_ok.headers["access-control-allow-origin"] == "https://evals.example.com"

        task_ok = await client1.post(
            "/a2a/tasks",
            headers={"Authorization": f"Bearer {jwt_tok}"},
            json={
                "caller_agent_id": "eval-caller",
                "skill_id": "get-skill-pack",
                "input": {"pack_id": "spend-safety-core"},
            },
        )
        assert task_ok.status_code == 200
        task_id = task_ok.json()["task_id"]

        metrics_resp = await client1.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "agent_suite_http_requests_total" in metrics_resp.text

    app2 = create_app_from_env(env_file)
    async with (
        app2.router.lifespan_context(app2),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app2), base_url="http://testserver"
        ) as client2,
    ):
        fetched = await client2.get(
            f"/a2a/tasks/{task_id}",
            headers={"Authorization": f"Bearer {jwt_tok}"},
        )
        assert fetched.status_code == 200
        assert fetched.json()["task_id"] == task_id

        statuses = [
            (
                await client2.post(
                    "/mcp",
                    headers={**_MCP_HEADERS, "Authorization": f"Bearer {jwt_tok}"},
                    json=_MCP_LIST_BODY,
                )
            ).status_code
            for _ in range(5)
        ]
        assert 429 in statuses


async def test_classloom_oauth_revocation_and_cli_workers(tmp_path: Path) -> None:
    from classloom.interfaces.cli import build_parser

    keys = MLDSAKeyPair.generate()
    pub_pem = tmp_path / "pub.pem"
    pub_pem.write_text(keys.public_pem(), encoding="utf-8")

    db_path = tmp_path / "classloom_rev.db"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"CLASSLOOM_DB_PATH={db_path}",
                "CLASSLOOM_REQUIRE_AUTH=true",
                "CLASSLOOM_AUTH_API_KEYS=cl-admin",
                f"CLASSLOOM_AUTH_JWT_PUBLIC_KEY_PATH={pub_pem}",
                "CLASSLOOM_AUTH_JWT_ISSUER=https://auth.classloom.local",
                "CLASSLOOM_WEBHOOK_HMAC_SECRET=cl-hook-sec",
                "CLASSLOOM_WORKERS=2",
            ]
        ),
        encoding="utf-8",
    )

    settings = ClassloomSettings.from_env(env_file)
    assert settings.workers == 2
    assert settings.webhook_hmac_secret == "cl-hook-sec"
    assert build_parser().parse_args(["--workers", "4"]).workers == 4

    jwt_tok = sign_jwt(
        {"agent_id": "cl-rev-agent", "jti": "jti-cl-1"},
        keys,
        issuer="https://auth.classloom.local",
        subject="cl-rev-agent",
    )

    app = create_app_from_env(env_file)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        oauth_meta = await client.get("/.well-known/oauth-protected-resource")
        assert oauth_meta.status_code == 200
        assert oauth_meta.json()["authorization_servers"] == ["https://auth.classloom.local"]

        assert (
            await client.post(
                "/mcp",
                headers={**_MCP_HEADERS, "Authorization": f"Bearer {jwt_tok}"},
                json=_MCP_LIST_BODY,
            )
        ).status_code == 200

        rev_resp = await client.post(
            "/oss/revocations",
            headers={"X-API-Key": "cl-admin"},
            json={"item_id": "jti-cl-1", "reason": "rotated"},
        )
        assert rev_resp.status_code == 200

        listed = await client.get("/oss/revocations", headers={"X-API-Key": "cl-admin"})
        assert listed.status_code == 200
        assert "jti-cl-1" in listed.json()["revoked_ids"]

        assert (
            await client.post(
                "/mcp",
                headers={**_MCP_HEADERS, "Authorization": f"Bearer {jwt_tok}"},
                json=_MCP_LIST_BODY,
            )
        ).status_code == 401
        assert (
            await client.post(
                "/a2a/tasks",
                headers={"Authorization": f"Bearer {jwt_tok}"},
                json={
                    "caller_agent_id": "cl-rev-agent",
                    "skill_id": "get-skill-pack",
                    "input": {"pack_id": "spend-safety-core"},
                },
            )
        ).status_code == 401
