## REMOVED Requirements

### Requirement: Prune removes merged worktrees with their local branches
**Reason**: It treats a tip that `origin/main` holds as merged work, so it removes a worktree that has no commit and is in use. The requirement "A merged pull request makes a worktree removable" of `repos-worktrees-prune` gives the rule.
**Migration**: None.

## ADDED Requirements

### Requirement: A removed worktree loses its local branch
When `prune_worktrees` removes a worktree with `confirm=True`, it SHALL delete the local branch of that worktree, except `main` or `master`. It SHALL NOT remove a worktree because `origin/main` holds its tip.

#### Scenario: Only the worktree of a merged pull request loses its branch
- **WHEN** `prune_worktrees(..., confirm=True)` runs on a repository with squash-merged, locked, unmerged, dirty, and outside-managed-root worktrees
- **THEN** only the squash-merged managed worktree and its local branch are removed

#### Scenario: A new worktree of a different issue stays
- **WHEN** `add 2337` made a worktree that has no commit, `origin/main` is at its tip or past it, and the user runs `add 2345 --type feat --slug next`
- **THEN** the directory `w-2337` still exists with its branch, `reclaimed` is empty, and `w-2345` is created
