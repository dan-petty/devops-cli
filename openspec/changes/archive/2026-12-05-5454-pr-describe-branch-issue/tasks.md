# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for branch inference, precedence, non-matching branch error, `--format json`/`plain`, help layout, and pull request number rejection
  - Verification: `$ uv run pytest -n 0 tests/commands/test_pr_describe.py`
- [x] 1.2 Implement branch issue inference, `--format plain|json`, `HELP.pr.describe` layout sentence, and pull request number rejection
  - Verification: `$ uv run pytest -n 0 tests/commands/test_pr_describe.py`

## 2. Documents

- [x] 2.1 Regenerate CLI docs and verify lint, invariants, and PR suites
  - Verification: `$ uv run devops docs generate && uv run devops docs check && make lint`
