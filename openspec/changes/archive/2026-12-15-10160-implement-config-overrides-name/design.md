# Design

## Decisions
- Fix the ConfigMap name in `k8s/devops/workflowtemplate-roadmap-implement.yaml` from `devops-cli-overrides` to `devops-cli-config-overrides` so it matches `k8s/devops/configmap.yaml` and all other `k8s/devops/` WorkflowTemplates and CronJobs.
- Add an assertion in `test_workflowtemplate_roadmap_implement_manifest_contract` verifying both projected ConfigMap names (`devops-cli-config`, `devops-cli-config-overrides`).

## Rejected alternatives
- Creating a duplicate `devops-cli-overrides` ConfigMap in the cluster: rejected because `devops-cli-config-overrides` is the canonical layered override ConfigMap across the entire stack.
