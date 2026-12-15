# Tasks

- [x] Add failing tests in `tests/git/test_agent_worktrees_and_scratch_prune.py` for ancestor/squash branch deletion, locked/unmerged/outside retention, `--scratch-max-age` dry-run/confirm, and `root-untracked-files`.
- [x] Implement ancestor detection and branch deletion in `src/devops_cli/git/worktree_inventory.py`.
- [x] Add `src/devops_cli/git/agent_scratch.py` and wire `--scratch-max-age` into `devops repos worktrees prune`.
- [x] Add `root-untracked-files` local hook to `.pre-commit-config.yaml`.
- [x] Regenerate docs and verify tests, `pre-commit`, and `devops docs check` pass.
