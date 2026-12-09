# ai-gateway-rag-routes Specification

## Purpose

Align `devops ai gateway`, `devops ai prewarm`, and `devops ai rag` command paths and dry-run request plans with their HTTP API routes and configured Qdrant collection prefix.

## Requirements

### Requirement: Gateway model info command and dry run
The `devops ai gateway model info` command SHALL print `GET <gateway>/model/info` in its dry-run plan and SHALL send zero requests. `CONST_MCP_EXPOSURE_TABLE` and the MCP server SHALL expose `("ai", "gateway", "model", "info")` (`ai_gateway_model_info`) instead of `routes`.

#### Scenario: Dry run and MCP tool name
- **WHEN** `devops ai gateway model info --dry-run` runs and MCP tools are listed
- **THEN** the dry-run plan prints `GET <gateway>/model/info` with zero requests and the MCP server exposes `ai_gateway_model_info`

### Requirement: Removed AI command aliases exit 2
`devops ai gateway routes` *(example)*, `devops ai preload` *(example)*, and `devops ai rag search` *(example)* SHALL exit with code 2.

#### Scenario: Removed commands fail option parsing
- **WHEN** a test invokes `devops ai gateway routes` *(example)*, `devops ai preload` *(example)*, or `devops ai rag search` *(example)*
- **THEN** each invocation exits with code 2

### Requirement: Prewarm sends integer keep-alive values unquoted
`devops ai prewarm --keep-alive -1` SHALL parse numeric `keep_alive` inputs as integers and send `POST /api/generate` with `keep_alive` `-1` as a JSON number in both live execution and `plan_ai_prewarm`.

#### Scenario: Negative keep-alive via prewarm
- **WHEN** a test runs `devops ai prewarm --keep-alive -1` in dry-run JSON and live mode
- **THEN** the dry-run payload and `preload_models` call hold integer `-1`

### Requirement: RAG dry-run plans use configured collections and points/query
Each RAG dry-run plan in `src/devops_cli/ai/ai_plans.py` SHALL take default collections from `rag_collection_names()`, and `plan_ai_rag_query` SHALL target `POST /collections/<c>/points/query`.

#### Scenario: Prefix demo reaches every RAG plan
- **WHEN** `qdrant.collection_prefix` is `demo` and all RAG plans are built
- **THEN** Qdrant targets name only `demo_rag` and `plan_ai_rag_query` uses `/collections/demo_rag/points/query`
