"""Command-line and container entrypoint for classloom-oss."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn
from core_auth import MLDSAKeyPair
from core_observability import configure_structured_logging

from classloom.infrastructure.config import ClassloomSettings
from classloom.interfaces.app import create_app_from_env
from classloom.interfaces.container import build_container


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for classloom."""
    parser = argparse.ArgumentParser(
        prog="classloom",
        description="Run the Classloom OSS agent evaluation MCP + A2A server.",
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Optional .env file path (default: .env)",
    )
    parser.add_argument(
        "--transport",
        choices=("http", "stdio"),
        default="http",
        help="Transport protocol to serve (default: http)",
    )
    parser.add_argument("--host", default=None, help="Override CLASSLOOM_HOST")
    parser.add_argument("--port", type=int, default=None, help="Override CLASSLOOM_PORT")
    parser.add_argument("--workers", type=int, default=None, help="Override CLASSLOOM_WORKERS")
    return parser


def build_keygen_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for `classloom keygen`."""
    parser = argparse.ArgumentParser(
        prog="classloom keygen",
        description="Generate a post-quantum ML-DSA-65 (FIPS 204) trust attestation keypair.",
    )
    parser.add_argument(
        "--private-out",
        required=True,
        help="Destination path for the ML-DSA-65 private key PEM (chmod 600)",
    )
    parser.add_argument(
        "--public-out",
        default=None,
        help="Optional public key PEM path (default: <private-out>.pub.pem)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing key files if present",
    )
    return parser


def _run_keygen(args: argparse.Namespace) -> int:
    private_path = Path(args.private_out).expanduser()
    public_path = (
        Path(args.public_out).expanduser()
        if args.public_out
        else Path(f"{private_path}.pub.pem")
    )
    if not args.force and (private_path.exists() or public_path.exists()):
        raise SystemExit(
            "Refusing to overwrite existing key file without --force: "
            f"{private_path} / {public_path}"
        )
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    pair = MLDSAKeyPair.generate()
    private_path.write_text(pair.private_pem(), encoding="utf-8")
    os.chmod(private_path, 0o600)
    public_path.write_text(pair.public_pem(), encoding="utf-8")
    os.chmod(public_path, 0o644)
    print(
        json.dumps(
            {
                "algorithm": "ML-DSA-65",
                "kid": pair.key_id,
                "private_key_path": str(private_path),
                "public_key_path": str(public_path),
            }
        )
    )
    return 0


def build_eval_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for `classloom eval` CI/CD runner mode."""
    parser = argparse.ArgumentParser(
        prog="classloom eval",
        description="Execute a Classloom eval suite against a target A2A/MCP agent.",
    )
    parser.add_argument("--target", required=True, help="Target A2A or MCP agent URL")
    parser.add_argument("--suite", required=True, help="Eval suite ID or slug")
    parser.add_argument("--runs", type=int, default=None, help="Override runs_per_case")
    parser.add_argument("--env-file", default=".env", help="Optional .env file path")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit raw JSON report")
    return parser


async def _run_cli_eval(args: argparse.Namespace) -> int:
    settings = ClassloomSettings.from_env(args.env_file)
    container = build_container(
        db_path=settings.resolved_database_dsn(),
        suites_dir=settings.suites_dir,
        default_runs_per_case=settings.runs_per_case,
        default_org_id=settings.org_id,
        default_agent_id=settings.agent_id,
        allow_private_targets=settings.allow_private_targets,
    )
    try:
        report = await container.service.run_eval(
            target_agent_url=args.target,
            suite_id=args.suite,
            runs_per_case=args.runs,
        )
    finally:
        await container.aclose()

    if args.as_json:
        print(report.model_dump_json(indent=2))
    else:
        status = "PASSED" if report.passed else "FAILED"
        print(
            json.dumps(
                {
                    "status": status,
                    "run_id": report.run_id,
                    "suite_id": report.suite_id,
                    "overall_score": report.overall_score,
                    "pass_rate": report.pass_rate,
                }
            )
        )
    return 0 if report.passed else 1


def main(argv: Sequence[str] | None = None) -> None:
    """Start Classloom server, run CI/CD `eval`, or generate ML-DSA-65 `keygen` keys."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "keygen":
        keygen_args = build_keygen_parser().parse_args(raw_argv[1:])
        raise SystemExit(_run_keygen(keygen_args))
    if raw_argv and raw_argv[0] == "eval":
        eval_args = build_eval_parser().parse_args(raw_argv[1:])
        raise SystemExit(asyncio.run(_run_cli_eval(eval_args)))

    args = build_parser().parse_args(raw_argv)
    settings = ClassloomSettings.from_env(args.env_file)
    if settings.log_json:
        configure_structured_logging()
    if args.transport == "stdio":
        app = create_app_from_env(args.env_file)
        app.state.mcp.run_stdio()
        return

    host = args.host or settings.host
    port = args.port or settings.port
    workers = args.workers or settings.workers
    if workers > 1:
        if settings.resolved_database_dsn() == ":memory:":
            raise SystemExit(
                "Multi-worker mode requires PostgreSQL or a file-backed database (not :memory:)."
            )
        settings.validate_runtime_security()
        if args.env_file:
            os.environ["AGENT_SUITE_ENV_FILE"] = str(args.env_file)
        uvicorn.run(
            "classloom.interfaces.app:create_app_from_runtime_env",
            factory=True,
            host=host,
            port=port,
            workers=workers,
            proxy_headers=True,
            forwarded_allow_ips="*",
            timeout_graceful_shutdown=30,
        )
        return

    app = create_app_from_env(args.env_file)
    uvicorn.run(
        app,
        host=host,
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
        timeout_graceful_shutdown=30,
    )
