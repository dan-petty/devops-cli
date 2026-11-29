# Tasks

## 1. Remove Stale Environment Checkout Check

- [x] 1.1 Add `test_infra_checkout_runs_no_git_inspection` and remove `#7295` stale-checkout tests in `tests/k8s/test_environment.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_environment.py`
- [x] 1.2 Remove `_git_read`, `_behind_count`, `_dirty_count`, `_inspect_infra_checkout`, `_finalize_infra_tree`, `EnvironmentTree.checkout`/`branch`, and `write` plumbing from `src/devops_cli/k8s/environment.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/lang/en/errors.py`, and command callers (`argo.py`, `grafana.py`, `bootstrap.py`, `cluster_secret_push.py`, `mattermost_bootstrap.py`, `ollama.py`, `stack_lifecycle.py`)
  - Verification: `$ uv run devops ci test tests/k8s/test_environment.py tests/k8s/test_cluster_secret_push.py tests/commands/k8s/ tests/commands/test_argo* tests/commands/test_grafana*`

## Workflow follow-up

- Pending a person: delete the remaining inactive legacy webhook (`id: 692250036`) on `dan-petty/devops-cli` if desired.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
