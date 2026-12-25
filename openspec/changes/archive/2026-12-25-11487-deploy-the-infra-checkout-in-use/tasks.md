# Tasks

## 1. Root and guard of deploy-cloud

Kind: behavior.

- [x] 1.1 Add the tests of a clone under `repos/`, of its linked worktrees and of the workspace folder to `tests/commands/test_tf.py`. They fail on the base, and the cases of the guard fail when only the root changes.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py`
- [x] 1.2 Add `related_checkouts`, use it in the guard, and take the root from `find_repo_root`. A state file of zero bytes counts in a related checkout, and not in the checkout that deploys.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/tf/test_tf_analysis.py tests/core/test_data_dir_worktrees.py tests/commands/test_repos.py`
