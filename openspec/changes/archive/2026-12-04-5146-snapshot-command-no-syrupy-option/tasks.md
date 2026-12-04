# Tasks

## 1. Behavior

- [x] 1.1 Verify `uv run pytest -h` lacks `--snapshot-file-lock` and confirm `docs/TESTING.md` previously cited it
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -h | grep -i snapshot`

## 2. Documents

- [x] 2.1 Update `docs/TESTING.md` to document `uv run pytest <test-file> --snapshot-update` and automatic syrupy locking under `pytest-xdist`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,docs`
