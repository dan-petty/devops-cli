# Tasks

## 1. Behavior

- [x] 1.1 Assert per-token wording in the ignored `etag` drift test (#9989)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/tf/test_tf_analysis.py`

## 2. Documents

- [x] 2.1 Verify OpenSpec specs and docs check
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
