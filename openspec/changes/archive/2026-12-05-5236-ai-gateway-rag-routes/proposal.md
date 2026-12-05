# Proposal: #5236

## Why

The AI command names and dry-run plans do not match the HTTP routes they call: `ai gateway routes` hides `GET /model/info`, `ai preload` duplicates `ai prewarm`, `ai rag search` aliases `ai rag query`, `plan_ai_rag_query` prints `points/search` instead of `points/query`, and RAG plans ignore `qdrant.collection_prefix`.

## What Changes

- Replace `devops ai gateway routes` with `devops ai gateway model info` (`model_app` sub-Typer in `commands/ai_gateway.py`) and rename its dry-run plan to `plan_ai_gateway_model_info`.
- Update `CONST_MCP_EXPOSURE_TABLE` (`("ai", "gateway", "model", "info")`), `mcp/generator.py`, tests, MCP snapshot, and generated docs to expose `ai_gateway_model_info` instead of `ai_gateway_routes`.
- Fold `devops ai preload` into `devops ai prewarm`, remove `plan_ai_preload`, parse numeric `--keep-alive` strings (such as `-1`) as JSON numbers in `parse_keep_alive`, and serialize `plan_ai_prewarm` with `json.dumps`.
- Remove `@app.command("search")` from `commands/rag.py`, update `plan_ai_rag_query` to `POST /collections/<c>/points/query`, and resolve collection names in all RAG plans via `rag_collection_names()`.
- Extend `check_api_command_name` and `CoveredApiCommand` with an optional `expected_path` override for `ai gateway model info`.

## Capabilities

- `ai-gateway-rag-routes`: Align AI gateway, prewarm, and RAG command paths and dry-run plans with upstream API routes and settings.
- `ai-gateway-routing`: Rename `ai_gateway_routes` and `devops ai gateway routes` to `ai_gateway_model_info` and `devops ai gateway model info`.
- `ai-prewarm`: Remove `devops ai preload` and send numeric `keep_alive` values unquoted.

## Impact

- Users invoke `devops ai gateway model info`, `devops ai prewarm --keep-alive -1`, and `devops ai rag query`.
- Old paths `devops ai gateway routes`, `devops ai preload`, and `devops ai rag search` exit with code 2.
- All RAG dry-run plans respect `qdrant.collection_prefix` through `rag_collection_names()`.

## Feasibility

Verified in `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/ai/mcp/generator.py`, and `tests/commands/test_api_command_names.py`. Note that after `#4971`, `rag_collection_names()` returns `(f"{prefix}_rag", f"{prefix}_rag")`.

## Existing Tool Considered

None found; LiteLLM, Ollama, and Qdrant HTTP references determine the route names, while internal Typer command registration, dry-run plan builders, and MCP tables require direct repository edits.
