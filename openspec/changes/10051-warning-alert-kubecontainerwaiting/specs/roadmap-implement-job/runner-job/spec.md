# Spec Delta

## ADDED Requirements

### Requirement: The pods of an ended implement Workflow are deleted after a delay
WorkflowTemplate `roadmap-implement` SHALL set `podGC.strategy` to `OnWorkflowCompletion` and `podGC.deleteDelayDuration` to `10m`, so that the pods of a Workflow in any end phase, a `Failed` Workflow included, are deleted 10 minutes after the end. A pod of a Failed Workflow that never started a container SHALL NOT keep the alert `KubeContainerWaiting` firing after that delay.

#### Scenario: Manifest accepted by the validators
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** both checks pass for `k8s/devops/workflowtemplate-roadmap-implement.yaml` with the `podGC` fields above

#### Scenario: A Failed Workflow leaves no pod
- **WHEN** the command `kubectl -n devops get pods -l app.kubernetes.io/component=roadmap-implement --field-selector=status.phase=Failed --no-headers` runs on the live cluster 15 minutes or more after a managed implement Workflow ended `Failed`
- **THEN** it prints no pod of that Workflow, and the query `ALERTS{alertname="KubeContainerWaiting",namespace="devops"}` has no series for it
