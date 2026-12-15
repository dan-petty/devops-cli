# Tasks

## 1. Behavior

- [x] 1.1 Attempt removal of every private `TMPDIR` folder and re-raise the first `OSError` (#9991)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/core/test_process_contract.py`

## 2. Documents

- [x] 2.1 Verify OpenSpec specs and docs check
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
