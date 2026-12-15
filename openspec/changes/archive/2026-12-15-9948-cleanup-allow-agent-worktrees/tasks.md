## 1. Implementation

- [x] 1.1 Permit managed agent worktrees under `data_dir / CONST_AGENT_WORKTREES_SUBPATH` in `_holds_more_than_data` (`src/devops_cli/core/cleanup.py`) while keeping refusals for `main_root`, unmanaged worktrees, and worktrees inside pruned subdirectories.

## 2. Verification

- [x] 2.1 Add tests in `tests/core/test_data_dir_worktrees.py` for managed agent worktrees and pruned-subdirectory refusal.
- [x] 2.2 Run `pytest`, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
