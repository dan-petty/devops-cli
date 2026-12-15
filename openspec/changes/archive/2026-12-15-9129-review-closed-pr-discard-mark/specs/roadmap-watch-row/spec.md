## ADDED Requirements

### Requirement: Watch row collects closed pull requests with a review.discard mark

When a roadmap item holds a `review.discard` mark `<pull>:<head>` and GitHub reports pull request `<pull>` as closed, unmerged, and at head `<head>`, the watch row SHALL include `<pull>` in `WatchRoundResult.review_due` and record its `ReviewDue` entry so `run_review_round` launches at most one review Job `review-<pull>-<head>` for that pull number and head without creating duplicate Jobs on repeated rounds.

#### Scenario: Watch round collects a closed discarded pull request
- **WHEN** a watch round runs with zero open pull requests and an item holding `review.discard` for closed, unmerged pull request `<pull>` at `<head>`
- **THEN** `WatchRoundResult.review_due` includes `<pull>`

#### Scenario: Review launcher creates one Job and skips duplicates across rounds
- **WHEN** `watch_round` or `run_review_round` runs twice for the same closed pull request `<pull>` and head `<head>`
- **THEN** exactly one review Job `review-<pull>-<head>` is created
