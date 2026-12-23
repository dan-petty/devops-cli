# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `GhCliClient.api` HTTP 401 and `_check_run_pages` refused logins
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/github/test_refused_login.py`
- [x] 1.2 Classify failures in `GhCliClient.api` (preserving `details["stderr"]`) and re-raise `GitHubUnauthenticatedError` in `_check_run_pages`
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/github/test_refused_login.py tests/github/test_pr_check_verdict.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change
  - Verification: `$ uv run devops openspec archive 11170-raise-refused-login`
