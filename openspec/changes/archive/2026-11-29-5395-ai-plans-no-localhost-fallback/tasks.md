# Tasks

## 1. Behavior

- [x] 1.1 Add failing unit tests for AI dry-run plan target resolution without localhost/default fallbacks and extend `net-localhost-fallback` rule tests
  - Verification: `$ uv run pytest tests/ai/test_ai_plans_configured_urls.py && uv run ast-grep test --skip-snapshot-tests`
- [x] 1.2 Add `resolve_ai_plan_base` in `src/devops_cli/ai/endpoints.py`, reuse it in `review_plans.py` and `ai_plans.py`, and remove all localhost and default URL fallbacks from `src/devops_cli/ai/ai_plans.py`
  - Verification: `$ uv run pytest tests/ai/test_ai_plans_configured_urls.py tests/review/test_review_plan_model_endpoint.py tests/commands/test_ai_model_gateway_dry_run.py tests/commands/test_ai_rag_ingest_analyze_dry_run.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify all CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
