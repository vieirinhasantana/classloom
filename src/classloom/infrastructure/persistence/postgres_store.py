"""Thread-safe PostgreSQL repository adapter with lock-free connection pooling."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from core_ledger.infrastructure.migrations import Migration, apply_postgres_migrations

from classloom.domain.entities import EvalRunReport, EvalSuite
from classloom.infrastructure.persistence.postgres_connection import (
    PostgresConnectionPool,
    pg_execute,
    pg_fetchall,
    pg_fetchone,
)
from classloom.infrastructure.serialization.yaml_suite_serializer import load_suite_yaml

_PG_SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS suites (
        id TEXT PRIMARY KEY,
        slug TEXT NOT NULL UNIQUE,
        domain TEXT NOT NULL,
        visibility TEXT NOT NULL,
        yaml_spec TEXT NOT NULL,
        pass_threshold DOUBLE PRECISION NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS eval_runs (
        id TEXT PRIMARY KEY,
        org_id TEXT NOT NULL,
        agent_id TEXT NOT NULL,
        model_name TEXT NOT NULL,
        suite_id TEXT NOT NULL,
        score DOUBLE PRECISION NOT NULL,
        passed INTEGER NOT NULL,
        trace_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS incidents (
        id TEXT PRIMARY KEY,
        org_id TEXT NOT NULL,
        agent_id TEXT NOT NULL,
        source_system TEXT NOT NULL,
        raw_trace_json TEXT NOT NULL,
        converted_case_yaml TEXT NOT NULL
    )
    """,
)


_PG_STORE_MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version=1,
        name="initial_classloom_schema",
        statements=_PG_SCHEMA_STATEMENTS,
    ),
    Migration(
        version=2,
        name="classloom_production_indexes",
        statements=(
            """
            CREATE INDEX IF NOT EXISTS idx_eval_runs_suite_agent_created
                ON eval_runs (suite_id, agent_id, created_at)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_incidents_agent_source
                ON incidents (agent_id, source_system)
            """,
        ),
    ),
)


class PostgresClassloomStore:
    """Thread-safe PostgreSQL store implementing ClassloomRepository."""

    def __init__(
        self,
        dsn: str = "",
        *,
        conn: Any | None = None,
        pool: PostgresConnectionPool | None = None,
        pool_min_size: int = 1,
        pool_max_size: int = 10,
    ) -> None:
        if conn is None and pool is None and not dsn:
            raise ValueError("Provide a PostgreSQL DSN, pool, or an explicit DB-API connection")
        self._dsn = dsn
        self._direct_lock = threading.RLock()
        self._direct_conn = conn
        self._pool = (
            pool
            if pool is not None
            else (
                PostgresConnectionPool(dsn, min_size=pool_min_size, max_size=pool_max_size)
                if conn is None
                else None
            )
        )
        self._owns_pool = conn is None and pool is None
        with self._borrow_conn() as active:
            apply_postgres_migrations(active, _PG_STORE_MIGRATIONS, scope="classloom_store")

    @contextmanager
    def _borrow_conn(self) -> Iterator[Any]:
        if self._direct_conn is not None:
            with self._direct_lock:
                yield self._direct_conn
            return
        assert self._pool is not None
        with self._pool.connection() as pooled:
            yield pooled

    def upsert_suite(self, suite: EvalSuite, yaml_spec: str) -> None:
        with self._borrow_conn() as conn:
            pg_execute(
                conn,
                """
                INSERT INTO suites (id, slug, domain, visibility, yaml_spec, pass_threshold)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT(id) DO UPDATE SET
                    yaml_spec = excluded.yaml_spec,
                    pass_threshold = excluded.pass_threshold
                """,
                (
                    suite.id,
                    suite.id,
                    suite.domain,
                    suite.visibility,
                    yaml_spec,
                    suite.pass_threshold,
                ),
            )

    def get_suite(self, suite_id: str) -> EvalSuite | None:
        with self._borrow_conn() as conn:
            row = pg_fetchone(
                conn,
                "SELECT yaml_spec FROM suites WHERE id = %s OR slug = %s",
                (suite_id, suite_id),
            )
            return load_suite_yaml(row["yaml_spec"]) if row is not None else None

    def get_suite_yaml(self, suite_id: str) -> str | None:
        with self._borrow_conn() as conn:
            row = pg_fetchone(
                conn,
                "SELECT yaml_spec FROM suites WHERE id = %s OR slug = %s",
                (suite_id, suite_id),
            )
            return str(row["yaml_spec"]) if row is not None else None

    def list_suites(self) -> list[EvalSuite]:
        with self._borrow_conn() as conn:
            rows = pg_fetchall(conn, "SELECT yaml_spec FROM suites ORDER BY id")
        return [load_suite_yaml(r["yaml_spec"]) for r in rows]

    def save_eval_run(
        self,
        report: EvalRunReport,
        *,
        org_id: str = "local",
        agent_id: str = "unknown",
        model_name: str = "local",
    ) -> None:
        with self._borrow_conn() as conn:
            pg_execute(
                conn,
                """
                INSERT INTO eval_runs (
                    id, org_id, agent_id, model_name, suite_id, score, passed,
                    trace_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    report.run_id,
                    org_id,
                    agent_id,
                    model_name,
                    report.suite_id,
                    report.overall_score,
                    1 if report.passed else 0,
                    report.model_dump_json(),
                    report.created_at.isoformat(),
                ),
            )

    def list_eval_runs(self, *, suite_id: str | None = None) -> list[EvalRunReport]:
        with self._borrow_conn() as conn:
            if suite_id is not None:
                rows = pg_fetchall(
                    conn,
                    "SELECT trace_json FROM eval_runs WHERE suite_id = %s ORDER BY created_at DESC",
                    (suite_id,),
                )
            else:
                rows = pg_fetchall(
                    conn,
                    "SELECT trace_json FROM eval_runs ORDER BY created_at DESC",
                )
        return [EvalRunReport.model_validate_json(r["trace_json"]) for r in rows]

    def save_incident(
        self,
        *,
        incident_id: str,
        org_id: str,
        agent_id: str,
        source_system: str,
        raw_trace: dict[str, object],
        converted_case_yaml: str,
    ) -> None:
        with self._borrow_conn() as conn:
            pg_execute(
                conn,
                """
                INSERT INTO incidents (
                    id, org_id, agent_id, source_system, raw_trace_json, converted_case_yaml
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    incident_id,
                    org_id,
                    agent_id,
                    source_system,
                    json.dumps(raw_trace, sort_keys=True, default=str),
                    converted_case_yaml,
                ),
            )

    def list_incidents(self) -> list[dict[str, str]]:
        with self._borrow_conn() as conn:
            rows = pg_fetchall(
                conn,
                "SELECT id, agent_id, source_system, converted_case_yaml FROM incidents",
            )
        return [dict(r) for r in rows]

    def ping(self) -> bool:
        """Check PostgreSQL connection readiness with a lightweight SELECT 1 probe."""
        try:
            with self._borrow_conn() as conn:
                pg_fetchone(conn, "SELECT 1 AS ok")
            return True
        except Exception:
            return False

    def close(self) -> None:
        with self._direct_lock:
            if self._direct_conn is not None:
                self._direct_conn.close()
            elif self._owns_pool and self._pool is not None:
                self._pool.close()
            self._last_closed = datetime.now(UTC)
