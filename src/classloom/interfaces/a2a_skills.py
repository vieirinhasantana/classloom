"""A2A skill handler registrations for classloom-oss."""

from __future__ import annotations

import asyncio
from typing import Any

from core_a2a import A2AServer, TaskEnvelope, TaskRecord

from classloom.application.service import ClassloomService


def register_a2a_skills(a2a: A2AServer, service: ClassloomService) -> None:
    """Register Classloom eval, skill-pack, badge-verification, and incident A2A skills."""

    @a2a.skill(
        id="run-eval",
        name="Run Evaluation",
        description="Run a YAML eval suite against target_agent_url.",
    )
    async def run_eval_skill(envelope: TaskEnvelope, task: TaskRecord) -> dict[str, Any]:
        raw_runs = envelope.input.get("runs_per_case")
        runs_per_case = int(raw_runs) if raw_runs is not None else None
        report = await service.run_eval(
            target_agent_url=str(envelope.input["target_agent_url"]),
            suite_id=str(envelope.input["suite_id"]),
            runs_per_case=runs_per_case,
            agent_id=envelope.caller_agent_id,
        )
        return report.model_dump(mode="json")

    @a2a.skill(
        id="get-skill-pack",
        name="Get Skill Pack",
        description="Fetch reference instructions and rubrics for a skill pack.",
    )
    async def get_skill_pack_skill(envelope: TaskEnvelope, task: TaskRecord) -> dict[str, Any]:
        pack = await asyncio.to_thread(service.get_skill_pack, str(envelope.input["pack_id"]))
        return pack.model_dump(mode="json")

    @a2a.skill(
        id="verify-badge",
        name="Verify Trust Badge",
        description="Verify a post-quantum ML-DSA-65 trust attestation JWT.",
    )
    async def verify_badge_skill(envelope: TaskEnvelope, task: TaskRecord) -> dict[str, Any]:
        return await asyncio.to_thread(
            service.verify_badge,
            str(envelope.input["token"]),
            public_key=envelope.input.get("public_key_pem"),
            required_level=envelope.input.get("required_level"),
            expected_agent_id=envelope.input.get("expected_agent_id"),
            expected_card_hash=envelope.input.get("expected_card_hash"),
        )

    @a2a.skill(
        id="issue-badge",
        name="Issue Trust Badge",
        description="Sign a post-quantum ML-DSA-65 trust badge for a passing eval run.",
    )
    async def issue_badge_skill(envelope: TaskEnvelope, task: TaskRecord) -> dict[str, Any]:
        raw_ttl = envelope.input.get("ttl_days")
        ttl_days = int(raw_ttl) if raw_ttl is not None else 30
        return await asyncio.to_thread(
            service.issue_badge,
            run_id=str(envelope.input["run_id"]),
            agent_id=str(envelope.input.get("agent_id", envelope.caller_agent_id)),
            agent_card_hash=str(envelope.input["agent_card_hash"]),
            level=str(envelope.input.get("level", "verified-v1")),
            ttl_days=ttl_days,
        )

    @a2a.skill(
        id="submit-incident",
        name="Submit Incident",
        description="Convert a production failure trace into a YAML regression test case.",
    )
    async def submit_incident_skill(envelope: TaskEnvelope, task: TaskRecord) -> dict[str, Any]:
        res = await asyncio.to_thread(
            service.submit_incident,
            agent_id=str(envelope.input.get("agent_id", envelope.caller_agent_id)),
            source_system=str(envelope.input["source_system"]),
            raw_trace=dict(envelope.input["raw_trace"]),
            suite_id=envelope.input.get("suite_id"),
        )
        return res.model_dump(mode="json")
