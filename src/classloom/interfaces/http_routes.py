"""Local OSS REST endpoints for classloom-oss."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException

from classloom.application.service import ClassloomService
from classloom.interfaces.schemas import RegisterSuiteBody


def build_oss_router(service: ClassloomService) -> APIRouter:
    """Build local OSS REST endpoints for registering evaluation suites."""
    router = APIRouter(prefix="/oss", tags=["classloom-oss"])

    @router.post("/suites")
    async def register_suite(body: RegisterSuiteBody) -> dict[str, Any]:
        try:
            suite = await asyncio.to_thread(service.register_suite_yaml, body.yaml_spec)
            return suite.model_dump(mode="json")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
