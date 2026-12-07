# AGENTS.md — `classloom` Guide for Coding Agents

## 1. Purpose & Core Consumption
`classloom` is the standalone Open Source evaluation runner, competency skill-pack server, post-quantum ML-DSA-65 trust badge verifier, and incident regression-case converter (`agent-suite-classloom`). It consumes `agent-suite-oss>=0.2.0` from PyPI (`core_auth`, `core_a2a`, `core_mcp`).

## 2. Clean Architecture Folder Map (`src/classloom/`)
Dependencies point strictly **inward**: `interfaces -> application / infrastructure -> domain`.

- **`domain/`** *(zero framework/IO imports)*
  - `entities.py`: `ExpectedBehavior`, `EvalCase`, `EvalSuite`, `TargetTrace`, `CaseAttemptResult`, `CaseSummary`, `EvalRunReport`, `SkillPack`, `IncidentConversionResult`
  - `evaluator.py`: deterministic `evaluate_trace()`
  - `incident_builder.py`: `build_regression_case_dict()`
  - `ports.py`: `TargetAdapter`, `ClassloomRepository`, `SuiteSerializer`, `SkillPackCatalog` (`Protocol`s)
- **`application/`** *(use cases + runner orchestrating domain & ports)*
  - `eval_runner.py`: `EvalRunner` (N-attempt reliability scorer)
  - `use_cases/evaluations.py`: `EvaluationUseCases` (`register_suite_yaml`, `run_eval`)
  - `use_cases/skill_packs.py`: `SkillPackUseCases` (`get_skill_pack`)
  - `use_cases/badge_verification.py`: `BadgeVerificationUseCase` (`verify_badge`)
  - `use_cases/incidents.py`: `IncidentUseCases` (`submit_incident`)
  - `service.py`: `ClassloomService` facade composing all use-case classes
- **`infrastructure/`** *(concrete adapters)*
  - `config/settings.py`: `ClassloomSettings.from_env()` & zero-dependency `.env` loader
  - `catalog/builtin_suites.py`: `BUILTIN_SUITE_YAMLS`, `BUILTIN_SKILL_PACKS`, `InMemorySkillPackCatalog`
  - `serialization/yaml_suite_serializer.py`: `load_suite_yaml()`, `YamlSuiteSerializer` (PyYAML isolated here)
  - `adapters/a2a_target_adapter.py`: `A2ATargetAdapter` invoking remote A2A targets via `httpx`
  - `persistence/`: `ClassloomStore` (SQLite), `PostgresClassloomStore`, and plug-and-play DSN factory `create_classloom_store`
- **`interfaces/`** *(composition root + delivery)*
  - `container.py`: `build_container()` (seeds built-in + disk suites & wires `ClassloomService`)
  - `schemas.py`: `RegisterSuiteBody`
  - `mcp_tools.py`: `register_mcp_tools()`
  - `a2a_skills.py`: `register_a2a_skills()`
  - `http_routes.py`: `build_oss_router()` (`/oss/suites`)
  - `app.py`: `create_app()` and `create_app_from_env()` entrypoints
  - `cli.py` / `__main__.py`: CLI runner (`python -m classloom`)

## 3. Where to Implement New Features
- **New trace assertion / rubric type:** extend `ExpectedBehavior` in `domain/entities.py` and `evaluate_trace()` in `domain/evaluator.py`.
- **New target protocol adapter (e.g., MCP target runner):** implement `TargetAdapter` under `src/classloom/infrastructure/adapters/`.
- **New built-in suite or skill pack:** update `infrastructure/catalog/builtin_suites.py`.
- **New MCP tool, A2A skill, or REST endpoint:** add to `interfaces/mcp_tools.py`, `interfaces/a2a_skills.py`, or `interfaces/http_routes.py`.

## 4. Non-Negotiable Rules
1. Keep `agent-suite-oss>=0.2.0` pointed at PyPI in `pyproject.toml` (never import `perkfold` or `huntline`).
2. Preserve `http`/`https` scheme validation in `A2ATargetAdapter.invoke()` and ML-DSA-65 + revocation checks in `BadgeVerificationUseCase`.
3. `tests/unit/test_architecture.py` enforces layer import direction; Ruff enforces `E, W, F, I, N, UP, B, SIM, C90` (`max-complexity = 12`).

## 5. Verification Commands
```bash
uv run ruff check src tests
uv run pytest -v
```
