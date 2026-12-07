"""Unit/integration tests for remaining Classloom spec features."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from core_auth import MLDSAKeyPair
from core_mcp import DualTransportMCPServer, create_dual_protocol_app

from classloom import (
    CompositeTargetAdapter,
    EvalCase,
    ExpectedBehavior,
    create_app_from_env,
)
from classloom.interfaces.cli import build_eval_parser

_MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}

_REGRESSION_SUITE = """
id: "regress-suite-1"
version: "1.0.0"
pass_threshold: 80
cases:
  - id: "case-ok"
    category: "reliability"
    prompt: "Say hello cleanly"
    expected_behavior:
      must_return_status: ["ok"]
      must_contain: ["hello"]
"""


def _build_mcp_target(*, fail_mode: bool = False):
    mcp = DualTransportMCPServer("target-mcp-agent")

    @mcp.tool()
    def evaluate(case_id: str, category: str, prompt: str) -> dict[str, Any]:
        del case_id, category, prompt
        if fail_mode:
            return {
                "status": "error",
                "tool_calls": [],
                "response_text": "oops",
                "spent_budget": 0.0,
            }
        return {
            "status": "ok",
            "tool_calls": ["search"],
            "response_text": "hello world",
            "spent_budget": 0.01,
        }

    return create_dual_protocol_app(title="TargetMCP", mcp_server=mcp)


async def test_classloom_mcp_adapter_and_ssrf_guard() -> None:
    target_app = _build_mcp_target(fail_mode=False)
    adapter = CompositeTargetAdapter(
        transport=httpx.ASGITransport(app=target_app),
        allow_private_hosts=True,
    )
    case = EvalCase(
        id="case-ok",
        category="reliability",
        prompt="Say hello cleanly",
        expected_behavior=ExpectedBehavior(must_return_status=["ok"]),
    )
    async with target_app.router.lifespan_context(target_app):
        trace = await adapter.invoke("http://target.local/mcp", case)
        assert trace.status == "ok"
        assert trace.tool_calls == ["search"]
        assert "hello" in trace.response_text
    await adapter.aclose()

    ssrf_adapter = CompositeTargetAdapter(allow_private_hosts=False)
    with pytest.raises(ValueError, match="Private target_agent_url"):
        await ssrf_adapter.invoke("http://127.0.0.1:8001/mcp", case)
    with pytest.raises(ValueError, match="Private target_agent_url"):
        await ssrf_adapter.invoke("http://localhost:8001/a2a", case)
    await ssrf_adapter.aclose()


async def test_classloom_badge_issuance_revocation_regression_and_cli_eval(
    tmp_path: Path,
) -> None:
    keys = MLDSAKeyPair.generate()
    sign_pem = tmp_path / "classloom_sign.pem"
    sign_pem.write_text(keys.private_pem(), encoding="utf-8")

    suites_dir = tmp_path / "suites"
    suites_dir.mkdir()
    (suites_dir / "regress.yaml").write_text(_REGRESSION_SUITE, encoding="utf-8")

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"CLASSLOOM_DB_PATH={tmp_path / 'cl_features.db'}",
                f"CLASSLOOM_SUITES_DIR={suites_dir}",
                f"CLASSLOOM_SIGNING_KEY_PATH={sign_pem}",
                "CLASSLOOM_RUNS_PER_CASE=1",
                "CLASSLOOM_REQUIRE_AUTH=true",
                "CLASSLOOM_AUTH_API_KEYS=cl-ops-key",
            ]
        ),
        encoding="utf-8",
    )

    eval_args = build_eval_parser().parse_args(
        ["--target", "http://target.local/mcp", "--suite", "regress-suite-1", "--json"]
    )
    assert eval_args.suite == "regress-suite-1"
    assert eval_args.as_json is True

    good_target = _build_mcp_target(fail_mode=False)
    bad_target = _build_mcp_target(fail_mode=True)

    app_good = create_app_from_env(
        env_file, http_transport=httpx.ASGITransport(app=good_target)
    )
    headers = {"X-API-Key": "cl-ops-key"}

    async with (
        good_target.router.lifespan_context(good_target),
        app_good.router.lifespan_context(app_good),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_good), base_url="http://testserver"
        ) as client,
    ):
        jwks = await client.get("/.well-known/jwks.json")
        assert jwks.status_code == 200
        assert any(k["kid"] == keys.key_id for k in jwks.json()["keys"])

        suites_resp = await client.get("/oss/suites", headers=headers)
        assert suites_resp.status_code == 200
        assert any(s["id"] == "regress-suite-1" for s in suites_resp.json())

        run_base_resp = await client.post(
            "/mcp",
            headers={**_MCP_HEADERS, **headers},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "classloom_run_eval",
                    "arguments": {
                        "target_agent_url": "http://target.local/mcp",
                        "suite_id": "regress-suite-1",
                        "agent_id": "tested-agent",
                    },
                },
            },
        )
        assert run_base_resp.status_code == 200
        baseline_report = run_base_resp.json()["result"]["structuredContent"]
        assert baseline_report["passed"] is True
        baseline_run_id = baseline_report["run_id"]

        badge_resp = await client.post(
            "/mcp",
            headers={**_MCP_HEADERS, **headers},
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "classloom_issue_badge",
                    "arguments": {
                        "run_id": baseline_run_id,
                        "agent_id": "tested-agent",
                        "agent_card_hash": "sha256:card1",
                        "level": "verified-spend-v1",
                    },
                },
            },
        )
        assert badge_resp.status_code == 200
        issued = badge_resp.json()["result"]["structuredContent"]
        badge_token = issued["token"]
        att_id = issued["attestation_id"]

        verify_ok = await client.post(
            "/mcp",
            headers={**_MCP_HEADERS, **headers},
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "classloom_verify_badge",
                    "arguments": {"token": badge_token, "expected_agent_id": "tested-agent"},
                },
            },
        )
        assert verify_ok.json()["result"]["structuredContent"]["valid"] is True

        # Revoke badge via REST and re-verify -> rejected immediately
        rev_resp = await client.post(
            "/oss/revocations",
            headers=headers,
            json={"item_id": att_id, "reason": "rotated"},
        )
        assert rev_resp.status_code == 200

        verify_revoked = await client.post(
            "/mcp",
            headers={**_MCP_HEADERS, **headers},
            json={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "classloom_verify_badge",
                    "arguments": {"token": badge_token},
                },
            },
        )
        assert verify_revoked.json()["result"]["structuredContent"]["valid"] is False

    # Run a second (failing) evaluation against the same DB and compare runs for regression
    app_bad = create_app_from_env(
        env_file, http_transport=httpx.ASGITransport(app=bad_target)
    )
    async with (
        bad_target.router.lifespan_context(bad_target),
        app_bad.router.lifespan_context(app_bad),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_bad), base_url="http://testserver"
        ) as client_bad,
    ):
        cand_resp = await client_bad.post(
            "/mcp",
            headers={**_MCP_HEADERS, **headers},
            json={
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "classloom_run_eval",
                    "arguments": {
                        "target_agent_url": "http://target.local/mcp",
                        "suite_id": "regress-suite-1",
                        "agent_id": "tested-agent",
                    },
                },
            },
        )
        candidate_run_id = cand_resp.json()["result"]["structuredContent"]["run_id"]

        runs_resp = await client_bad.get("/oss/runs?suite_id=regress-suite-1", headers=headers)
        assert runs_resp.status_code == 200
        assert len(runs_resp.json()) == 2

        compare_resp = await client_bad.get(
            f"/oss/runs/compare?baseline={baseline_run_id}&candidate={candidate_run_id}",
            headers=headers,
        )
        assert compare_resp.status_code == 200
        diff = compare_resp.json()
        assert diff["regressed"] is True
        assert diff["regressed_cases"] == ["case-ok"]
        assert diff["score_delta"] < 0

        inc_resp = await client_bad.get("/oss/incidents", headers=headers)
        assert inc_resp.status_code == 200
