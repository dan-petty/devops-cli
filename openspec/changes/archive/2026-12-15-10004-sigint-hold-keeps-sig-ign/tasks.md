# Tasks

## 1. Behavior

- [x] 1.1 Preserve `SIG_IGN` in `SigintHold.start()` and add child inheritance test (#10004)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/core/test_sigint_hold.py`

## 2. Documents

- [x] 2.1 Verify OpenSpec specs and docs check
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
