## ADDED Requirements

### Requirement: The review gate reads the required approval count of the rules
`devops pr monitor` SHALL read the `pull_request` rule of the base branch. It SHALL NOT name a review approval as a blocker when the rule sets `required_approving_review_count` to 0, or when the rules hold no `pull_request` rule, and no review requests changes. It SHALL name the review approval when the rule requires at least one approval, and when the rules cannot be read.

#### Scenario: A blocked pull request with an approval count of 0
- **WHEN** the `pull_request` rule of the base branch sets `required_approving_review_count` to 0, no review requests changes, no review approves the head, and the test calls `devops pr monitor <n>`
- **THEN** the output names no review approval as a blocker

#### Scenario: An approval count of 1 with no approval of the head
- **WHEN** the `pull_request` rule of the base branch sets `required_approving_review_count` to 1, no review approves the head, and the test calls `devops pr monitor <n>`
- **THEN** the output names the review approval as a blocker and the command exits 2

#### Scenario: The rules cannot be read
- **WHEN** the read of the rules of the base branch fails and no review approves the head
- **THEN** the output names the review approval as a blocker

#### Scenario: A review requests changes with an approval count of 0
- **WHEN** a review of the pull request requests changes and the `pull_request` rule sets `required_approving_review_count` to 0
- **THEN** the output names the requested changes as a blocker

## MODIFIED Requirements

### Requirement: Review gate requires two distinct clean reviews on the head SHA
`resolve_review_decision` SHALL require at least `CONST_PR_REQUIRED_CLEAN_REVIEWS` (2) distinct reviewers whose latest review state is `APPROVED` targeting `head_sha`, SHALL ignore reviews on older commits, SHALL count each reviewer at most once, and SHALL return `REVIEW_REQUIRED` when `head_sha` is empty.

#### Scenario: One clean review fails and two distinct clean reviews pass
- **WHEN** `resolve_review_decision` receives one `APPROVED` review on `head_sha`, or two from the same reviewer, or one on `head_sha` and one on an older commit, or empty `head_sha`
- **THEN** it returns `REVIEW_REQUIRED`, and `get_pr_monitoring_status` includes a blocker starting with `PR #<n> requires review approval before merging` when the rules of the base branch require at least one approval

#### Scenario: Two distinct reviewers on the head SHA pass
- **WHEN** `resolve_review_decision` receives two `APPROVED` reviews from two distinct reviewers whose `commit_id` equals `head_sha`
- **THEN** it returns `APPROVED`
