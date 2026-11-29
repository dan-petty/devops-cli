# Proposal: #5395

## Why
`src/devops_cli/ai/ai_plans.py` still falls back to `"http://localhost:11434"`, `"https://api.openai.com/v1"`, `DEFAULT_AI_GATEWAY_URL`, and `DEFAULT_QDRANT_URL` in nine list/scalar sites across `_get_llm_chat_target`, `_get_llm_embedding_target`, `_resolve_gateway_base`, `_get_qdrant_target`, and the plan builders (`plan_ai_agents`, `plan_ai_benchmark`, `plan_ai_chat`, `plan_ai_models`, `plan_ai_preload`, `plan_ai_prewarm`, `plan_ai_test`). Meanwhile `.ast-grep/rules/net-localhost-fallback.yml` only catches scalar loopbacks and misses `or ["http://localhost:..."]` list fallbacks (#1165, #5345). Closes #5395.

## What Changes
- Extract `resolve_ai_plan_base(task: str | None = None) -> tuple[str, str]` into `src/devops_cli/ai/endpoints.py` and reuse it in both `src/devops_cli/review/review_plans.py` and `src/devops_cli/ai/ai_plans.py`.
- Update `ai_plans.py` helpers and plan builders to resolve targets via `resolve_ai_plan_base()` and configured settings (`<ai.ollama_urls>`, `<ai.gateway_url>`, `<qdrant.url>` placeholders when unset) and remove `DEFAULT_AI_GATEWAY_URL` and `DEFAULT_QDRANT_URL` imports.
- Extend `.ast-grep/rules/net-localhost-fallback.yml` to also match list literals `or ["http://localhost:..."]` and add the corresponding invalid test case in `.ast-grep/rule-tests/net-localhost-fallback-test.yml`.

## Capabilities
- `configured-service-urls` (modified): extend dry-run plan placeholder and configured URL resolution to AI dry-run plans (`ai_plans.py`) and list-form localhost fallback rejection.

## Impact
- AI, RAG, and gateway dry runs continue to exit `0` with zero requests and display configured endpoints or `<setting>` placeholders when unconfigured.
- No runtime client behavior or config schema changes.
- Rollback: `git revert`.

## Feasibility
- Confirmed all 9 localhost/default fallback sites and `DEFAULT_AI_GATEWAY_URL` / `DEFAULT_QDRANT_URL` imports in `src/devops_cli/ai/ai_plans.py` on `origin/main`.
- `resolve_ai_endpoint` already raises `ConfigurationError` with `.key` for `ai.gateway_url` and `ai.ollama_urls`, and `review_plans._resolved_base` already demonstrates the shared placeholder helper pattern (#5345).

## Existing Tool Considered
- Uses existing `resolve_ai_endpoint` in `src/devops_cli/ai/endpoints.py` and the project's `ast-grep` construct gate rather than building a custom resolver or linter.
