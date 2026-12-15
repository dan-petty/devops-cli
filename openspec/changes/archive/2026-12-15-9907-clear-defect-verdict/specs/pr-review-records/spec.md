## ADDED Requirements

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
