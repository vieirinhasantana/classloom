"""Plug-and-play persistence factory selecting SQLite or PostgreSQL from a DSN."""

from __future__ import annotations

from pathlib import Path

from classloom.domain.ports import ClassloomRepository
from classloom.infrastructure.persistence.postgres_connection import (
    is_postgres_dsn,
    normalize_sqlite_path,
)
from classloom.infrastructure.persistence.postgres_store import PostgresClassloomStore
from classloom.infrastructure.persistence.sqlite_store import ClassloomStore


def create_classloom_store(dsn: str | Path = ":memory:") -> ClassloomRepository:
    """Create PostgresClassloomStore for postgresql:// DSNs or ClassloomStore otherwise."""
    if is_postgres_dsn(dsn):
        return PostgresClassloomStore(str(dsn))
    return ClassloomStore(normalize_sqlite_path(dsn))
