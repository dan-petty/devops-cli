# Tasks

## 1. Behavior

- [x] 1.1 Carry `updated_at` on `IssueComment` and `ReviewRecord`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/github/test_review_records.py`
- [x] 1.2 Derive defect verdict in `assess_merge_readiness` and print `Defect: ` line in `check-readiness`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/github/test_merge_readiness.py tests/commands/test_pr.py`

## 2. Documents

- [x] 2.1 Verify generated documentation is up to date
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
