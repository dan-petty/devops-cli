## ADDED Requirements

### Requirement: New head record is posted
`record_pr_review` SHALL post a new review record comment for a new head SHA even when the verdict, lens, and commands match an earlier record within 7 days.

#### Scenario: Head changes with identical verdict, lens, and commands
- **WHEN** `record_pr_review` runs for `<sha1>` and then for `<sha2>` with the same verdict, lens, and commands
- **THEN** the second call sends a `POST` for key `<sha2>:<lens>`, the new comment body contains `<sha2>`, and a third call for `<sha2>` sends no additional `POST`
