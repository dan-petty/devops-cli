# Proposal: #7377

## Why
Pod lookup commands in `src/devops_cli/k8s/manifest_plans.py` (`plan_k8s_bootstrap_mattermost`), `src/devops_cli/commands/k8s/mattermost_bootstrap.py` (`_resolve_mattermost_pod`), and `src/devops_cli/commands/k8s/stack_lifecycle.py` (`bootstrap_openwebui`) select `jsonpath={.items[0].metadata.name}` without filtering for `status.phase=Running`. Leftover `Succeeded` or `Failed` pods with matching labels can sort first and cause `kubectl exec` to target an ended pod.

## What Changes
- Add `--field-selector=status.phase=Running` to `plan_k8s_bootstrap_mattermost` (`src/devops_cli/k8s/manifest_plans.py`) and Open-WebUI pod lookup (`src/devops_cli/commands/k8s/stack_lifecycle.py`).
- Add `--field-selector=status.phase=Running` and `-o json` with a `_first_running_pod(items)` helper in `_resolve_mattermost_pod` (`src/devops_cli/commands/k8s/mattermost_bootstrap.py`) so ended pods are skipped even when present in returned JSON items.
- Add tests in `tests/commands/test_k8s_bootstrap_mattermost.py` for dry-run argv, `_first_running_pod` ordering, both live selectors, and a source scan verifying no unfiltered `kubectl get pods` `.items[0]` lookup remains under `src/devops_cli`.

## Capabilities

### Modified Capabilities
- `mattermost-bootstrap`: Filter pod lookups by `status.phase=Running` and select only `Running` pods in bootstrap commands.

## Impact
- `src/devops_cli/k8s/manifest_plans.py`
- `src/devops_cli/commands/k8s/mattermost_bootstrap.py`
- `src/devops_cli/commands/k8s/stack_lifecycle.py`
- `tests/commands/test_k8s_bootstrap_mattermost.py`

## Feasibility
Verified against `src/devops_cli/k8s/manifest_plans.py`, `src/devops_cli/commands/k8s/mattermost_bootstrap.py`, `src/devops_cli/commands/k8s/stack_lifecycle.py`, and existing `status.phase=Running` usage in `src/devops_cli/ai/gateway_tune.py`.

## Existing Tool Considered
Uses `kubectl --field-selector=status.phase=Running` (already in use in `gateway_tune.py`); the alternatives check on `#7377` confirmed `none` with no new library needed (~15 lines of Python).
