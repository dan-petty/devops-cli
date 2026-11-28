# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/commands/test_ci.py` and `tests/commands/test_test_selection.py` verifying that any check over 300 s emits one `::warning::` line naming slow checks and the 300 s budget (and excluding fast checks), quiet output at or below 300 s, and `--durations=50` on the test command.
  - Verification: `$ uv run devops ci test tests/commands/test_ci.py tests/commands/test_test_selection.py`
- [x] 1.2 Implement the generalized `_warn_when_over_budget`, message templates, and `CONST_CI_SLOWEST_TESTS_SHOWN = 50`.
  - Verification: `$ uv run devops ci test tests/commands/test_ci.py tests/commands/test_test_selection.py`

## 2. Checks and Verification

- [x] 2.1 Verify static gates, OpenSpec validation, and docs checks pass cleanly.
  - Verification: `$ uv run devops ci --check --only format,lint,typecheck,docs,openspec,test-tree`
