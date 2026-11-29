# roadmap-watch-row Specification

## ADDED Requirements

### Requirement: Watch computes and reports review-due bot pull requests

`review_due(state)` SHALL return `True` for an open bot pull request whose `verdict(state)` is `PRVerdict.READY` with no `VERDICT_LABEL_NAMES` label and `review_head != head_sha` (either non-draft or repaired draft with `fix_checks_result == "repaired"`), leaving `due_steps(state)` unchanged, and `watch_round` SHALL report each due pull number in `WatchRoundResult.review_due`.

#### Scenario: Pure predicate and watch round identify due reviews while holding mergeable and fix-implementation PRs

- **WHEN** `review_due` evaluates green bot PRs across empty verdict/head, `verdict/mergeable`, matching `review_head`, `verdict/fix-implementation`, and repaired delivery drafts, and `watch_round` runs on an open green bot PR without verdict
- **THEN** `review_due` returns `True` only for unreviewed ready or repaired PRs while `fix_checks_check` returns `None` on `verdict/fix-implementation`, `due_steps` stays `(DueStep.READY,)`, and `WatchRoundResult.review_due` contains that pull number
