# Tasks

## 1. Behavior

- [x] 1.1 Remove `write_patch` and switch `_push` to `publish_branch` in `src/devops_cli/roadmap/implement/implement_phases.py`
  - Verification: `pytest -n 0 tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_token_isolation.py -q`

## 2. Checks

- [x] 2.1 Run `ruff`, `mypy`, and archive OpenSpec change
  - Verification: `ruff check`, `mypy`, and `devops openspec archive 11063-implement-branch-clone --yes` pass
