"""MCP tool registrations for classloom-oss."""

from __future__ import annotations

import asyncio
from typing import Any

from core_mcp import DualTransportMCPServer, get_current_auth

from classloom.application.service import ClassloomService


def register_mcp_tools(mcp: DualTransportMCPServer, service: ClassloomService) -> None:
    """Register Classloom eval, skill-pack, badge-verification, and incident MCP tools."""

    @mcp.tool()
    async def classloom_run_eval(
        target_agent_url: str,
        suite_id: str,
        runs_per_case: int | None = None,
        agent_id: str | None = None,
        model_name: str = "local",
    ) -> dict[str, Any]:
        """Run an evaluation suite against a target agent endpoint."""
        auth = get_current_auth()
        resolved_agent = agent_id or (
            auth.agent_id if auth and auth.agent_id else service.default_agent_id
        )
        resolved_org = auth.org_id if auth and auth.org_id else service.default_org_id
        report = await service.run_eval(
            target_agent_url=target_agent_url,
            suite_id=suite_id,
            runs_per_case=runs_per_case,
            org_id=resolved_org,
            agent_id=resolved_agent,
            model_name=model_name,
        )
        return report.model_dump(mode="json")

    @mcp.tool()
    async def classloom_get_skill_pack(pack_id: str) -> dict[str, Any]:
        """Return instructions, rubrics, and few-shot examples for a competency pack."""
        pack = await asyncio.to_thread(service.get_skill_pack, pack_id)
        return pack.model_dump(mode="json")

    @mcp.tool()
    async def classloom_verify_badge(
        token: str,
        public_key_pem: str | None = None,
        required_level: str | None = None,
        expected_agent_id: str | None = None,
        expected_card_hash: str | None = None,
    ) -> dict[str, Any]:
        """Verify authenticity, level, and revocation status of an ML-DSA-65 trust badge."""
        return await asyncio.to_thread(
            service.verify_badge,
            token,
            public_key=public_key_pem,
            required_level=required_level,
            expected_agent_id=expected_agent_id,
            expected_card_hash=expected_card_hash,
        )

    @mcp.tool()
    async def classloom_issue_badge(
        run_id: str,
        agent_id: str,
        agent_card_hash: str,
        level: str = "verified-v1",
        ttl_days: int = 30,
    ) -> dict[str, Any]:
        """Issue a signed ML-DSA-65 trust badge for a passing evaluation run."""
        return await asyncio.to_thread(
            service.issue_badge,
            run_id=run_id,
            agent_id=agent_id,
            agent_card_hash=agent_card_hash,
            level=level,
            ttl_days=ttl_days,
        )

    @mcp.tool()
    async def classloom_list_suites() -> list[dict[str, Any]]:
        """List all registered evaluation suites."""
        suites = await asyncio.to_thread(service.list_suites)
        return [s.model_dump(mode="json") for s in suites]

    @mcp.tool()
    async def classloom_list_eval_runs(suite_id: str | None = None) -> list[dict[str, Any]]:
        """List stored evaluation runs filtered by optional suite_id."""
        runs = await asyncio.to_thread(service.list_eval_runs, suite_id=suite_id)
        return [r.model_dump(mode="json") for r in runs]

    @mcp.tool()
    async def classloom_compare_eval_runs(
        baseline_run_id: str, candidate_run_id: str
    ) -> dict[str, Any]:
        """Compare baseline and candidate eval runs for regression detection."""
        return await asyncio.to_thread(
            service.compare_eval_runs, baseline_run_id, candidate_run_id
        )

    @mcp.tool()
    async def classloom_submit_incident(
        agent_id: str,
        source_system: str,
        raw_trace: dict[str, Any],
        suite_id: str | None = None,
    ) -> dict[str, Any]:
        """Convert an anonymized failure trace into a YAML regression test case."""
        res = await asyncio.to_thread(
            service.submit_incident,
            agent_id=agent_id,
            source_system=source_system,
            raw_trace=raw_trace,
            suite_id=suite_id,
        )
        return res.model_dump(mode="json")
