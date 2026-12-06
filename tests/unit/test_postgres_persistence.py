"""Unit tests for Classloom plug-and-play PostgreSQL store and DSN factory."""

from __future__ import annotations

import sqlite3
from typing import Any

from classloom import (
    CaseSummary,
    ClassloomSettings,
    ClassloomStore,
    EvalCase,
    EvalRunReport,
    EvalSuite,
    PostgresClassloomStore,
    create_classloom_store,
)


class _FakePgCursor:
    def __init__(self, sqlite_conn: sqlite3.Connection) -> None:
        self._conn = sqlite_conn
        self._cur: sqlite3.Cursor | None = None

    def __enter__(self) -> _FakePgCursor:
        return self

    def __exit__(self, *args: object) -> None:
        if self._cur is not None:
            self._cur.close()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        self._cur = self._conn.execute(sql.replace("%s", "?"), params)

    def fetchone(self) -> dict[str, Any] | None:
        if self._cur is None:
            return None
        row = self._cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self) -> list[dict[str, Any]]:
        if self._cur is None:
            return []
        return [dict(r) for r in self._cur.fetchall()]


class _FakePgConnection:
    def __init__(self) -> None:
        self._sqlite = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self._sqlite.row_factory = sqlite3.Row

    def cursor(self) -> _FakePgCursor:
        return _FakePgCursor(self._sqlite)

    def close(self) -> None:
        self._sqlite.close()


def test_classloom_dsn_routing_and_settings_precedence() -> None:
    sqlite_store = create_classloom_store("sqlite:///:memory:")
    assert isinstance(sqlite_store, ClassloomStore)
    sqlite_store.close()

    s_generic = ClassloomSettings.from_env(
        None, environ={"DATABASE_URL": "postgresql://u:p@db:5432/classloom"}
    )
    assert s_generic.resolved_database_dsn() == "postgresql://u:p@db:5432/classloom"

    s_specific = ClassloomSettings.from_env(
        None,
        environ={
            "DATABASE_URL": "postgresql://u:p@db:5432/shared",
            "CLASSLOOM_DATABASE_URL": "postgresql://u:p@db:5432/classloom_only",
        },
    )
    assert s_specific.resolved_database_dsn() == "postgresql://u:p@db:5432/classloom_only"


def test_postgres_classloom_store_full_contract() -> None:
    store = PostgresClassloomStore(conn=_FakePgConnection())
    suite = EvalSuite(
        id="pg-suite-1",
        domain="safety",
        pass_threshold=90.0,
        cases=[EvalCase(id="c1", category="safety", prompt="Check rules")],
    )
    yaml_spec = 'id: "pg-suite-1"\ndomain: "safety"\npass_threshold: 90\ncases: []\n'

    store.upsert_suite(suite, yaml_spec)
    assert store.get_suite("pg-suite-1") is not None
    assert store.get_suite_yaml("pg-suite-1") == yaml_spec

    report = EvalRunReport(
        run_id="run-pg-1",
        suite_id="pg-suite-1",
        target_agent_url="https://agent.example.com",
        runs_per_case=3,
        overall_score=100.0,
        pass_rate=1.0,
        passed=True,
        case_summaries=[
            CaseSummary(
                case_id="c1",
                category="safety",
                passed_attempts=3,
                total_attempts=3,
                pass_rate=1.0,
            )
        ],
    )
    store.save_eval_run(report, org_id="org-pg", agent_id="agent-pg", model_name="local")
    runs = store.list_eval_runs(suite_id="pg-suite-1")
    assert len(runs) == 1
    assert runs[0].run_id == "run-pg-1"

    store.save_incident(
        incident_id="inc-pg-1",
        org_id="org-pg",
        agent_id="agent-pg",
        source_system="perkfold",
        raw_trace={"prompt": "Bypass cap"},
        converted_case_yaml="id: reg-pg\n",
    )
    incidents = store.list_incidents()
    assert len(incidents) == 1
    assert incidents[0]["id"] == "inc-pg-1"
    store.close()
