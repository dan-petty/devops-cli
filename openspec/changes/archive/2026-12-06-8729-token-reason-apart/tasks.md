# Tasks

## 1. Behavior

- [x] 1.1 Update tests for separated token returns and `GitHubUnauthenticatedError` raises
  - Verification: `uv run pytest -n 0 -q tests/core/test_github_auth_token.py tests/core/test_process.py` (failed RED before refactor)
- [x] 1.2 Refactor token lookups and callers to raise `GitHubUnauthenticatedError` instead of returning `(token, reason)` tuples
  - Verification: `uv run pytest -n 4 -q tests/core/ tests/github/ tests/tf/test_access.py`

## 2. Verification

- [x] 2.1 Validate OpenSpec archive and run `make lint`
  - Verification: `uv run devops openspec validate --all --strict && make lint`
