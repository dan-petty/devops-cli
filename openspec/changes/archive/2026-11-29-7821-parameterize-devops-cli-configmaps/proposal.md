# Proposal: #7821

## Why
`k8s/devops/configmap.yaml` was gitignored and only generated imperatively from `k8s/devops/configmap.example.yaml` by `devops k8s deploy-stack --stack devops`. On Argo CD clusters, ConfigMap changes merged in `dan-petty/devops-cli` never reconciled via GitOps, requiring manual imperative commands and leaving `devops-cli-config` excluded as an orphan in `dan-petty/homelab`.

## What Changes
- Add `DEVOPS_CLI_CONFIG_OVERRIDE` (`CONST_CONFIG_OVERRIDE_ENV`) layered above `DEVOPS_CLI_CONFIG`, project config, and global config, and below `DEVOPS_CLI_*` environment variables.
- Check in parameterized `k8s/devops/configmap.yaml` (`devops-cli-config`), credential-free `k8s/devops/configmap-sandbox.yaml` (`devops-cli-config-sandbox`), and empty `k8s/devops/configmap-overrides.yaml` (`devops-cli-config-overrides`), listing all three in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]` while removing `/k8s/devops/configmap.yaml` from `.gitignore`.
- Mount `config` across all ten `k8s/devops/` pod specs as a projected volume containing the base ConfigMap (`devops-cli-config` or `devops-cli-config-sandbox`) plus `devops-cli-config-overrides`, and set `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml`.
- Update ValidatingAdmissionPolicy `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) and `tests/gate/k8s_checks/` to enforce the two-source projected `config` volume and `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml`.
- Skip imperative ConfigMap overwrites on Argo CD clusters in `_handle_argo_managed_deployment`, while on native clusters apply checked-in manifests before rendering active `devops-cli-config` and `devops-cli-config-sandbox`.
- Register `DEVOPS_CLI_CONFIG_OVERRIDE` in `src/devops_cli/config/env.py` and update CLI docs, k8s docs, and tests.

## Capabilities
- `devops-configmap-layering`: Layered `DEVOPS_CLI_CONFIG_OVERRIDE` settings precedence, checked-in `k8s/devops/` ConfigMaps (`devops-cli-config`, `devops-cli-config-sandbox`, `devops-cli-config-overrides`), and Argo CD vs native deployment lifecycle.
- `k8s-planner-run-job`: Updated planner Job `config` volume projection (`devops-cli-config-sandbox` + `devops-cli-config-overrides`) and GitOps sync behavior on Argo CD clusters.

## Impact
- `Application devops` in Argo CD reconciles checked-in defaults from `dan-petty/devops-cli` alongside environment overrides patched into `devops-cli-config-overrides` in `dan-petty/homelab`.
- Cluster-specific values (`service.repos`, `service.github_app`, `service.poll_interval_seconds`, `service.github_requests_per_hour`) live cleanly in `dan-petty/homelab` without duplicating product defaults.

## Feasibility
Verified against the existing `DEVOPS_CLI_CONFIG` loader in `src/devops_cli/config/settings.py`, all ten pod specs in `k8s/devops/`, ValidatingAdmissionPolicy CEL compilation, `kube-linter`, Kustomize renders composing `dan-petty/homelab` strategic-merge patches, and `pytest`.

## Existing Tool Considered
Kubernetes projected volumes (`spec.volumes[].projected.sources`) combined with Pydantic BaseSettings file layering cover multi-source ConfigMap mounting natively inside pods without adding an init container or external config-merger sidecar.
