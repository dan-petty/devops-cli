# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/docs/test_docs_stale_issue.py` showing an active change folder yields no findings while an archived change folder yields findings
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_stale_issue.py`
- [x] 1.2 Narrow `_delivered_issues` in `src/devops_cli/docs/stale_issue.py` to archived change folders only
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_stale_issue.py`

## 2. Documents

- [x] 2.1 Verify module docstring and living docs/checks pass
  - Verification: `$ uv run devops docs check`
