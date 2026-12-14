## ADDED Requirements

### Requirement: Review gate requires two distinct clean reviews on the head SHA
`resolve_review_decision` SHALL require at least `CONST_PR_REQUIRED_CLEAN_REVIEWS` (2) distinct reviewers whose latest review state is `APPROVED` targeting `head_sha`, SHALL ignore reviews on older commits, SHALL count each reviewer at most once, and SHALL return `REVIEW_REQUIRED` when `head_sha` is empty.

#### Scenario: One clean review fails and two distinct clean reviews pass
- **WHEN** `resolve_review_decision` receives one `APPROVED` review on `head_sha`, or two from the same reviewer, or one on `head_sha` and one on an older commit, or empty `head_sha`
- **THEN** it returns `REVIEW_REQUIRED`, and `get_pr_monitoring_status` includes a blocker starting with `PR #<n> requires review approval before merging`

#### Scenario: Two distinct reviewers on the head SHA pass
- **WHEN** `resolve_review_decision` receives two `APPROVED` reviews from two distinct reviewers whose `commit_id` equals `head_sha`
- **THEN** it returns `APPROVED`
