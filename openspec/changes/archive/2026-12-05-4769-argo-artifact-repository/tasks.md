# Tasks

## 1. Behavior

- [x] 1.1 Add `k8s/devops/artifact-repositories.yaml`, `k8s/devops/workflowtemplate-argo-artifacts-test.yaml`, the `object-store:8333` egress rule in `k8s/devops/networkpolicy.yaml`, register both files in `k8s/devops/kustomization.yaml` and `PRODUCT_POST_HELM_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`), and add dry-run check in `tests/commands/k8s/test_k8s_devops_stack.py`.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && kubectl kustomize k8s/devops > /dev/null && uv run pytest -n 0 tests/commands/k8s/test_k8s_devops_stack.py`

## 2. Documents

- [x] 2.1 Document the new manifests in `k8s/README.md`, regenerate docs, and run `kubeconform`, `kube-linter`, and `make lint`.
  - Kind: documents.
  - Verification: `$ unset VIRTUAL_ENV && make lint`
