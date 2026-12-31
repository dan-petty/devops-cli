# Spec Delta

## MODIFIED Requirements

### Requirement: Unsettled model conflicts stop with class conflict
When deterministic rules and the shared model conflict resolver do not settle every conflict in the agent phase of `fix-conflict`, `implement`, or `fix-checks`, the round SHALL abort the rebase, report failure class `conflict` with the cause in the reason, and push nothing. The cause is the reason of the model, the error of the model call, such as its output limit, or the reason of git.

#### Scenario: Model returns no resolution
- **WHEN** a test runs the agent phase on a source-file conflict and the fake model returns unresolved
- **THEN** the rebase aborts, the round ends stopped with failure class `conflict` and the reason of the model, and no push occurs

#### Scenario: The output limit cuts the reply
- **WHEN** the call of the model ends at its output token limit
- **THEN** the reason of the stop names that limit
