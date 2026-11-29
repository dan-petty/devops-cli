# Proposal: #7781

## Why

`resolve_environment` inspects `infra.repos` checkouts with local `git` commands (`_inspect_infra_checkout` and `_finalize_infra_tree`, added in #7678 for #7295). When a checkout is behind its upstream or holds uncommitted or untracked files, cluster commands such as `devops k8s push-secrets` fail with `ConfigurationError` even when the command needs no clean or fast-forwarded infra checkout. Closes #7781.

## What Changes

- Remove `_git_read`, `_behind_count`, `_dirty_count`, `_inspect_infra_checkout`, and `_finalize_infra_tree` from `src/devops_cli/k8s/environment.py`.
- Remove the `checkout` and `branch` fields from `EnvironmentTree` and the `write` keyword from `resolve_environment`, `load_cluster_secrets_table`, `_default_dashboard_dirs`, `_stack_roots`, and their cluster command callers.
- Remove `environment_checkout_behind`, `environment_checkout_dirty`, and `environment_checkout_bare` from `K8sErrorMessages` in `src/devops_cli/lang/en/errors.py`.
- Update `tests/k8s/test_environment.py` to test that `resolve_environment` and cluster commands succeed with no git calls and no warning or `ConfigurationError` when an `infra.repos` checkout has uncommitted changes, untracked files, or commits behind upstream.
- Update `openspec/specs/k8s-environment-root/spec.md` to remove the stale-checkout requirements added by `#7295`.

## Capabilities

- `k8s-environment-root` (modified): `resolve_environment` resolves the environment tree without running git status checks or blocking cluster commands on stale or dirty `infra.repos` checkouts.

## Impact

- Cluster commands (`devops k8s push-secrets`, `devops k8s deploy-stack`, `devops k8s teardown-stack`, `devops k8s bootstrap`, `devops k8s bootstrap-mattermost`, `devops k8s ollama prune`, `devops argo cd apps bootstrap-gitops`, `devops grafana dashboards sync`) run against local `infra.repos` checkouts without failing on dirty or behind git state.
- Rollback: `git revert`.

## Feasibility

- Confirmed in `src/devops_cli/k8s/environment.py:190-313`, `src/devops_cli/lang/en/errors.py:257-268`, `src/devops_cli/k8s/cluster_secrets.py:502-514`, and callers in `src/devops_cli/commands/`.
- Confirmed no callers outside those files read `EnvironmentTree.checkout`, `EnvironmentTree.branch`, or pass `write=` to `resolve_environment`.

## Existing Tool Considered

No external tool controls this application policy check; the change removes the custom git-inspection code added in `#7678` (`src/devops_cli/k8s/environment.py:237-313`). Estimated cost: ~3k tokens, ~15 minutes.
