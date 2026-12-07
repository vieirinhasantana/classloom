"""HTTP/A2A target agent adapter with loop-scoped pooled AsyncClient."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from types import TracebackType
from urllib.parse import urlparse

import httpx

from classloom.domain.entities import EvalCase, TargetTrace


def _is_forbidden_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_target_url(target_url: str, *, allow_private_hosts: bool = True) -> None:
    """Validate target agent URL scheme and optionally enforce anti-SSRF host checks."""
    parsed = urlparse(target_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Unsupported target_agent_url: {target_url!r}")
    if allow_private_hosts:
        return

    host = parsed.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError(f"Private target_agent_url host is not allowed: {host!r}")
    try:
        ipaddress.ip_address(host)
        resolved = [host]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            resolved = [str(info[4][0]) for info in infos]
        except OSError as exc:
            raise ValueError(f"Target DNS resolution failed for {host!r}: {exc}") from exc

    for candidate_ip in resolved:
        if _is_forbidden_ip(candidate_ip):
            raise ValueError(f"Private target_agent_url host is not allowed: {candidate_ip!r}")


class A2ATargetAdapter:
    """Invokes a target agent's A2A /a2a/tasks endpoint via pooled httpx connections."""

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

    async def __aenter__(self) -> A2ATargetAdapter:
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
        base = target_url.rstrip("/")
        endpoint = base if base.endswith("/a2a/tasks") else f"{base}/a2a/tasks"

        client = self._get_client()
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
