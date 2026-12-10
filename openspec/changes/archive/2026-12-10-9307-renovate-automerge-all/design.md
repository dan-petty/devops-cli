# Design

## Decisions
- Inherit GitHub native squash auto-merge (`platformAutomerge: true`, `automergeStrategy: "squash"`) from `github>dan-petty/github-workflows//renovate/base` and remove all local `automerge: false` and `dependencyDashboardApproval: true` overrides in `.github/renovate.json`.
- Guard the invariant in `tests/invariants/test_workflow_contracts.py` so future edits cannot silently re-introduce `automerge: false`, `platformAutomerge: false`, or `dependencyDashboardApproval: true`.

## Rejected alternatives
- Keeping `playwright` minor/major updates excluded from auto-merge or gating Python minor/major updates on Dependency Dashboard approval: rejected by the owner so all Renovate updates across all `dan-petty` repositories enable GitHub auto-merge consistently.
