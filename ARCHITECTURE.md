# Architecture — `classloom`

`classloom` follows **Clean Architecture** and **Ports & Adapters** on top of PyPI `agent-suite-oss`.

```text
interfaces/ (app.py, container.py, mcp_tools.py, a2a_skills.py, http_routes.py)
   ├── wires YAML, SQLite, A2A adapter, catalog ──▶ infrastructure/
   └── invokes runner & use cases ─────────────────▶ application/ (EvalRunner + 4 use cases)
                                                           │
                                                           ▼
                                                        domain/ (Entities, Evaluator, Ports)
```

- **Domain (`src/classloom/domain/`)**: Pure Pydantic schemas, deterministic `evaluate_trace()`, `build_regression_case_dict()`, and `Protocol` ports.
- **Application (`src/classloom/application/`)**: `EvalRunner` plus `evaluations`, `skill_packs`, `badge_verification`, and `incidents` use cases composed in `ClassloomService`.
- **Infrastructure (`src/classloom/infrastructure/`)**: Built-in `catalog/`, `YamlSuiteSerializer`, `A2ATargetAdapter`, and SQLite `ClassloomStore`.
- **Interfaces (`src/classloom/interfaces/`)**: Composition root (`container.py`), MCP tools, A2A skills, and REST routes exposed via `create_app()`.
