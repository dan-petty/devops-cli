# Proposal: #7405

## Why
`devops k8s push-secrets` restarts workloads that read a Secret only when `SecretPlan.changed()` is `True`, which returns `False` when `live is None` (`src/devops_cli/k8s/secret_push.py:149-155, 629-631`). Workloads reading an `optional: true` Secret start before the first push with empty values and keep those empty values after the push creates the Secret.

## What Changes
- Update `_needs_restart` in `src/devops_cli/k8s/secret_push.py` to return `bool(plan.data()) and (plan.live is None or plan.changed())` so both created and changed Secrets trigger reader restarts in execution and `--plan`.
- Update `_plan_writes` in `src/devops_cli/k8s/secret_push.py` so dry-run restart entries report `the push creates or changes live <ref>'s data`.
- Update docstrings (`_restart`, `_needs_restart`, `preview_restarts`), CLI help (`src/devops_cli/lang/en/help.py`), generated CLI reference (`docs/commands/k8s.md`), `k8s/README.md`, and `docs/CLUSTER.md` to replace the changed-only restart wording.

## Capabilities

### Modified Capabilities
- `cluster-secret-keys`: Restart workloads that read a cluster Secret on creation as well as on change, and reflect created restarts in `--plan`, `--dry-run`, help text, and cluster documentation.

## Impact
- `src/devops_cli/k8s/secret_push.py`
- `src/devops_cli/lang/en/help.py`
- `docs/commands/k8s.md`, `docs/CLUSTER.md`, `k8s/README.md`
- `tests/k8s/test_cluster_secret_push.py`, `tests/k8s/test_cluster_secret_plan.py`

## Feasibility
Verified against `src/devops_cli/k8s/secret_push.py` (`_needs_restart`, `preview_restarts`, `_plan_writes`), `src/devops_cli/commands/k8s/cluster_secret_push.py`, `src/devops_cli/lang/en/help.py`, `docs/CLUSTER.md`, and `k8s/README.md`.

## Existing Tool Considered
Evaluated `stakater/Reloader` in `#7405`; rejected because Reloader is a cluster-side controller that gives no CLI `--plan` or `--dry-run` visibility or offline CLI tests, whereas extending `_needs_restart` and `_plan_writes` in `secret_push.py` takes a 1-line logic change.
