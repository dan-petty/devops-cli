# Tasks

## 1. Behavior

- [x] 1.1 Add `livenessProbe` and remove `ignore-check.kube-linter.io/no-liveness-probe` in `k8s/devops/crawl4ai/deployment.yaml`
  - Verification: `$ uv run devops ci --check --no-cache --only kube-linter,k8s`

## 2. Documents

- [x] 2.1 Validate specs and manifests
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,openspec`
