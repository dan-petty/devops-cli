# Proposal: #8351

## Why
`devops repos worktrees add <issue>` refuses an issue held by an existing worktree (`src/devops_cli/git/worktree_add.py:135`) with only the path and branch. When reclaim keeps a holder (because it is outside `.data/agent/worktrees`, has ignored data files, is locked, dirty, or has unmerged commits), agents must manually inspect `git worktree list` and GitHub PRs to find out whether the holder is a merged stale worktree safe to remove.

## What Changes
- Track refused managed worktree items on `ReclaimResult` (`refused: list[WorktreePruneItem]`) in `src/devops_cli/git/worktree_add.py`.
- Extract `merged_pull_of_commit` in `src/devops_cli/git/worktree_inventory.py` so both `prune_worktrees` and `worktree_add` share one merged-PR lookup and classification path.
- Update `local_holder` / blocking holder reporting in `src/devops_cli/git/worktree_add.py` (using new messages in `src/devops_cli/lang/en/messages.py`) so when reclaim is enabled and not dry-run:
  - A blocking holder that is locked, dirty, holds ignored data files, or lacks a merged-head PR states the exact kept/prune reason and prints no cleanup command.
  - A blocking clean, unlocked holder with no ignored data files outside `.data/agent/worktrees` whose tip heads a merged PR states its kept reason, the merged PR number, and the two cleanup commands (`git worktree remove <path>` and `git branch -D <branch>`) without deleting it.

## Capabilities
- `repos-worktrees-add`: Classify blocking holder worktrees with the prune decision and include kept/prune reasons, merged PR numbers, and safe cleanup commands in the refusal.

## Impact
- `src/devops_cli/git/worktree_inventory.py`, `src/devops_cli/git/worktree_add.py`, `src/devops_cli/lang/en/messages.py`, `tests/git/test_repos_worktrees_reclaim.py`.

## Feasibility
Confirmed against `worktree_add.py:74-148, 346-378, 581`, `worktree_inventory.py:455-514, 599-652`, `commands/repos.py:926`, and `tests/git/test_repos_worktrees_reclaim.py`.

## Existing Tool Considered
None covered the worktree refusal path; `worktree_inventory.prune_worktrees` already implements the squash-merged PR head rule and is reused directly.
