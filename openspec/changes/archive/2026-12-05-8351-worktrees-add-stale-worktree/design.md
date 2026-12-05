# Design

## Decisions
- Extract `merged_pull_of_commit(repo, tip, *, operation="worktrees prune")` in `src/devops_cli/git/worktree_inventory.py` and call it from `prune_worktrees` and `worktree_add` so squash-merged head classification has a single implementation.
- Extend `ReclaimResult` with `refused: list[WorktreePruneItem]` populated by `reclaim_merged_worktrees` with every `status == "refused"` item returned by `prune_worktrees`, avoiding a duplicate PR lookup for managed holders.
- In `worktree_add`, when `local_holder` finds a blocking worktree and reclaim ran (`reclaim_enabled=True` and `not dry_run`):
  - Check local blocks (`locked`, `dirty`, `ignored_data_files`, `prunable`) before making any GitHub read.
  - If managed reclaim already classified it in `reclaim.refused`, use that reason (adding `"unmerged commit"` context when no merged PR matched).
  - Otherwise (clean outside holder), perform one `merged_pull_of_commit` lookup for `entry.head`: if a merged PR matches, print the kept reason, `#{pr}`, `git worktree remove <path>`, and `git branch -D <branch>`; if none matches, print the unmerged-commit / no-merged-PR reason and no cleanup commands.
  - When `--no-reclaim` or `--dry-run` is active, perform zero GitHub requests and keep the existing concise refusal.

## Rejected alternatives
- Re-implementing `merged_pull` inside `worktree_add.py` or `commands/repos.py`: duplicates prune's squash-merge check and violates single-decision reuse.
- Using `git branch -d` or `git cherry origin/main`: fails on squash-merged branches.
- Removing outside worktrees automatically: outside worktrees belong to other tools or agents.
