# Tasks

## 1. Behavior

- [x] 1.1 Update gate checks in `tests/gate/k8s_checks/stage_job.py`, `tests/gate/k8s_checks/runner.py`, and `tests/gate/k8s_checks/devops_runtime.py` to require `:set-by-environment` on base `devops-cli` images and verify `mcp-server` digest substitution
  - Verification: `$ uv run devops ci --check --only k8s`
- [x] 1.2 Add `:set-by-environment` to all `ghcr.io/dan-petty/devops-cli/{service,runner,mcp-server}` images in `k8s/devops/`, remove all eight `ignore-check.kube-linter.io/latest-tag` annotations, and update `k8s/devops/kustomizeconfig.yaml`
  - Verification: `$ uv run devops ci --check --only kube-linter --only k8s`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` Service Image Updates section for `:set-by-environment`
  - Verification: `$ uv run devops ci docs`
