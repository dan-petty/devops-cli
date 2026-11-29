# Design

## Decisions
- Load `DEVOPS_CLI_CONFIG_OVERRIDE` between `DEVOPS_CLI_*` environment variables and `DEVOPS_CLI_CONFIG` (project/global layers) in `setting_sources` and `ConfigLayers`, sharing `_resolve_env_config_path` and cache invalidation stamps so override changes reload dynamically like `DEVOPS_CLI_CONFIG`.
- Use a two-source `projected` volume (`devops-cli-config` or `devops-cli-config-sandbox` providing `devops-cli.yaml`, plus `devops-cli-config-overrides` providing `overrides.yaml`) instead of `configMapGenerator` or patching the full `devops-cli-config` YAML string in Kustomize, preserving deep dictionary merge semantics inside `devops-cli`.
- Enforce the exact two-source `projected` volume (`sources[0]` = `devops-cli-config` or `devops-cli-config-sandbox`, `sources[1]` = `devops-cli-config-overrides`) and `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml` in `ValidatingAdmissionPolicy roadmap-service-jobs`.
- Apply checked-in manifests (`kubectl apply -k`) before `_apply_devops_configmap` on native clusters so local active config overrides apply cleanly, while skipping imperative ConfigMap writes on Argo CD clusters.

## Rejected alternatives
- Strategic-merge patching `devops-cli-config` directly in `dan-petty/homelab`: rejected because `data["devops-cli.yaml"]` is a multi-line YAML string, so Kustomize would overwrite every default key (`ai`, `telemetry`, `roadmap`) rather than merging keys.
- Merging `devops-cli.yaml` and `overrides.yaml` in an init container: rejected because mounting both keys natively via `projected` and reading `DEVOPS_CLI_CONFIG_OVERRIDE` in Python avoids shell init containers on every Job and Deployment.
