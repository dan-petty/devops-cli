# Design

## Decisions
- Apply the spec fix as a `MODIFIED Requirements` delta in `specs/repos-drift-alerts/spec.md` targeting `Requirement: A nightly Job runs the drift check as the App` so archiving updates `openspec/specs/repos-drift-alerts/spec.md` while keeping spec validation strict.

## Rejected alternatives
- Leaving `openspec/specs/repos-drift-alerts/spec.md` referencing `devops ci`: the deleted command fails when run.
