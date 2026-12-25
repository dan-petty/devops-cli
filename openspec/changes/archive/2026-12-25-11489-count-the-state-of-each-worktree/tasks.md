# Tasks

## 1. The other linked worktrees

Kind: behavior.

- [x] 1.1 Add the tests of a state in another linked worktree, of a worktree whose own entry is pruned, of an entry whose folder is gone, and of another repository at the path to `tests/commands/test_tf.py`. The tests of a state in another worktree fail before the change.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py`
- [x] 1.2 Give the other linked worktrees in `related_checkouts`, and read the state of the deploying checkout first.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/tf/test_tf_analysis.py tests/core/test_data_dir_worktrees.py tests/commands/test_repos.py`
