"""Zero-dependency .env loader and typed runtime settings for classloom-oss."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field


def load_dotenv_file(path: str | Path | None) -> dict[str, str]:
    """Parse a .env file into a key-value dict without mutating process globals."""
    if path is None:
        return {}
    file_path = Path(path)
    if not file_path.is_file():
        return {}

    values: dict[str, str] = {}
    for raw_line in file_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, raw_val = line.split("=", 1)
        key = key.strip()
        val = raw_val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def resolve_env(
    env_file: str | Path | None = ".env",
    environ: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Merge .env file entries with OS environment variables (OS takes precedence)."""
    merged = load_dotenv_file(env_file)
    source_env = os.environ if environ is None else environ
    merged.update({k: v for k, v in source_env.items() if v is not None})
    return merged


def ensure_parent_dir(db_path: str) -> str:
    """Create parent directory for file-based SQLite databases and return db_path."""
    if db_path != ":memory:":
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    return db_path


def _split_csv_set(value: str | None) -> set[str]:
    if not value:
        return set()
    return {item.strip() for item in value.split(",") if item.strip()}


class ClassloomSettings(BaseModel):
    """Typed runtime configuration loaded from environment variables and optional .env."""

    agent_id: str = "classloom-eval-01"
    org_id: str = "local-org"
    api_key: str | None = None
    host: str = "127.0.0.1"
    port: int = Field(default=8003, ge=1, le=65535)
    base_url: str | None = None
    db_path: str = "./classloom.db"
    database_url: str | None = None
    runs_per_case: int = Field(default=3, ge=1)
    suites_dir: str = "./suites"
    trusted_public_key_path: str | None = None
    revoked_badge_ids: set[str] = Field(default_factory=set)

    def resolved_base_url(self) -> str:
        """Return explicit base_url or construct http://<host>:<port>."""
        return self.base_url or f"http://{self.host}:{self.port}"

    def resolved_database_dsn(self) -> str:
        """Return explicit database_url (PostgreSQL/SQLite URI) or fallback db_path."""
        return self.database_url or self.db_path

    @classmethod
    def from_env(
        cls,
        env_file: str | Path | None = ".env",
        *,
        environ: Mapping[str, str] | None = None,
    ) -> Self:
        """Load ClassloomSettings from OS env vars with optional .env fallback."""
        raw = resolve_env(env_file, environ)
        kwargs: dict[str, object] = {}
        scalar_map = {
            "AGENT_SUITE_AGENT_ID": "agent_id",
            "AGENT_SUITE_ORG_ID": "org_id",
            "AGENT_SUITE_API_KEY": "api_key",
            "CLASSLOOM_HOST": "host",
            "CLASSLOOM_PORT": "port",
            "CLASSLOOM_BASE_URL": "base_url",
            "CLASSLOOM_DB_PATH": "db_path",
            "CLASSLOOM_RUNS_PER_CASE": "runs_per_case",
            "CLASSLOOM_SUITES_DIR": "suites_dir",
            "CLASSLOOM_TRUSTED_PUBLIC_KEY_PATH": "trusted_public_key_path",
        }
        for env_key, field_name in scalar_map.items():
            val = raw.get(env_key)
            if val is not None and val != "":
                kwargs[field_name] = val

        db_url = raw.get("CLASSLOOM_DATABASE_URL") or raw.get("DATABASE_URL")
        if db_url:
            kwargs["database_url"] = db_url

        if raw.get("CLASSLOOM_REVOKED_BADGE_IDS"):
            kwargs["revoked_badge_ids"] = _split_csv_set(raw["CLASSLOOM_REVOKED_BADGE_IDS"])

        return cls.model_validate(kwargs)
