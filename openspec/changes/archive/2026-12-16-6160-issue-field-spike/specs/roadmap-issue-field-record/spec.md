## ADDED Requirements

### Requirement: Record of the issue-field spike
`docs/ROADMAP_WORKFLOW.md` SHALL give the result of the issue-field spike: each write and read-back, the App permission, the webhook event and action, the board view, and one of `replace`, `add` or `neither` for issue types and for issue fields.

#### Scenario: The documents pass their checks
- **WHEN** `uv run devops docs check` runs
- **THEN** the command exits 0
