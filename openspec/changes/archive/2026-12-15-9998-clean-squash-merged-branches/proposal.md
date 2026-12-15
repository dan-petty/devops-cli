# Proposal: Clean squash-merged local branches with gone upstreams (#9998)

## Why

`devops branches clean` previously deleted only branches reported by `git branch --merged`. Because this project squash-merges pull requests, local branches of merged pull requests are not git ancestors of `main` and accumulate indefinitely after `git fetch --prune` marks their upstream `[gone]`.

## What Changes

- Add optional `head_ref` (`head.ref`) to `CommitPull` in `src/devops_cli/github/client.py`.
- Add `src/devops_cli/git/branch_clean.py` (`clean_branches`, `is_backup_branch`, `merged_pull_for_branch`, `_remove_branch_config_section`) to inspect local branches whose upstream is `[gone]`:
  - Keep branches checked out in the current tree or any linked worktree (`worktree`), backup-looking names (`backup/`, `bak/`, `stale` -> `backup-name`), and branches not proven merged (`not-proven-merged`).
  - Delete (or preview under `--dry-run`) gone branches that are ancestors of the default branch or match a merged pull request with the same branch name and head SHA.
  - Remove `branch.<name>` config sections with bounded retry on config lock contention and report persistent lock warnings.
- Wire `clean_branches` into `devops branches clean` (`src/devops_cli/commands/branches.py`) and update command docstring/docs.

## Impact

- `src/devops_cli/github/client.py`
- `src/devops_cli/git/branch_clean.py`
- `src/devops_cli/commands/branches.py`
- `docs/commands/branches.md`
- `tests/git/test_branch_clean.py`, `tests/commands/test_branches.py`
