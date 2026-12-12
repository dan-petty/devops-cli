# Proposal: #9591

## Why
`.github/renovate.json` holds its own copy of the rule that holds a Python update until `uv` can lock it (#9574). The shared preset `renovate/base.json` of dan-petty/github-workflows has the same settings since dan-petty/github-workflows#215, and this repository extends the preset. Two copies drift.

## What Changes
- `.github/renovate.json`: delete the `pep621` rule with `prCreation: "status-success"` and the file option `statusCheckWhen`.
- Spec `renovate-service`: the requirement names the preset as the owner of the settings.
- `docs/ROUTINE_TASKS.md`: section 7 names the preset.

## Capabilities
Modified: one requirement of `renovate-service`.

## Impact
No change of behavior: the preset gives the same settings. The group `python dependencies` of the preset leaves out `pep621`, as before.

## Feasibility
A local Renovate run (`--platform=local --dry-run=lookup`, Renovate 44.239.2) on a copy of `main` without the rule shows `statusCheckWhen: {artifactError: always}`, a `pep621` rule with `prCreation: status-success` and `internalChecksAsSuccess: true`, and the group `python dependencies` with `matchManagers: ["!pep621"]`, all from the preset. `renovate-config-validator --strict --no-global .github/renovate.json` exits `0`.

## Existing Tool Considered
Renovate `extends` with the shared preset. No new code.
