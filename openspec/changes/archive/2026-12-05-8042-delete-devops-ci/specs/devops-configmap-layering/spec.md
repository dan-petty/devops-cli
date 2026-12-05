## MODIFIED Requirements

### Requirement: Checked-in parameterized k8s/devops ConfigMaps and projected mounts
`k8s/devops/` SHALL track `configmap.yaml`, credential-free `configmap-sandbox.yaml`, and empty `configmap-overrides.yaml`, and every `k8s/devops/` workload SHALL set `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml` over a two-source projected `/config` volume validated by `ValidatingAdmissionPolicy roadmap-service-jobs`.

#### Scenario: Checked-in ConfigMaps and workload mounts pass k8s gate checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** all ConfigMaps validate against `Settings`, `devops-cli-config-sandbox` drops credential keys, and admission policy checks enforce both projected sources and `DEVOPS_CLI_CONFIG_OVERRIDE`
