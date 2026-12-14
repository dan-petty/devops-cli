# kubeconform-hook Specification

## Purpose

The `kubeconform` pre-commit hook validates rendered `k8s/devops` manifests with `bash -c` and `set -o pipefail`, failing closed if `kubectl kustomize` errors or if `kubeconform` reports 0 resources.

## Requirements

### Requirement: kubeconform hook fails when kustomize fails or renders zero resources
The `kubeconform` pre-commit hook in `.pre-commit-config.yaml` SHALL run under `bash -c` with `set -o pipefail` and SHALL exit non-zero when `kubectl kustomize k8s/devops` fails or when `kubeconform` summarizes 0 resources.

#### Scenario: Missing kustomize folder fails closed
- **WHEN** the hook pipeline runs against a nonexistent kustomize directory
- **THEN** the command exits non-zero instead of returning 0

#### Scenario: Valid k8s/devops manifests pass
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on `k8s/devops`
- **THEN** the hook validates the rendered resources and exits 0
