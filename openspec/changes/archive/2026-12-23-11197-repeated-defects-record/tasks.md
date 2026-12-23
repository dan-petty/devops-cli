# Tasks

## 1. Behavior

- [x] 1.1 Write failing test reproducing `qa:defects` → `auditor:clean` → `qa:defects`
  - Verification: `$ uv run pytest -n 0 tests/github/test_review_records.py -k repeated_defects`
- [x] 1.2 Update `_merge_record` to compare only against `held[0]`
  - Verification: `$ uv run pytest -n 0 tests/github/test_review_records.py tests/github/test_merge_readiness.py tests/commands/test_pr_review_record.py`
