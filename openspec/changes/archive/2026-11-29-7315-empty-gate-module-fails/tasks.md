# Tasks

## 1. Behavior

- [x] 1.1 Add `empty_gate_modules` helper and update `tests/gate/runner.py` to fail on empty gate modules
  - Verification: `$ uv run --no-sync pytest -n 0 tests/ci/test_gate_runner.py`
- [x] 1.2 Exclude `tests/gate/runner.py` from unowned gate modules in `fail_to_pass.py` and verify Fail-to-Pass
  - Verification: `$ uv run --no-sync pytest -n 0 tests/ci/test_fail_to_pass.py && uv run devops ci fail-to-pass --base origin/main`

## 2. Verification

- [x] 2.1 Run static and test-tree CI gates
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
