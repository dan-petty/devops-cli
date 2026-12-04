# Tasks

## 1. Kubernetes Manifests and Stack Registration

- [x] 1.1 Verify offline k8s checks (`argo lint --offline` / `kubectl kustomize`) before adding manifests
  - Verification: `$ kubectl kustomize k8s/devops > /dev/null`
- [x] 1.2 Add `k8s/devops/configmap-roadmap-limits.yaml`, `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, and `k8s/devops/cronworkflow-roadmap-resolve.yaml`, and register them in `k8s/devops/kustomization.yaml`
  - Verification: `$ argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml k8s/devops/cronworkflow-roadmap-resolve.yaml`
- [x] 1.3 Add `roadmap.resolve` defaults (`mode: plan`, `repos`, `limit: 5`) to `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, and register the new manifests in `src/devops_cli/commands/k8s/stack_lifecycle.py`
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py tests/commands/k8s/test_k8s_devops_stack.py`

## 2. Documents and Gate Verification

- [x] 2.1 Update `k8s/README.md` Directory Structure and `docs/CLUSTER.md` with the scheduled `roadmap-resolve` workflow and limits ConfigMap
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,typecheck,docs,kube-linter`
- [x] 2.2 Run `kubectl kustomize k8s/devops` to verify the rendered `roadmap-resolve` objects, ADR 0022 labels, synchronization, retry strategy, plan-mode args, and ConfigMap values
  - Verification: `$ kubectl kustomize k8s/devops`
