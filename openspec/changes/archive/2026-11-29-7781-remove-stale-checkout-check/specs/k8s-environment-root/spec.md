## REMOVED Requirements

### Requirement: Checkout and branch on the tree
**Reason**: `EnvironmentTree` no longer tracks `checkout` or `branch` metadata from local git inspection.

### Requirement: Read warns on a stale checkout
**Reason**: `resolve_environment` no longer inspects upstream git status or warns on stderr.

### Requirement: Read warns on a dirty checkout
**Reason**: `resolve_environment` no longer inspects working tree changes or warns on stderr.

### Requirement: Write refuses a stale checkout
**Reason**: Cluster-writing commands no longer refuse an `infra.repos` checkout based on local git state.

### Requirement: Bare flag with a worktree
**Reason**: `resolve_environment` no longer inspects `core.bare` via local git commands.

### Requirement: Local data only
**Reason**: Local git checkout inspection is removed entirely.

### Requirement: Writing commands ask for a write tree
**Reason**: Cluster-writing commands no longer pass `write=True` to `resolve_environment` or `load_cluster_secrets_table`.

### Requirement: Dry run warns and does not refuse
**Reason**: Dry runs and plans no longer inspect local git state or emit checkout warnings.
