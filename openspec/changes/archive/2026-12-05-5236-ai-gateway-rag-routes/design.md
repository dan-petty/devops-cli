# Design

## Decisions

- Use `model_app` sub-Typer (`app.add_typer(model_app, name="model")`) with `@model_app.command("info")` in `src/devops_cli/commands/ai_gateway.py`, producing `devops ai gateway model info` and MCP tool `ai_gateway_model_info`.
- Share `parse_keep_alive(raw: str | int) -> str | int` from `src/devops_cli/ai/ai_plans.py` between `commands/ai.py` (`prewarm`) and `plan_ai_prewarm`, serializing with `json.dumps` so `--keep-alive -1` transmits JSON number `-1` in both dry-run and live calls.
- Have every RAG plan builder (`clear`, `drift`, `ingest`, `index`, `index_kb`, `query`) read default collection names via `rag_collection_names()`, deduplicating `(code_col, docs_col)` in `plan_ai_rag_clear` when unified (`{prefix}_rag`), and change `plan_ai_rag_query` to `/points/query`.
- Add optional `expected_path: str | None = None` to `CoveredApiCommand` and `check_api_command_name` in `tests/commands/test_api_command_names.py` for multi-segment literal routes (`GET /model/info` -> `devops ai gateway model info`).

## Rejected alternatives

- Keep `ai gateway routes`, `ai preload`, or `ai rag search` as aliases: violates ADR 0037 one-command-per-route naming.
- Send `keep_alive` as `"keep_alive": "-1"` string: changes the JSON type previously sent by `ai preload`.
- Call `resolve_rag_components()` inside dry-run plans: constructs Qdrant and embedder clients unnecessarily and fails when `qdrant.url` is unset.
