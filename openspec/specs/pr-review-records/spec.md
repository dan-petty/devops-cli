# pr-review-records Specification

## Purpose

Head-bound pull request review records store per-lens verdicts and verification commands as registered issue comments so reviewers and merge gates can verify current-head clean lens counts.

## Requirements

### Requirement: Record writer
The command `devops pr review-record` SHALL write one pull request comment through the shared comment registry that holds the head SHA, the verdict (`clean` or `defects`), the lens (one of the six `Persona` values), the verification commands, and the registered hidden marker.

#### Scenario: Clean review record
- **WHEN** `devops pr review-record 42 --head <sha1> --verdict clean --lens devsecops --command "uv run pytest"` runs against a pull request at head `<sha1>`
- **THEN** one `POST` to `repos/<owner>/<repo>/issues/42/comments` carries `<sha1>`, `clean`, `devsecops`, and `uv run pytest`, and `classify_comment_job` returns `CommentJob.PR_REVIEW_RECORD`

### Requirement: One comment for each head
The writer SHALL keep one comment for each head SHA of one login. The comment SHALL hold one record for each lens, with the newest record first. A record of another lens SHALL edit the comment and keep the records that it holds. A record equal to an existing entry SHALL skip the write only when it is already the newest record of the comment; otherwise the writer SHALL move it to the front as the newest record. Writers on one host SHALL take turns.

#### Scenario: Repeat record write
- **WHEN** `devops pr review-record 42 --head <sha1> --verdict clean --lens devsecops` runs twice from the same login
- **THEN** only one `POST` is sent to the comments endpoint and no `PATCH` is sent

#### Scenario: Repeated defects record after another lens
- **WHEN** one login records `defects` for `qa`, `clean` for `auditor`, and `defects` for `qa` on the same head
- **THEN** the second `qa` `defects` write edits the comment to move `qa` to the front with the newest time, a back-to-back repeat sends no second write, and `_judge_defects` reports `open`

#### Scenario: Second lens on the same head
- **WHEN** `record_pr_review` runs for `<sha1>` with the lens `qa` and then with the lens `auditor` from the same login
- **THEN** one `POST` and one `PATCH` are sent, and `read_pr_review_records` returns the clean lenses `auditor` and `qa`

#### Scenario: Writers at the same time
- **WHEN** one login records each of the six lenses for `<sha1>` at the same time
- **THEN** the pull request holds one comment, and that comment holds six records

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
The record reader SHALL carry the last-write time of each record, and GitHub SHALL set each of these times. The newest record of a comment SHALL take the `updated_at` of the comment. When a newer record moves it down, the writer SHALL store in it the `updated_at` that the comment had.

#### Scenario: two records in one comment
- **WHEN** GitHub writes the comment with the lens `qa` at 12:00 and edits it for the lens `auditor` at 12:01
- **THEN** `read_pr_review_records` returns the `auditor` record with the time 12:01 and the `qa` record with the time 12:00

#### Scenario: an edited review record comment
- **WHEN** an issue comment with an `updated_at` later than its `created_at` holds a review record payload with no `recorded_at`
- **THEN** `read_pr_review_records` returns a record whose `updated_at` equals that `updated_at`

### Requirement: New head record is posted
`record_pr_review` SHALL post a new review record comment for a new head SHA even when the verdict, lens, and commands match an earlier record within 7 days.

#### Scenario: Head changes with identical verdict, lens, and commands
- **WHEN** `record_pr_review` runs for `<sha1>` and then for `<sha2>` with the same verdict, lens, and commands
- **THEN** the second call sends a `POST` for key `<sha2>`, the new comment body contains `<sha2>`, and a third call for `<sha2>` sends no additional `POST`

### Requirement: Latest record of a login and lens
The record reader SHALL drop a record on the current head when the same login has a later record of the same lens on that head. Records of equal time SHALL all stay.

#### Scenario: a defect record in a second comment
- **WHEN** one login has a comment with a `clean` record of the lens `qa` on the head, and a later comment with a `defects` record of the lens `qa` on the same head
- **THEN** `read_pr_review_records` does not name `qa` in `clean_lenses`

### Requirement: Only a trusted account gives a record
The record reader SHALL take a review record only from a comment whose author has write access (`author_association` is `OWNER`, `MEMBER` or `COLLABORATOR`) or is the bot of the Service App. A hidden line that the reader cannot parse SHALL give no record and SHALL raise no error.

#### Scenario: a record of an outside account
- **WHEN** a comment with the `author_association` `NONE` holds a `clean` record of the lens `devsecops` for the head, and a comment of the owner holds a `clean` record of the lens `qa`
- **THEN** `read_pr_review_records` returns the clean lens `qa` only, and `devops pr merge-check` fails the criterion `review_lenses`

#### Scenario: a line that cannot be parsed
- **WHEN** a comment holds a hidden record line with an integer of 5,000 digits, and a second line with a good record
- **THEN** `parse_review_records` returns the good record only
