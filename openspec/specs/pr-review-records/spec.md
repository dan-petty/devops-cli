# pr-review-records Specification

## Purpose

Head-bound pull request review records store per-lens verdicts and verification commands as registered issue comments so reviewers and merge gates can verify current-head clean lens counts.

## Requirements

### Requirement: Record writer
The command `devops pr review-record` SHALL write one pull request comment through the shared comment registry that holds the head SHA, the verdict (`clean` or `defects`), the lens (one of the six `Persona` values), the verification commands, and the registered hidden marker.

#### Scenario: Clean review record
- **WHEN** `devops pr review-record 42 --head <sha1> --verdict clean --lens devsecops --command "uv run pytest"` runs against a pull request at head `<sha1>`
- **THEN** one `POST` to `repos/<owner>/<repo>/issues/42/comments` carries `<sha1>`, `clean`, `devsecops`, and `uv run pytest`, and `classify_comment_job` returns `CommentJob.PR_REVIEW_RECORD`

### Requirement: One record for each head and lens
The writer SHALL keep one record comment for each `(head, lens)` pair of one login.

#### Scenario: Repeat record write
- **WHEN** `devops pr review-record 42 --head <sha1> --verdict clean --lens devsecops` runs twice from the same login
- **THEN** only one `POST` is sent to the comments endpoint and no second `POST` is recorded

### Requirement: Current-head reader and stale detection
The command `devops pr review-records` SHALL return only records whose head SHA matches the current pull request head in `records`, SHALL mark records for earlier heads as `stale` in `stale_records`, and SHALL count each distinct lens with a `clean` verdict at the current head once in `clean_lenses` and `clean_lens_count`.

#### Scenario: Old-head record is stale and duplicate clean lenses count once
- **WHEN** the pull request head is `<sha2>` with one clean record for `<sha1>`, two clean records for `<sha2>` with lens `devsecops`, and one clean record for `<sha2>` with lens `qa`
- **THEN** `devops pr review-records 42 --json` returns `clean_lens_count` 2, `clean_lenses` `["devsecops", "qa"]`, only `<sha2>` records in `records`, and marks the `<sha1>` record `stale`

### Requirement: issue-comment-carries-last-write
The GitHub client SHALL read the `updated_at` field of each issue comment payload into `IssueComment`.

#### Scenario: comment payload with a last-write time
- **WHEN** `list_issue_comments` reads a comment payload whose `updated_at` is later than its `created_at`
- **THEN** the returned `IssueComment` holds that `updated_at`

### Requirement: record-carries-last-write
The record reader SHALL carry the last-write time of each review record comment into its record.

#### Scenario: an edited review record comment
- **WHEN** an issue comment with an `updated_at` later than its `created_at` holds a review record payload
- **THEN** `read_pr_review_records` returns a record whose `updated_at` equals that `updated_at`

### Requirement: New head record is posted
`record_pr_review` SHALL post a new review record comment for a new head SHA even when the verdict, lens, and commands match an earlier record within 7 days.

#### Scenario: Head changes with identical verdict, lens, and commands
- **WHEN** `record_pr_review` runs for `<sha1>` and then for `<sha2>` with the same verdict, lens, and commands
- **THEN** the second call sends a `POST` for key `<sha2>:<lens>`, the new comment body contains `<sha2>`, and a third call for `<sha2>` sends no additional `POST`
