# Tasks

## 1. Behavior

- [x] 1.1 Write failing invariant test in `tests/invariants/test_workflow_contracts.py`
  - Verification: `$ .venv/bin/python -c "import tests.invariants.test_workflow_contracts as m; m.test_renovate_config_enables_automerge_without_approval_gates()"`
- [x] 1.2 Remove `automerge: false` and `dependencyDashboardApproval: true` from `.github/renovate.json` and add `automergeStrategy: "squash"` to `vulnerabilityAlerts`
  - Verification: `$ jq empty .github/renovate.json && .venv/bin/python -c "import tests.invariants.test_workflow_contracts as m; m.test_renovate_config_enables_automerge_without_approval_gates()"`

## 2. Documents

- [x] 2.1 Update `docs/SDLC.md` and `docs/CLUSTER.md` for `dan-petty/github-workflows//renovate/base` and GitHub native squash auto-merge
  - Verification: `$ rumdl check docs/SDLC.md docs/CLUSTER.md`
