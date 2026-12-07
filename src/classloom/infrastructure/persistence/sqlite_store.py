"""Local SQLite store for classloom-oss (suites, eval_runs, incidents)."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from classloom.domain.entities import EvalRunReport, EvalSuite
from classloom.infrastructure.serialization.yaml_suite_serializer import load_suite_yaml

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS suites (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    visibility TEXT NOT NULL,
    yaml_spec TEXT NOT NULL,
    pass_threshold REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    suite_id TEXT NOT NULL,
    score REAL NOT NULL,
    passed INTEGER NOT NULL,
    trace_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    source_system TEXT NOT NULL,
    raw_trace_json TEXT NOT NULL,
    converted_case_yaml TEXT NOT NULL
);
"""


class ClassloomStore:
    """Thread-safe local SQLite store implementing ClassloomRepository."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            self._db_path,
            isolation_level=None,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            if self._db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(_SCHEMA_SQL)

    def upsert_suite(self, suite: EvalSuite, yaml_spec: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO suites (id, slug, domain, visibility, yaml_spec, pass_threshold)
                VALUES (?, ?, ?, ?, ?, ?)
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
        with self._lock:
            row = self._conn.execute(
                "SELECT yaml_spec FROM suites WHERE id = ? OR slug = ?",
                (suite_id, suite_id),
            ).fetchone()
            return load_suite_yaml(row["yaml_spec"]) if row is not None else None

    def get_suite_yaml(self, suite_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT yaml_spec FROM suites WHERE id = ? OR slug = ?",
                (suite_id, suite_id),
            ).fetchone()
            return str(row["yaml_spec"]) if row is not None else None

    def list_suites(self) -> list[EvalSuite]:
        with self._lock:
            rows = self._conn.execute("SELECT yaml_spec FROM suites ORDER BY id").fetchall()
        return [load_suite_yaml(r["yaml_spec"]) for r in rows]

    def save_eval_run(
        self,
        report: EvalRunReport,
        *,
        org_id: str = "local",
        agent_id: str = "unknown",
        model_name: str = "local",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO eval_runs (
                    id, org_id, agent_id, model_name, suite_id, score, passed,
                    trace_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        with self._lock:
            if suite_id is not None:
                rows = self._conn.execute(
                    "SELECT trace_json FROM eval_runs WHERE suite_id = ? ORDER BY created_at DESC",
                    (suite_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT trace_json FROM eval_runs ORDER BY created_at DESC"
                ).fetchall()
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
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO incidents (
                    id, org_id, agent_id, source_system, raw_trace_json, converted_case_yaml
                ) VALUES (?, ?, ?, ?, ?, ?)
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
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, agent_id, source_system, converted_case_yaml FROM incidents"
            ).fetchall()
        return [dict(r) for r in rows]

    def ping(self) -> bool:
        """Check SQLite connection readiness with a lightweight SELECT 1 probe."""
        try:
            with self._lock:
                self._conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    def close(self) -> None:
        with self._lock:
            self._conn.close()
            self._last_closed = datetime.now(UTC)
