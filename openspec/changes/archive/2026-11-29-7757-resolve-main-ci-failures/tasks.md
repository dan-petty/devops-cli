# Tasks

## 1. Test and comment fixes

- [x] 1.1 Update `tests/ai/test_ai_plans_configured_urls.py` to drop private `_get_llm_*_target` imports and pass `context` to `plan_ai_ask_jev`
  - Verification: `$ uv run pytest -q tests/ai/test_ai_plans_configured_urls.py`
- [x] 1.2 Update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment in `src/devops_cli/config/constants.py` to 32 ADRs and 9230 tokens
  - Verification: `$ uv run pytest -q tests/roadmap/test_roadmap_adr.py`

## 2. Verification

- [x] 2.1 Verify `test-tree`, `docs`, `lint`, `format`, and `openspec` checks pass
  - Verification: `$ uv run devops ci --check --only test-tree,docs,lint,format,openspec`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
