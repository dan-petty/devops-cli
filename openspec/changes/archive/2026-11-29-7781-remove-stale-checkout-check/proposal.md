# Proposal: #7781

## Why

In `#7781`, `resolve_environment` runs local `git` commands (`_inspect_infra_checkout` and `_finalize_infra_tree`, introduced by `#7295`) against `infra.repos` checkouts and raises `ConfigurationError` when `write=True` encounters unpulled commits, uncommitted or untracked files, or `core.bare=true`. This blocks cluster commands such as `devops k8s push-secrets` even when the working checkout state does not affect the operation.

## What Changes

Removes the stale, dirty, and bare checkout inspection from `resolve_environment` and removes observable stderr warnings, `ConfigurationError` refusals, and `EnvironmentTree.checkout` / `EnvironmentTree.branch` fields from the `k8s-environment-root` capability. Also removes `write=bool` from `resolve_environment`, `load_cluster_secrets_table`, and all cluster command call sites, along with the three unused error templates in `ERRORS.k8s`. This change fits one pull request.

## Capabilities

### Modified Capabilities
- `k8s-environment-root`: Remove the eight checkout-inspection requirements (`Checkout and branch on the tree`, `Read warns on a stale checkout`, `Read warns on a dirty checkout`, `Write refuses a stale checkout`, `Bare flag with a worktree`, `Local data only`, `Writing commands ask for a write tree`, and `Dry run warns and does not refuse`).

## Impact

- `src/devops_cli/k8s/environment.py`
- `src/devops_cli/k8s/cluster_secrets.py`
- `src/devops_cli/lang/en/errors.py`
- `src/devops_cli/commands/argo.py`
- `src/devops_cli/commands/grafana.py`
- `src/devops_cli/commands/k8s/bootstrap.py`
- `src/devops_cli/commands/k8s/cluster_secret_push.py`
- `src/devops_cli/commands/k8s/mattermost_bootstrap.py`
- `src/devops_cli/commands/k8s/ollama.py`
- `src/devops_cli/commands/k8s/stack_lifecycle.py`
- `tests/k8s/test_environment.py`

## Feasibility

Confirmed directly against `src/devops_cli/k8s/environment.py`, `src/devops_cli/commands/k8s/cluster_secret_push.py`, and running `uv run devops k8s push-secrets --only devops/devops-cli` (`devops-cli 0.250.0`), which exited 1 with `ConfigurationError` due to an untracked `argo-workflows/` folder and unpulled commits in the configured `infra.repos` checkout.

## Existing Tool Considered

No external tool applies because this change deletes internal git inspection code (`_git_read`, `_behind_count`, `_dirty_count`, `_inspect_infra_checkout`, `_finalize_infra_tree`), three error strings (`environment_checkout_behind`, `environment_checkout_dirty`, `environment_checkout_bare`), `write: bool` arguments across eight command call sites, and the associated `#7295` test suite in `tests/k8s/test_environment.py`.
