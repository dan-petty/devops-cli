# Proposal: #8601

## Why
`start_trial` and `end_trial` in `src/devops_cli/argo/trial.py` passed raw `context=context` (often `None`) to `apply_trial_namespace` and `delete_trial_namespace`, while the Argo CD Application calls resolved `k8s.context` via `resolve_context` or `KubernetesService`. When the active `kubeconfig` current-context differed from `k8s.context`, Namespace and Application mutations targeted different clusters.

## What Changes
- Resolve `resolved_context = resolve_context(context)` once in `start_trial` (when not `--dry-run`) and pass it to both `apply_trial_namespace` and `get_argo_crd_service`.
- Resolve `resolved_context = resolve_context(context)` once in `end_trial` (when not `--dry-run`) and pass it to both the Argo CD Application delete command and `delete_trial_namespace`.
- Keep `apply_trial_namespace` and `delete_trial_namespace` forwarding their `context` argument straight to `build_kubectl_cmd` without calling `resolve_context`.

## Capabilities
- `argo-cd-trial`: Resolve `k8s.context` once in `start_trial` and `end_trial` and pass the same context to all Application and Namespace calls.

## Impact
- `src/devops_cli/argo/trial.py`
- `tests/commands/test_argo_trial.py`

## Feasibility
Confirmed against `src/devops_cli/argo/trial.py`, `src/devops_cli/k8s/context.py`, and `tests/commands/test_argo_trial.py` on `origin/main` (`78bb16ddd`).

## Existing Tool Considered
Reused existing `resolve_context` (`devops_cli.k8s.context`) and `build_kubectl_cmd` (`devops_cli.config.commands`); no external tool or library is needed.
