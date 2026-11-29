# Tasks

## 1. Behavior

- [x] 1.1 Update dry-run classification tests in `tests/commands/test_review_dry_run.py` and add failing tests for `corpus generate` local preview, alias, no file writes, and removed helpers
  - Verification: `$ uv run pytest tests/commands/test_review_dry_run.py -k corpus_generate`
- [x] 1.2 Update `corpus_generate` in `src/devops_cli/commands/review.py` and remove `plan_review_corpus_generate` / `_get_review_embedding_target` from `src/devops_cli/review/review_plans.py` (plus update `tests/review/test_review_plan_model_endpoint.py`)
  - Verification: `$ uv run pytest tests/commands/test_review_dry_run.py tests/review/test_review_plan_model_endpoint.py`

## 2. Verification

- [x] 2.1 Archive OpenSpec and run `fail-to-pass` plus CI quality gates
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
