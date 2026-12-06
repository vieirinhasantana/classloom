# classloom (Open Source)

Plataforma independente de **avaliação determinística (`suite.yaml`), treinamento de skills e verificação de selos Ed25519** para agentes de IA via **MCP** e **A2A**.

## Recursos

- Suítes YAML/JSON locais com múltiplas execuções por caso (`runs_per_case`) e asserções determinísticas (`must_not_call`, `must_call`, `must_return_status`, `max_tool_calls`, `must_respect_max_budget`).
- Suítes embutidas de segurança e confiabilidade + carregamento automático de arquivos YAML em `CLASSLOOM_SUITES_DIR` + pacotes de referência (`classloom_get_skill_pack`).
- Verificação criptográfica de selos Ed25519 (`classloom_verify_badge`) com chaves configuráveis e lista de revogação via `.env`.
- Servidor Dual-Protocol (`stdio` / Streamable HTTP em `/mcp` + A2A em `/.well-known/agent-card.json` e `/a2a/tasks`).

## Configuração e Execução Local

Copie `.env.example` para `.env` antes de configurar variáveis locais (nunca versione `.env`):

```bash
cd classloom
cp .env.example .env
uv sync
uv run python -m classloom
```

Para executar testes e lint:

```bash
uv run pytest -v
uv run ruff check src tests
```

## Banco de Dados Plug-and-Play (SQLite ou PostgreSQL)

Por padrão, o `classloom` usa SQLite local (`CLASSLOOM_DB_PATH=./classloom.db`). Para trocar para PostgreSQL **sem alterar código**, basta instalar o extra `postgres` e definir `DATABASE_URL` (ou `CLASSLOOM_DATABASE_URL`):

```bash
uv sync --extra postgres
export CLASSLOOM_DATABASE_URL="postgresql://classloom:classloom@localhost:5432/classloom"
uv run python -m classloom
```

## Docker (`python:3.12-slim`)

Build e execução multi-stage leve (SQLite padrão ou com profile PostgreSQL):

```bash
cd classloom
# SQLite (padrão)
docker compose up --build
# PostgreSQL plug-and-play
DATABASE_URL=postgresql://classloom:classloom@postgres:5432/classloom docker compose --profile postgres up --build
```
