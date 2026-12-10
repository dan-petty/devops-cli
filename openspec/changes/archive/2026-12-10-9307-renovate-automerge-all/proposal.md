# Proposal: #9307

## Why
`.github/renovate.json` disables auto-merge on Playwright minor and major updates (`"automerge": false`) and gates Python minor and major updates behind `"dependencyDashboardApproval": true`. `docs/SDLC.md` and `docs/CLUSTER.md` still refer to the legacy `dan-petty/infra//renovate/base` preset and `platformAutomerge: false` behavior.

## What Changes
- Remove `"automerge": false` on `playwright` minor and major updates and `"dependencyDashboardApproval": true` on Python minor and major updates in `.github/renovate.json`.
- Set `"automergeStrategy": "squash"` in `vulnerabilityAlerts` of `.github/renovate.json`.
- Add an invariant test in `tests/invariants/test_workflow_contracts.py` enforcing that `.github/renovate.json` extends `github>dan-petty/github-workflows//renovate/base` and sets no `automerge: false`, `platformAutomerge: false`, or `dependencyDashboardApproval: true`.
- Update `docs/SDLC.md` and `docs/CLUSTER.md` to document GitHub native squash auto-merge (`platformAutomerge: true`) from `github>dan-petty/github-workflows//renovate/base` without approval holds.

## Capabilities
- `renovate-service`: Repository Renovate configuration enables GitHub native squash auto-merge on all updates without approval gates.

## Impact
- `.github/renovate.json`
- `tests/invariants/test_workflow_contracts.py`
- `docs/SDLC.md`
- `docs/CLUSTER.md`

## Feasibility
Verified directly against `.github/renovate.json`, live GitHub rulesets (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`), and `dan-petty/github-workflows` PR #211 (`renovate/base.json`).

## Existing Tool Considered
Renovate's built-in `platformAutomerge` and `automergeStrategy` options and GitHub's native auto-merge feature cover the need with zero custom code.
