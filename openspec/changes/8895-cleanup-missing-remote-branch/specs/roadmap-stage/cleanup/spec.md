## ADDED Requirements

### Requirement: Skip vanished remote branches in cleanup
`_app_only` SHALL skip a candidate branch whose `foreign_commits` fetch fails when `git ls-remote --exit-code --heads origin refs/heads/<branch>` exits `2`, and SHALL fail the round when `origin` still holds the ref or `ls-remote` fails.

#### Scenario: Branch leaves origin mid-round
- **WHEN** a candidate branch is deleted from `origin` after `read_cleanup_round` and before `foreign_commits`
- **THEN** `run_cleanup` finishes `done`, logs the `cleanup_round` record, and writes no decision line for that branch

#### Scenario: Fetch fails while origin still holds the branch
- **WHEN** `branch_authors` fails for a branch that `git ls-remote --exit-code --heads origin refs/heads/<branch>` shows on `origin`
- **THEN** `run_cleanup` raises `GitOperationError` and logs no `cleanup_round` record
