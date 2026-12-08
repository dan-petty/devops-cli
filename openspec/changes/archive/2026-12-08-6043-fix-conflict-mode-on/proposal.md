# Proposal: #6043

## Why
`roadmap.fix_conflict.mode` has no value set in `k8s/devops/configmap.yaml`, so the cluster runs in code default `plan`. In `plan` mode, fix-conflict Jobs stop in `prepare` with `planned`, push nothing, and write no unit record, so conflicts stay unresolved and trigger a fresh plan Job daily.

## What Changes
- Set `roadmap.fix_conflict.mode: "on"` in `k8s/devops/configmap.yaml` beside `fix_checks`, with a comment citing owner decision D9 of 2026-11-13 in `#5482`.
- Record the `fix_conflict` result-line `n` (`2`, 0/2 succeeded in `plan`) and 95% Wilson interval (`[0.0%, 65.8%]`) in the pull request body, noting the merge waits for on or after 2026-12-12 18:28 UTC when D9's 1-week tier-2 `plan` period ends.

## Capabilities
- `roadmap-fix-conflict`: Enables `roadmap.fix_conflict.mode: "on"` in `k8s/devops/configmap.yaml`.

## Impact
- Lets fix-conflict Jobs run with `--confirm` after a person merges the pull request on or after 2026-12-12 18:28 UTC.

## Feasibility
Confirmed against `k8s/devops/configmap.yaml:244-245`, `src/devops_cli/config/settings.py`, and owner decision D9 in `#5482`.

## Existing Tool Considered
Alternatives check of 2026-12-07 recorded `none`; setting one key in `k8s/devops/configmap.yaml` uses existing `kubeconform` and `kube-linter` validators with zero new code.
