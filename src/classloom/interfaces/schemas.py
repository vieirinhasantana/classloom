"""HTTP request DTO schemas for classloom-oss."""

from __future__ import annotations

from pydantic import BaseModel


class RegisterSuiteBody(BaseModel):
    """Payload for POST /oss/suites."""

    yaml_spec: str


class RevocationBody(BaseModel):
    """Payload for POST /oss/revocations."""

    item_id: str
    reason: str | None = None
