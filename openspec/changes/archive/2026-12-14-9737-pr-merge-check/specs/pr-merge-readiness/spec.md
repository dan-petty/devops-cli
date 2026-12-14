## ADDED Requirements

### Requirement: Read-only merge-check command
`devops pr merge-check` SHALL print one `PASS` or `FAIL` line for each criterion (`open_not_draft`, `merge_state`, `checks`, `threads`, `readiness`, `active_jobs`, and `title_length`), send no write to GitHub, reuse the shared readiness helper of `devops pr check-readiness` without a second `reviewThreads` or check-rollup query, and exit 0 only when every criterion passes.

#### Scenario: Every criterion passes with read-only calls
- **WHEN** `devops pr merge-check 42` runs on an open, non-draft pull request with `mergeable_state` `clean`, passing checks, zero unresolved threads, no readiness blocker, no `RUNNING` cluster Job for its closing or planned item, and a title first line of at most 72 characters
- **THEN** the command exits 0, prints one `PASS` line per criterion, and sends only read requests to GitHub

#### Scenario: Head behind main fails merge_state
- **WHEN** the pull request payload gives `mergeable_state` `behind`
- **THEN** `devops pr merge-check` exits 1 and prints a `FAIL merge_state` line naming `behind`

#### Scenario: Unresolved review thread fails with one query
- **WHEN** the review-thread query returns one unresolved thread
- **THEN** `devops pr merge-check` exits 1, names the unresolved thread in `FAIL threads`, and sends only one `reviewThreads` query

#### Scenario: Active cluster Job or unreadable Job list fails closed
- **WHEN** `ClusterJobs.list_jobs` returns a `RUNNING` Job for a closing or planned item, or raises `ClusterJobError`
- **THEN** `devops pr merge-check` exits 1 and prints `FAIL active_jobs` naming the running Job or stating that the Job criterion cannot be checked

#### Scenario: Readiness blocker and title length limit
- **WHEN** `draft_readiness` refuses the pull request or the first line of the title exceeds 72 characters
- **THEN** `devops pr merge-check` exits 1 and prints `FAIL readiness` naming `readiness` or `FAIL title_length` stating the character length
