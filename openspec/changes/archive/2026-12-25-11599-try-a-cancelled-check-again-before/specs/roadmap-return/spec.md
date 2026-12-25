## MODIFIED Requirements

### Requirement: Return clears implement run keys
`apply_return` (used by `devops roadmap return`) SHALL clear implement run keys (`implement.job`, `implement.job_state`, `implement.stopped`, `implement.failure`, `implement.left_action`, `implement.check`, `implement.branch`, `implement.pr`, `implement.cancel_try`, and related run delivery keys) by default when returning an item to `New`. With `clear_implement` false it SHALL clear only the keys that its caller names.

#### Scenario: Manual return clears the implement record
- **WHEN** an item holds `implement.job`, `implement.stopped`, `implement.failure`, `implement.branch`, and `implement.pr` and `apply_return` runs from `plan_return`
- **THEN** those implement keys are cleared from the returned item's job record

#### Scenario: A returned item holds no cancel try
- **WHEN** an item holds `implement.cancel_try` and `apply_return` runs from `plan_return` with the default `clear_implement`
- **THEN** `implement.cancel_try` is cleared from the returned item's job record
