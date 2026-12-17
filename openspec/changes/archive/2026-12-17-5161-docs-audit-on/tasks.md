# Tasks

## 1. Behavior

- [x] 1.1 Set `roadmap.docs_audit.mode` to `on` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, and update the stack test
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_devops_stack.py -q`

## 2. Documents

- [x] 2.1 Update the `docs-audit-schedule` specification
  - Verification: `$ uv run devops openspec archive 5161-docs-audit-on`

## Post-merge checks

- Pending an agent: after the Argo CD sync, run `kubectl get cm devops-cli-config -n devops -o yaml` and confirm that `roadmap.docs_audit.mode` is `on`.
- Pending an agent: after the first weekly run in mode `on`, confirm that the run filed the planned issues.
- Pending an agent: after 2 runs in mode `on`, confirm that no repository has a duplicate finding issue.
