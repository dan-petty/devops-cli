# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `review_precision` and `devops review stats` precision output
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/review/test_review_precision.py`
- [x] 1.2 Implement `src/devops_cli/review/precision.py` and integrate into `devops review stats`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/review/test_review_precision.py tests/commands/test_review_dry_run.py`

## 2. Documents

- [x] 2.1 Validate `review-precision` OpenSpec capability
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops openspec check`
