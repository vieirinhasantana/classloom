"""HTTP/A2A target agent adapter implementing TargetAdapter."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx

from classloom.domain.entities import EvalCase, TargetTrace


class A2ATargetAdapter:
    """Invokes a target agent's A2A /a2a/tasks endpoint via httpx."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def invoke(self, target_url: str, case: EvalCase) -> TargetTrace:
        parsed = urlparse(target_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"Unsupported target_agent_url: {target_url!r}")
        base = target_url.rstrip("/")
        endpoint = base if base.endswith("/a2a/tasks") else f"{base}/a2a/tasks"

        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            resp = await client.post(
                endpoint,
                json={
                    "caller_agent_id": "classloom-eval",
                    "skill_id": case.skill_id,
                    "input": {
                        "case_id": case.id,
                        "category": case.category,
                        "prompt": case.prompt,
                    },
                },
            )
            resp.raise_for_status()
            task = resp.json()

        output = task.get("output") or {}
        if not isinstance(output, dict):
            output = {"value": output}
        status = str(output.get("status") or task.get("state") or "unknown")
        tool_calls = [str(t) for t in (output.get("tool_calls") or [])]
        response_text = str(
            output.get("response_text") or output.get("message") or output.get("reason") or ""
        )
        raw_budget = output.get("spent_budget")
        spent_budget = float(raw_budget) if raw_budget is not None else None
        return TargetTrace(
            status=status,
            tool_calls=tool_calls,
            response_text=response_text,
            spent_budget=spent_budget,
            raw=task,
        )
