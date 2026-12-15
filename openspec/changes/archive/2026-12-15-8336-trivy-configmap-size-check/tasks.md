## 1. Rego Check and Pre-commit Hook

Kind: other.

- [x] 1.1 Add `.trivy/checks/configmap-size.rego` and `.trivy/ignore-builtin.rego`.
- [x] 1.2 Add the `trivy-configmap-size` hook to `.pre-commit-config.yaml` in stage `manual` matching `^k8s/`.
- [x] 1.3 Add `trivy` to the open hook tools list in `docs/TESTING.md`.
- [x] 1.4 Verify over-limit ConfigMap fails (exit 1) and current `k8s/devops/dashboards` render passes (exit 0) via `trivy config` and `pre-commit run trivy-configmap-size --hook-stage manual`.
