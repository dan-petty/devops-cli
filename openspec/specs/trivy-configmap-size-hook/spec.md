# trivy-configmap-size-hook Specification

## Purpose

The `trivy-configmap-size` pre-commit hook runs a custom Trivy Rego policy on rendered `k8s/devops/dashboards` manifests to refuse any `ConfigMap` exceeding 245,760 bytes before client-side apply hits the Kubernetes 262,144-byte annotation limit.

## Requirements

### Requirement: ConfigMap size Rego check
The Trivy Rego policy in `.trivy/checks/configmap-size.rego` (namespace `user`) SHALL fail any `ConfigMap` whose `count(json.marshal(input))` passes 245,760 bytes and SHALL name the ConfigMap and its byte count in the failure message.

#### Scenario: A ConfigMap over 245,760 bytes fails
- **WHEN** `trivy config` runs with `--config-check .trivy/checks`, `--check-namespaces user`, `--ignore-policy .trivy/ignore-builtin.rego`, `--skip-check-update`, `--disable-telemetry`, and `--exit-code 1` on a directory containing a ConfigMap over 245,760 bytes
- **THEN** the command exits 1 and its output names the ConfigMap and its byte count

#### Scenario: Rendered dashboards under the threshold pass
- **WHEN** `kubectl kustomize k8s/devops/dashboards` renders to a temporary directory and `trivy config` runs with the check flags on it
- **THEN** the command exits 0

### Requirement: trivy-configmap-size pre-commit hook
The `trivy-configmap-size` hook in `.pre-commit-config.yaml` SHALL run in stage `manual` on changes under `k8s/`, render `k8s/devops/dashboards` with `kubectl kustomize`, fail closed when the rendered file is empty, and run `trivy config` offline with telemetry disabled.

#### Scenario: Hook runs on k8s changes and all-files manual lint
- **WHEN** `uv run pre-commit run trivy-configmap-size --hook-stage manual --all-files` or `--files k8s/devops/dashboards/kustomization.yaml` runs
- **THEN** pre-commit runs the hook and exits 0

### Requirement: Tool list in docs/TESTING.md
`docs/TESTING.md` SHALL name `trivy` in the list of open tools that pre-commit hooks call.

#### Scenario: Markdown lint passes on docs/TESTING.md
- **WHEN** `uv run pre-commit run rumdl-check --hook-stage manual --files docs/TESTING.md` runs
- **THEN** the command exits 0
