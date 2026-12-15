# Tasks

## 1. Behavior

- [x] 1.1 Pass `isolate_env=False` in `_evaluate_command_row` and add credential inheritance test (#9975)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/project_review/test_readiness.py`

## 2. Documents

- [x] 2.1 Verify generated documentation and OpenSpec specs
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
