# roadmap-eval-review Specification

## Purpose

Measure agreement between the `review` model verdict and person verdict labels on closed pull requests.

## ADDED Requirements

### Requirement: Human verdict workflow labels
`WORKFLOW_LABELS` SHALL declare `human-verdict/mergeable`, `human-verdict/reject`, and `human-verdict/issue-changed` with colors and descriptions.

#### Scenario: Workflow labels include the human verdict family
- **WHEN** `tests/commands/test_roadmap_eval_review.py` inspects `WORKFLOW_LABELS`
- **THEN** all three labels exist with non-empty colors and descriptions.

### Requirement: Read-only review agreement evaluation
`devops roadmap eval review` SHALL judge closed pull requests labeled `human-verdict/mergeable` or `human-verdict/reject`, skip `human-verdict/issue-changed` and unlabeled pull requests, build a `ReviewCase` from each pull request and its linked issue, write nothing to GitHub, and print `agreement=<ratio> count=<n>`.

#### Scenario: Two agreements across three judged pull requests
- **WHEN** three judged pull requests produce two agreements
- **THEN** the command outputs `agreement=0.67 count=3` and performs no GitHub write.

### Requirement: Job success documentation names review evaluation
`docs/roadmap/job-success.md` SHALL name `devops roadmap eval review`, `p90` `input_tokens_max`, and state that `judged` alone does not suffice.

#### Scenario: Job success documentation check
- **WHEN** `tests/commands/test_roadmap_eval_review.py` reads `docs/roadmap/job-success.md`
- **THEN** all required phrases are present.
