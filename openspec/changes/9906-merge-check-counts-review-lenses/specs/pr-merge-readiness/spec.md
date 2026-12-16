## MODIFIED Requirements

### Requirement: Read-only merge-check command
`devops pr merge-check` SHALL print one `PASS` or `FAIL` line for each criterion (`open_not_draft`, `merge_state`, `checks`, `threads`, `readiness`, `active_jobs`, `title_length`, and `review_lenses`), then one line that starts with `lenses:`. It SHALL send no write to GitHub, reuse the shared readiness helper of `devops pr check-readiness` without a second `reviewThreads`, check-rollup or review-record query, and exit 0 only when every criterion passes.

#### Scenario: Every criterion passes with read-only calls
- **WHEN** `devops pr merge-check 42` runs on an open, non-draft pull request with `mergeable_state` `clean`, passing checks, zero unresolved threads, no readiness blocker, no `RUNNING` cluster Job for its closing or planned item, a title first line of at most 72 characters, and clean review records from two lenses on the head commit
- **THEN** the command exits 0, prints one `PASS` line per criterion and the line `lenses: devsecops=1 qa=1`, and sends only read requests to GitHub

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

## ADDED Requirements

### Requirement: review-records-read-once
The merge check SHALL take the review records of the head commit from the readiness verdict, which reads them once with `read_pr_review_records`, and SHALL send no second request for them.

#### Scenario: one read of the comments
- **WHEN** `devops pr merge-check 42` runs on a pull request with review records on its head commit
- **THEN** GitHub receives one `GET` of the issue comments of the pull request, and the criterion `review_lenses` and the line `lenses:` use the summary of that read

### Requirement: two-distinct-clean-lenses-pass
The merge check SHALL pass the criterion `review_lenses` only when the summary of the head commit has a `clean_lens_count` of 2 or more.

#### Scenario: distinct lenses pass
- **WHEN** the head commit has a clean review record of the lens `devsecops` and a clean review record of the lens `qa`
- **THEN** `review_lenses` passes, and its detail names `devsecops` and `qa`

### Requirement: same-lens-fails
The merge check SHALL fail the criterion `review_lenses` when the head commit has two clean review records of one lens and no other clean lens, and the detail SHALL name that lens.

#### Scenario: duplicate lens fails
- **WHEN** the head commit has two clean review records of the lens `devsecops` and no other clean record
- **THEN** `review_lenses` fails and its detail contains `devsecops`

### Requirement: fewer-than-two-lenses-fail
The merge check SHALL fail the criterion `review_lenses` when the head commit has fewer than 2 clean lenses.

#### Scenario: no clean record fails
- **WHEN** the head commit has no clean review record, or only a record with the verdict `defects`
- **THEN** `review_lenses` fails, its detail states `0 clean lenses`, and the merge check line is `lenses: none`

### Requirement: stale-record-excluded
A clean review record of an older commit SHALL NOT count for the criterion `review_lenses` or for the line `lenses:`.

#### Scenario: stale record not counted
- **WHEN** the head commit has one clean record of the lens `qa` and an older commit has one clean record of the lens `devsecops`
- **THEN** `review_lenses` fails and the merge check line is `lenses: qa=1`

### Requirement: lenses-line-printed
The merge check SHALL print one line that starts with `lenses:` after its criterion lines. The line lists each clean lens of the head commit with the number of its clean records, sorted by the name of the lens, or `none` when the head commit has no clean record.

#### Scenario: lenses line format
- **WHEN** the head commit has one clean record of the lens `devsecops`, one `defects` record of the lens `devsecops`, and one clean record of the lens `qa`
- **THEN** `devops pr merge-check` prints the line `lenses: devsecops=1 qa=1`

### Requirement: lens-read-failure-fails-closed
The merge check SHALL fail the criterion `review_lenses` with `read_error` set, and SHALL print the line `lenses: unknown`, when the readiness verdict holds no review-record summary.

#### Scenario: unread review records
- **WHEN** the read of the review records raises a GitHub error
- **THEN** `review_lenses` fails with `read_error` true, the line is `lenses: unknown`, and `only_read_errors` is true when every other failed criterion is also a read error
