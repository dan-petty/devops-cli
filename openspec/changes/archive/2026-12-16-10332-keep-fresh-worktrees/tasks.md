# Tasks

## 1. Behavior: only a merged pull request makes a worktree removable

- [x] 1.1 Write a failing test: the `add` of a different issue keeps a worktree with no commit, with `origin/main` at its tip and past its tip
  - Verification: `$ uv run pytest tests/git/test_repos_worktrees_reclaim.py -k fresh_worktree`
- [x] 1.2 Remove the ancestor rule from `worktree_inventory.py`, with its test and the `merge-base` answer of the git fake
  - Verification: `$ uv run pytest -n 4 tests/git tests/core/test_repos_worktrees_add.py tests/commands/test_repos.py`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
