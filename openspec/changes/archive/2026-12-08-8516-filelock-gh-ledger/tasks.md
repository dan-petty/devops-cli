# Tasks

## 1. Tests First (RED)

- [x] 1.1 Write failing RED tests in `tests/github/test_github_rate_limiter.py` for `_ledger_lock` shape, stale-limiter `record_throttle` merge, fail-closed `GitHubOperationError` on blocked lock parent (`acquire` & `update_quota`) and unwritable `save_disk_quota`, and two-thread concurrency guard
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github/test_github_rate_limiter.py -q`

## 2. Implementation

- [x] 2.1 Replace `fcntl` lock in `src/devops_cli/github/rate_limiter.py` with `FileLock(..., is_singleton=True)`, merge `record_throttle` under lock, raise `GitHubOperationError` on lock/save `OSError`, update docstring, and remove obsolete `DISK_LOCK_STATE` tests
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github/test_github_rate_limiter.py -q`
- [x] 2.2 Replace `fcntl.flock` with `FileLock` in `src/devops_cli/sandbox/registry.py`, `src/devops_cli/ai/review/adjudication.py`, and `src/devops_cli/security/mypy.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github tests/sandbox tests/ai/review tests/commands/test_review_adjudication.py tests/security -q`

## 3. Documents and Gates

- [x] 3.1 Verify no `fcntl` imports in the four modules, `diff-cover >= 90%`, `make lint`, and `openspec validate 8516-filelock-gh-ledger --strict`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
