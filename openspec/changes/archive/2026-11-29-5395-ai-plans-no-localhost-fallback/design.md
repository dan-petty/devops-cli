# Design

## Decisions
- Move `_resolved_base(task: str | None = None) -> tuple[str, str]` from `src/devops_cli/review/review_plans.py` to `resolve_ai_plan_base(task: str | None = None)` in `src/devops_cli/ai/endpoints.py` so both review plans and AI plans share identical endpoint and placeholder behavior (`<ai.gateway_url>`, `<ai.ollama_urls>`, `<ai.provider>`).
- Map resolved providers in `_get_llm_chat_target()` (`ollama` -> `/api/chat`, `claude` -> `/v1/messages`, else `/chat/completions`), `_get_llm_embedding_target()` (`ollama` -> `/api/embeddings`, else `/embeddings`), and `plan_ai_models()` (`ollama` -> `/api/tags`, else `/models`), while `_resolve_gateway_base()` and `_get_qdrant_target()` emit `<ai.gateway_url>` and `<qdrant.url>` placeholders when unset.
- Extend `.ast-grep/rules/net-localhost-fallback.yml` regex to `\bor\s+(\[\s*)?["'']https?://(localhost|127\.0\.0\.1|::1)` so list fallbacks like `or ["http://localhost:11434"]` are blocked by the construct gate across `src/`.

## Rejected alternatives
- Duplicating `_resolved_base` in `ai_plans.py` instead of sharing `resolve_ai_plan_base` in `endpoints.py` was rejected to avoid drift between review and AI dry-run plans.
- Raising `ConfigurationError` during `--dry-run` planning was rejected because dry-run contract #412 requires dry runs to exit `0` with zero requests and display the request plan.
