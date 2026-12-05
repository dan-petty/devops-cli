## ADDED Requirements

### Requirement: openspec-archive-regenerate-no-external-request
The two commands `openspec archive` and `openspec regenerate` SHALL carry the `no-external-request` dry-run class, running locally without external requests.

#### Scenario: Dry run on openspec archive
- **WHEN** user executes `devops --dry-run openspec archive 1234-example`
- **THEN** the command lists the two OpenSpec commands that it would run and runs none

### Requirement: test-fail-to-pass-request-plans
The command `test fail-to-pass` SHALL carry the `request-plan` dry-run class. Under `--dry-run` the command SHALL start no process, git call included. It SHALL print the ordered requests of the replay, built by the argument builders that the replay uses, with the placeholders `<merge-base>`, `<temp-dir>` and `<changed test files>`.

#### Scenario: Dry run on test fail-to-pass
- **WHEN** a user runs `devops test fail-to-pass --base main --dry-run` with the process fake patched to fail on any call
- **THEN** the plan prints the merge base, the two revision checks, the diff, the untracked-file listing (`git ls-files --others`), the worktree add, the archive, the pytest replay, the worktree remove and the worktree prune requests in that order, and no process starts

#### Scenario: The plan matches the replay
- **WHEN** a test runs the replay against a process fake that records each call
- **THEN** each recorded argument list equals the matching request of the plan after the placeholders are replaced

## REMOVED Requirements

### Requirement: openspec-no-external-request
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "openspec-archive-regenerate-no-external-request".

### Requirement: ci-fail-to-pass-request-plans
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "test-fail-to-pass-request-plans".
