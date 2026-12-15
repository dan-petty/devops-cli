## ADDED Requirements

### Requirement: Repos sync skips pulling a branch whose remote is gone
When a clone's checked-out branch tracks a remote branch that has been deleted (`[gone]` after `git fetch --prune`), `devops repos sync` SHALL skip pulling that branch, report the clone and branch name as `on a branch whose remote is gone`, leave the checked-out branch and working tree unchanged, and exit 0.

#### Scenario: Local clone on a merged and deleted remote branch syncs cleanly
- **WHEN** a clone is checked out on `feat/merged-pr`, its upstream branch is deleted on the remote, and `devops repos sync` runs
- **THEN** the command exits 0, names the clone and `feat/merged-pr` as `on a branch whose remote is gone`, and leaves `feat/merged-pr` and the working tree untouched
