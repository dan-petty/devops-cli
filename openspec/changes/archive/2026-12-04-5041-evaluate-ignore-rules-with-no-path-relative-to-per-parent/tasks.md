# Tasks

## 1. Behavior

- [x] 1.1 Write failing test verifying zero `Path.relative_to` calls during `GitignoreIndex.is_ignored` walks and verdict parity over nested trees
  - Verification: `$ uv run pytest tests/core/test_gitignore_performance.py`
- [x] 1.2 Refactor `GitignoreIndex` in `src/devops_cli/core/gitignore.py` to use `os.path` string normalization, string spec keys, and offset string slicing
  - Verification: `$ uv run pytest tests/core/test_gitignore_evaluation.py tests/core/test_gitignore_performance.py`

## 2. Documents

- [x] 2.1 Verify code comments and module docstrings stay accurate and run doc checks
  - Verification: `$ uv run devops ci --check --only docs`
