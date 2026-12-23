# Tasks

## 1. Behavior

- [x] 1.1 Add `k8s/devops/limitrange.yaml` and register it in `k8s/devops/kustomization.yaml`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Documents

- [x] 2.1 Add row `ST6` to Table 6 of `docs/SERVICE_PATTERNS.md`
  - Verification: `$ uv run devops docs check`
