# Proposal: #7460

## Why
`devops k8s deploy-stack` renders `devops-cli-config` in `src/devops_cli/k8s/configmap.py` and copies only `service` from `config.yaml`, omitting `infra.repos`. Inside the cluster, `run_drift_all` in `src/devops_cli/infra/drift.py` finds no eligible repository and exits `0` with `drift_all_no_repos`, making the daily `infra-drift` Workflow end green without checking any infrastructure repository.

## What Changes
- Pass `active_settings.infra.repos` from `render_active_devops_configmap` into `render_devops_configmap_content`.
- Serialize each `InfraRepoConfig` entry with `repo`, `agent_access`, and non-`None` `path`, replacing any template `infra.repos` entries while leaving templates without `infra` unchanged when `infra_repos` is empty.
- Change `run_drift_all` to return exit code `1` alongside `MESSAGES.infra.drift_all_no_repos` when no entry of `infra.repos` has `agent_access` of `plan` or higher.

## Capabilities
- `infra-drift`: Render `infra.repos` into the cluster ConfigMap and exit `1` from `run_drift_all` when no repository is eligible.

## Impact
- `src/devops_cli/k8s/configmap.py`: Renders `infra.repos` from settings without writing repository names to git.
- `src/devops_cli/infra/drift.py`: Exits `1` when no eligible `infra.repos` entry exists.
- `tests/k8s/test_k8s_configmap.py` and `tests/infra/test_infra_drift_all.py`: Unit and CLI regression tests.

## Feasibility
Confirmed in `src/devops_cli/k8s/configmap.py:81,165` and `src/devops_cli/infra/drift.py:268`.

## Existing Tool Considered
Alternatives check verdict `none`; reused `InfraRepoConfig.model_dump` and existing ConfigMap renderer in `devops_cli.k8s.configmap`.
