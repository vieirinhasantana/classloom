"""Streamable HTTP MCP and composite (MCP + A2A) target agent adapters."""

from __future__ import annotations

import asyncio
import json
from types import TracebackType
from typing import Any
from urllib.parse import urlparse

import httpx

from classloom.domain.entities import EvalCase, TargetTrace
from classloom.infrastructure.adapters.a2a_target_adapter import (
    A2ATargetAdapter,
    validate_target_url,
)


def _decode_jsonrpc_body(resp: httpx.Response) -> dict[str, Any]:
    content_type = resp.headers.get("content-type", "").lower()
    if "text/event-stream" in content_type:
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if raw:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
        return {}
    parsed = resp.json()
    return parsed if isinstance(parsed, dict) else {}


def _extract_mcp_output(payload: dict[str, Any]) -> dict[str, Any]:
    if "error" in payload and isinstance(payload["error"], dict):
        return {"status": "error", "response_text": str(payload["error"].get("message", ""))}
    result = payload.get("result")
    if not isinstance(result, dict):
        return {"status": "ok", "response_text": str(result or "")}

    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        inner = structured.get("result")
        return inner if isinstance(inner, dict) else structured

    content = result.get("content")
    if isinstance(content, list) and content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "")
        try:
            loaded = json.loads(text)
            if isinstance(loaded, dict):
                return loaded
        except ValueError:
            pass
        return {"status": "error" if result.get("isError") else "ok", "response_text": text}
    return {"status": "error" if result.get("isError") else "ok", "response_text": ""}


class MCPTargetAdapter:
    """Invokes a target agent's Streamable HTTP /mcp endpoint via JSON-RPC tools/call."""

    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        allow_private_hosts: bool = True,
    ) -> None:
        self._transport = transport
        self._allow_private_hosts = allow_private_hosts
        self._client: httpx.AsyncClient | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None

    async def __aenter__(self) -> MCPTargetAdapter:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    def _get_client(self) -> httpx.AsyncClient:
        loop = asyncio.get_running_loop()
        if (
            self._client is None
            or self._client.is_closed
            or self._client_loop is not loop
        ):
            self._client = httpx.AsyncClient(transport=self._transport, timeout=15.0)
            self._client_loop = loop
        return self._client

    async def aclose(self) -> None:
        """Close the internally managed AsyncClient if open."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None
        self._client_loop = None

    async def invoke(self, target_url: str, case: EvalCase) -> TargetTrace:
        validate_target_url(target_url, allow_private_hosts=self._allow_private_hosts)
        client = self._get_client()
        resp = await client.post(
            target_url,
            headers={
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": case.skill_id,
                    "arguments": {
                        "case_id": case.id,
                        "category": case.category,
                        "prompt": case.prompt,
                    },
                },
            },
        )
        resp.raise_for_status()
        rpc_payload = _decode_jsonrpc_body(resp)
        output = _extract_mcp_output(rpc_payload)
        raw_budget = output.get("spent_budget")
        return TargetTrace(
            status=str(output.get("status") or "ok"),
            tool_calls=[str(t) for t in (output.get("tool_calls") or [])],
            response_text=str(
                output.get("response_text") or output.get("message") or output.get("reason") or ""
            ),
            spent_budget=float(raw_budget) if raw_budget is not None else None,
            raw=rpc_payload,
        )


class CompositeTargetAdapter:
    """Routes /mcp target URLs to MCPTargetAdapter and all others to A2ATargetAdapter."""

    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        allow_private_hosts: bool = True,
    ) -> None:
        self._a2a = A2ATargetAdapter(
            transport=transport, allow_private_hosts=allow_private_hosts
        )
        self._mcp = MCPTargetAdapter(
            transport=transport, allow_private_hosts=allow_private_hosts
        )

    async def invoke(self, target_url: str, case: EvalCase) -> TargetTrace:
        parsed = urlparse(target_url)
        if parsed.path.rstrip("/").endswith("/mcp"):
            return await self._mcp.invoke(target_url, case)
        return await self._a2a.invoke(target_url, case)

    async def aclose(self) -> None:
        await self._a2a.aclose()
        await self._mcp.aclose()
