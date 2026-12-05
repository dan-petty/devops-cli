## ADDED Requirements

### Requirement: Safe holder names merged pull request and cleanup commands
A clean, unlocked holder worktree with no ignored data files outside `.data/agent/worktrees` whose tip heads a merged pull request SHALL remain untouched and cause the refusal to name its kept reason, the merged pull request number, `git worktree remove <path>`, and `git branch -D <branch>`.

#### Scenario: Cleanup text for a clean merged holder
- **WHEN** a test runs `devops repos worktrees add` against a clean worktree outside `.data/agent/worktrees` on a branch at the head of a merged pull request
- **THEN** the command exits non-zero, the worktree and branch remain intact, and the refusal names the pull request number, `git worktree remove <path>`, and `git branch -D <branch>`

### Requirement: Kept holder gives its kept reason
`devops repos worktrees add` SHALL state the kept reason without cleanup commands when an outside holder has an ignored data file, lock, or uncommitted changes.

#### Scenario: Ignored data file blocks add
- **WHEN** an outside worktree at the head of a merged pull request contains an ignored data file
- **THEN** the refusal states the ignored-data reason, makes zero pull-request lookups, and prints no `git worktree remove` or `git branch -D` command

### Requirement: Managed kept holder gives the prune reason
`devops repos worktrees add` SHALL state the prune reason without cleanup commands when `devops repos worktrees prune` kept a blocking holder inside `.data/agent/worktrees`.

#### Scenario: Locked managed worktree blocks add
- **WHEN** a locked worktree inside `.data/agent/worktrees` at the head of a merged pull request blocks `devops repos worktrees add`
- **THEN** the refusal states that the worktree is locked and prints no cleanup command

### Requirement: Commit after merged head is not stale
`devops repos worktrees add` SHALL state that the holder has an unmerged commit and omit cleanup commands when its branch has a commit past the head of its merged pull request.

#### Scenario: One commit after merged head
- **WHEN** a clean outside worktree has a commit past the head of its merged pull request
- **THEN** the refusal states that it has an unmerged commit and prints no `git worktree remove` or `git branch -D` command

### Requirement: Add reuses the prune decision and reads one pull request
`devops repos worktrees add` MUST reuse `merged_pull_of_commit` from `worktree_inventory` and perform at most one pull-request lookup for the blocking holder.

#### Scenario: One pull request lookup for a blocking holder
- **WHEN** `devops repos worktrees add` is blocked by one clean outside holder with a fake GitHub client
- **THEN** the client records exactly one pull-request lookup for that holder's tip
