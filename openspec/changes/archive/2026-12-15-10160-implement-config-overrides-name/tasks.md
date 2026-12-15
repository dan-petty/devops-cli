# Tasks

## 1. Behavior

- [x] 1.1 Add failing contract test assertion for projected ConfigMaps `devops-cli-config` and `devops-cli-config-overrides`
  - Verification: `uv run pytest tests/k8s/test_k8s_cluster_job.py -k test_workflowtemplate_roadmap_implement_manifest_contract`
- [x] 1.2 Fix `devops-cli-overrides` -> `devops-cli-config-overrides` in `k8s/devops/workflowtemplate-roadmap-implement.yaml`
  - Verification: `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
