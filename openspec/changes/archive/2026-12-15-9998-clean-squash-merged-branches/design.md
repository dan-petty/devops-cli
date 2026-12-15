# Design: Squash-merged gone-upstream branch cleanup (#9998)

## Context

`delete_merged_branches` in `src/devops_cli/git/operations.py` is exercised by recorded `git_fake` scenarios in `tests/support/git_scenarios.py`. Adding squash-merged `[gone]` branch cleanup in a dedicated `src/devops_cli/git/branch_clean.py` module preserves `delete_merged_branches` while extending `devops branches clean`.

## Decisions

1. Query `git for-each-ref --format=%(refname:short)\t%(objectname)\t%(upstream:track)\t%(HEAD) refs/heads` to identify `[gone]` branches in one git call.
2. Check worktree occupancy (`git worktree list --porcelain`), backup-like names (`backup/`, `bak/`, `stale`), default-branch ancestry, and merged pull requests (`CommitPull.head_sha` + `CommitPull.head_ref`).
3. Remove `branch.<name>` git config sections after deletion with up to 3 attempts on config-file lock errors and surface remaining failures as warnings.
