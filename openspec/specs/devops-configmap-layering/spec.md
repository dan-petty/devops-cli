# devops-configmap-layering Specification

## Purpose

Layered `DEVOPS_CLI_CONFIG_OVERRIDE` settings precedence, checked-in `k8s/devops/` parameterized ConfigMaps (`devops-cli-config`, `devops-cli-config-sandbox`, `devops-cli-config-overrides`), projected `/config` volume mounts, and Argo CD GitOps lifecycle behavior.

## Requirements

### Requirement: Layered DEVOPS_CLI_CONFIG_OVERRIDE settings source
The settings loader SHALL read an optional YAML file named by `DEVOPS_CLI_CONFIG_OVERRIDE` with higher precedence than `DEVOPS_CLI_CONFIG`, project config, and global config, and lower precedence than `DEVOPS_CLI_*` environment variables, including cache invalidation and `devops config audit-keys`.

#### Scenario: Override file supersedes project config below env vars
- **WHEN** `DEVOPS_CLI_CONFIG_OVERRIDE` points to a YAML file setting `service.poll_interval_seconds` alongside a lower-layer `DEVOPS_CLI_CONFIG`
- **THEN** `load_settings()` returns the override value unless a `DEVOPS_CLI_*` environment variable overrides it

### Requirement: Checked-in parameterized k8s/devops ConfigMaps and projected mounts
`k8s/devops/` SHALL track `configmap.yaml`, credential-free `configmap-sandbox.yaml`, and empty `configmap-overrides.yaml`, and every `k8s/devops/` workload SHALL set `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml` over a two-source projected `/config` volume validated by `ValidatingAdmissionPolicy roadmap-service-jobs`.

#### Scenario: Checked-in ConfigMaps and workload mounts pass k8s gate checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** all ConfigMaps validate against `Settings`, `devops-cli-config-sandbox` drops credential keys, and admission policy checks enforce both projected sources and `DEVOPS_CLI_CONFIG_OVERRIDE`
