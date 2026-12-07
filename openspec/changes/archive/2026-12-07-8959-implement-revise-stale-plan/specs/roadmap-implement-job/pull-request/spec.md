## ADDED Requirements

### Requirement: Marked runs take title from revised proposal first
When `ImplementState.plan_older` is true, `_describe` SHALL resolve the PR title summary from `## Summary`, then `## What Changes`, using `implement.plan_summary` only when neither section yields one.

#### Scenario: Revised proposal with What Changes and no Summary
- **WHEN** `_describe` runs on a marked item whose proposal has `## What Changes` and no `## Summary`
- **THEN** the PR title uses `## What Changes` instead of `implement.plan_summary`
