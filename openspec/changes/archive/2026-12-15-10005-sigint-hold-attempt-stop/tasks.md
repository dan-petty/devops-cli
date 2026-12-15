# Tasks

## 1. Behavior

- [x] 1.1 Hold `SIGINT` around `_stop_seam_children` in `_raise_killed` and add regression test (#10005)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/test_attempt_kill.py`

## 2. Documents

- [x] 2.1 Verify OpenSpec specs and docs check
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
