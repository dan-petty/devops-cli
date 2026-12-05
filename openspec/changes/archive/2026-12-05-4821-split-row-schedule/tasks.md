# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `roadmap-split` kustomize render, secret keys, schedule, synchronization, and `deploy-stack` in `tests/commands/k8s/test_k8s_devops_stack.py`.
  - Verification: `unset VIRTUAL_ENV && uv run pytest tests/commands/k8s/test_k8s_devops_stack.py -n 0`
- [x] 1.2 Add `k8s/devops/workflowtemplate-roadmap-split.yaml` and `k8s/devops/cronworkflow-roadmap-split.yaml`, register both in `k8s/devops/kustomization.yaml` and `src/devops_cli/commands/k8s/stack_lifecycle.py`.
  - Verification: `unset VIRTUAL_ENV && uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && kubectl kustomize k8s/devops | kubectl apply --dry-run=server -f -`

## 2. Documents

- [x] 2.1 Update `k8s/README.md` and `docs/CLUSTER.md`, then verify `uv run devops docs check` and `make lint`.
  - Verification: `unset VIRTUAL_ENV && uv run devops docs check && make lint`
