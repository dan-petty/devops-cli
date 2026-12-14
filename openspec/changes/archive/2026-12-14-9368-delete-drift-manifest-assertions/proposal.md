# Proposal: Delete manifest assertions of the drift test (#9368)

## Why

`test_github_settings_drift_manifests_kustomization_and_base_config` in `tests/k8s/test_github_settings_drift.py` reads and asserts values of four committed Kubernetes/Argo manifests, which violates `docs/TESTING.md`. The `kube-linter`, `kubeconform`, `argo-lint`, and `trivy config` hooks validate those manifests.

## What Changes

- Delete `test_github_settings_drift_manifests_kustomization_and_base_config` and its unused imports from `tests/k8s/test_github_settings_drift.py`.
- Keep all remaining behavioral tests in `tests/k8s/test_github_settings_drift.py`.
