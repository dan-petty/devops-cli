## ADDED Requirements

### Requirement: Environment resolution does not inspect git status
`resolve_environment` SHALL return the `EnvironmentTree` from `infra.repos` without running local git status or upstream checks, writing stderr warnings, or raising `ConfigurationError` on behind, dirty, or `core.bare=true` checkouts.

#### Scenario: Dirty or behind infra checkout succeeds
- **WHEN** `resolve_environment` or `devops k8s push-secrets --dry-run` runs with an `infra.repos` checkout that has uncommitted changes, untracked files, or commits behind upstream
- **THEN** `resolve_environment` returns `EnvironmentTree(tree.root, tree.repo)` with zero `git` subprocess calls, zero warnings on stderr, and no `ConfigurationError`

## REMOVED Requirements

### Requirement: Checkout and branch on the tree
**Reason**: `resolve_environment` returns `EnvironmentTree(root, repo)` without running git to inspect `checkout` or `branch` (#7781).
**Migration**: None.

### Requirement: Read warns on a stale checkout
**Reason**: Stale checkout git inspection is removed per #7781.
**Migration**: None.

### Requirement: Read warns on a dirty checkout
**Reason**: Dirty checkout git inspection is removed per #7781.
**Migration**: None.

### Requirement: Write refuses a stale checkout
**Reason**: Cluster commands no longer block on dirty or behind `infra.repos` checkouts per #7781.
**Migration**: None.

### Requirement: Bare flag with a worktree
**Reason**: Stale checkout git inspection is removed per #7781.
**Migration**: None.

### Requirement: Local data only
**Reason**: `resolve_environment` makes no git calls (#7781).
**Migration**: None.

### Requirement: Writing commands ask for a write tree
**Reason**: `write` checkout enforcement on `resolve_environment` is removed per #7781.
**Migration**: None.

### Requirement: Dry run warns and does not refuse
**Reason**: Stale checkout warnings are removed per #7781.
**Migration**: None.
