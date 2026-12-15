## ADDED Requirements

### Requirement: Clean removes squash-merged local branches whose upstream is gone
`devops branches clean` SHALL delete (or preview under `--dry-run`) local `[gone]` branches when the branch is neither current, checked out in a worktree, nor backup-named, and its tip is an ancestor of the default branch or matches a merged PR head SHA and ref.

#### Scenario: Squash-merged gone branch is deleted
- **WHEN** `clean_branches` runs on a clone with a `[gone]` branch matching a merged PR head SHA and ref
- **THEN** the branch and its `branch.<name>` config section are deleted (with retry on config lock contention)

### Requirement: Clean keeps unmerged, worktree, and backup gone branches with reasons
`devops branches clean` SHALL keep every `[gone]` branch that is checked out in a worktree, carries a backup-looking name (`backup/`, `bak/`, `stale`), or cannot be proven merged, and SHALL report each kept branch with its reason (`worktree`, `backup-name`, or `not-proven-merged`).

#### Scenario: Unmerged, worktree, and backup gone branches stay
- **WHEN** `clean_branches` runs on a clone with `[gone]` branches that are unmerged, checked out in a worktree, or backup-named
- **THEN** those branches stay untouched and the report lists each with its reason
