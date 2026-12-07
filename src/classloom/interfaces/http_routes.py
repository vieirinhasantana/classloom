"""Local OSS REST endpoints for classloom-oss."""

from __future__ import annotations

import asyncio
from typing import Any

from core_auth import RevocationStore
from fastapi import APIRouter, HTTPException

from classloom.application.service import ClassloomService
from classloom.interfaces.schemas import RegisterSuiteBody, RevocationBody


def _register_revocation_routes(
    router: APIRouter, revocation_store: RevocationStore | None
) -> None:
    if revocation_store is None:
        return

    @router.post("/revocations")
    async def revoke_item(body: RevocationBody) -> dict[str, str | None]:
        await asyncio.to_thread(revocation_store.revoke, body.item_id, reason=body.reason)
        return {"revoked": body.item_id, "reason": body.reason}

    @router.get("/revocations")
    async def list_revocations() -> dict[str, list[str]]:
        items = await asyncio.to_thread(revocation_store.list_revoked)
        return {"revoked_ids": items}


def build_oss_router(
    service: ClassloomService,
    *,
    revocation_store: RevocationStore | None = None,
) -> APIRouter:
    """Build local OSS REST endpoints for registering evaluation suites and revocations."""
    router = APIRouter(prefix="/oss", tags=["classloom-oss"])

    @router.post("/suites")
    async def register_suite(body: RegisterSuiteBody) -> dict[str, Any]:
        try:
            suite = await asyncio.to_thread(service.register_suite_yaml, body.yaml_spec)
            return suite.model_dump(mode="json")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/suites")
    async def list_suites() -> list[dict[str, Any]]:
        suites = await asyncio.to_thread(service.list_suites)
        return [s.model_dump(mode="json") for s in suites]

    @router.get("/runs")
    async def list_runs(suite_id: str | None = None) -> list[dict[str, Any]]:
        runs = await asyncio.to_thread(service.list_eval_runs, suite_id=suite_id)
        return [r.model_dump(mode="json") for r in runs]

    @router.get("/runs/compare")
    async def compare_runs(baseline: str, candidate: str) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(service.compare_eval_runs, baseline, candidate)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/incidents")
    async def list_incidents() -> list[dict[str, str]]:
        return await asyncio.to_thread(service.list_incidents)

    _register_revocation_routes(router, revocation_store)
    return router
