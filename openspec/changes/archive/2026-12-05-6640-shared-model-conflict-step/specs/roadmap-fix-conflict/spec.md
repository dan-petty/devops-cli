## ADDED Requirements

### Requirement: Unsettled model conflicts stop with class conflict
When deterministic rules and the shared model conflict resolver do not settle every conflict in the agent phase of `fix-conflict`, `implement`, or `fix-checks`, the round SHALL abort the rebase, report failure class `conflict`, and push nothing.

#### Scenario: Model returns no resolution
- **WHEN** a test runs the agent phase on a source-file conflict and the fake model returns unresolved
- **THEN** the rebase aborts, the round ends stopped with failure class `conflict`, and no push occurs
