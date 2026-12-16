# Spec Delta

## ADDED Requirements

### Requirement: The pods of an ended implement Workflow are deleted after a delay
WorkflowTemplate `roadmap-implement` SHALL set `podGC.strategy` to `OnWorkflowCompletion` and `podGC.deleteDelayDuration` to `30m`, so that the pods of a Workflow in any end phase, a `Failed` Workflow included, are deleted 30 minutes after the end. The delay SHALL stay above the worst reader gap of 902 s: the report of the `implement` row (571 s) plus the read of the `recover` row (331 s).

#### Scenario: Manifest holds the strategy and the delay
- **WHEN** the command `uv run devops kustomize build k8s/devops 2>/dev/null | yq -e 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement" and .spec.podGC.strategy == "OnWorkflowCompletion" and .spec.podGC.deleteDelayDuration == "30m") | .metadata.name'` runs on this checkout
- **THEN** it prints `roadmap-implement` and exits 0, and on a checkout with `podGC.strategy: OnWorkflowSuccess` it prints `Error: no matches found` and exits 1

#### Scenario: Manifest accepted by the validators
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** both checks pass for `k8s/devops/workflowtemplate-roadmap-implement.yaml` with the `podGC` fields above

#### Scenario: A Failed Workflow leaves no pod
- **WHEN** the live check of the Workflow follow-up runs on a managed implement Workflow that was made after the Argo CD sync of the `podGC` change and ended `Failed` 35 minutes or more ago
- **THEN** the command `kubectl -n devops get pods -l workflows.argoproj.io/workflow=<name> --no-headers` prints no pod, and the query `ALERTS{alertname="KubeContainerWaiting",namespace="devops"}` has no series for it
