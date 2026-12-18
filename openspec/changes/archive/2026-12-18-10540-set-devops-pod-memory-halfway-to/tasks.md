# Tasks

## 1. Set the memory

Kind: manifest. Reads: `k8s/devops/browser-relay/deployment.yaml`, `k8s/devops/mcp-server/deployment.yaml`, `k8s/devops/valkey-roadmap/kustomization.yaml`. Changes: the same files and `docs/CLUSTER.md`.

- [x] 1.1 Set the requests and limits of the table in the issue.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
