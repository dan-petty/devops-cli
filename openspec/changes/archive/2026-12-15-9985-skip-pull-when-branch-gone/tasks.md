# Tasks

## 1. Behavior

- [x] 1.1 Detect `[gone]` upstream branches and skip pull in `devops repos sync` with a clear warning (#9985)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/commands/test_repos.py tests/git/test_git_operations.py`

## 2. Documents

- [x] 2.1 Update `devops repos sync` documentation and verify docs check
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
