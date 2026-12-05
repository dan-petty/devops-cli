# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/git/test_repos_worktrees_reclaim.py` covering clean outside merged holders, ignored data files, locked/dirty managed holders, commits past merged head, one-PR-lookup, and reuse of the prune decision
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/git/test_repos_worktrees_reclaim.py`
- [x] 1.2 Implement shared `merged_pull_of_commit`, `ReclaimResult.refused`, holder classification in `worktree_add.py`, and messages in `messages.py`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/git/test_repos_worktrees_reclaim.py tests/core/test_repos_worktrees_add.py tests/git/test_repos_worktrees.py`

## 2. Documents

- [x] 2.1 Validate specs, run `ruff`, `mypy`, `devops docs check`, and archive OpenSpec change
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs check`
