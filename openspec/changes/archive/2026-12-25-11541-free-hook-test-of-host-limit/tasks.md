# Tasks

## 1. Run the hook with no real limit

Kind: other.

- [x] 1.1 Put a stub `timeout` on `PATH` in `run_commitizen_branch_hook`, and ask for the stub that ends the limit in the test of the limit
  - Verification: `$ uv run pytest -n 4 tests/git/test_commitizen_branch_hook.py`
