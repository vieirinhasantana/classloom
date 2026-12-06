"""Persistence adapters and plug-and-play DSN factory for classloom-oss."""

from classloom.infrastructure.persistence.factory import create_classloom_store
from classloom.infrastructure.persistence.postgres_connection import (
    is_postgres_dsn,
    normalize_sqlite_path,
)
from classloom.infrastructure.persistence.postgres_store import PostgresClassloomStore
from classloom.infrastructure.persistence.sqlite_store import ClassloomStore

__all__ = [
    "ClassloomStore",
    "PostgresClassloomStore",
    "create_classloom_store",
    "is_postgres_dsn",
    "normalize_sqlite_path",
]
