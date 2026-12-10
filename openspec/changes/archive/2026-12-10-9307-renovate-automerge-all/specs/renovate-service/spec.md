## ADDED Requirements

### Requirement: Repository Renovate configuration keeps auto-merge enabled without approval holds
`.github/renovate.json` SHALL extend `github>dan-petty/github-workflows//renovate/base` and SHALL hold no `packageRules` entry that sets `automerge: false`, `platformAutomerge: false`, or `dependencyDashboardApproval: true`.

#### Scenario: Invariant test verifies Renovate auto-merge rules
- **WHEN** `tests/invariants/test_workflow_contracts.py::test_renovate_config_enables_automerge_without_approval_gates` runs
- **THEN** the test passes and confirms no rule disables auto-merge or requires Dependency Dashboard approval
