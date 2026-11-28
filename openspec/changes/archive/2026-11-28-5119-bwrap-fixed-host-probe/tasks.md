# Tasks

## 1. Fail-to-pass tests

- [x] 1.1 Extend `tests/commands/test_ci_bwrap_row.py` with failing tests for fixed host probe independence from `HostSandbox.build_bwrap_args`, probe timeout failing the row (`passed is False`, `skipped is None`, `timed_out is True`), and running/failing the suite when the fixed probe passes
  - Verification: `$ uv run pytest -n 0 tests/commands/test_ci_bwrap_row.py`

## 2. Implementation

- [x] 2.1 Update `_sandbox_host_refusal` and `_execute_check_async` in `src/devops_cli/commands/ci.py`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_ci_bwrap_row.py`

## 3. Gates and checks

- [x] 3.1 Verify static checks, fail-to-pass replay against `origin/main`, and OpenSpec archive
  - Verification: `$ uv run devops ci --check --only lint,format,typecheck,openspec,test-tree --no-cache && uv run devops ci fail-to-pass --base origin/main`
