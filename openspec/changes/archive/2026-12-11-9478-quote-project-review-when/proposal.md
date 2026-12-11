# Proposal: #9478

## Why
`k8s/devops/workflowtemplate-project-review.yaml` left `{{workflow.parameters.window}}` unquoted inside the `when` expressions of `run-due` and `run-version`. When `CronWorkflow` `project-review` triggered with default empty `window=""`, Argo substituted an empty string and failed step resolution with `Invalid 'when' expression ' != ''': Cannot transition token types from UNKNOWN [<nil>] to COMPARATOR [!=]`.

## What Changes
- Quote `{{workflow.parameters.window}}` inside both `when` expressions in `k8s/devops/workflowtemplate-project-review.yaml` (`"'{{workflow.parameters.window}}' == ''"` and `"'{{workflow.parameters.window}}' != ''"`).
- Add regression assertions in `tests/roadmap/project_review/test_review_due.py` verifying both `when` expressions stay quoted.

## Capabilities

### Modified Capabilities
- `roadmap-project-review-schedule`: Ensure `WorkflowTemplate` `project-review` quotes `{{workflow.parameters.window}}` in `when` expressions so empty-window cron runs resolve cleanly.

## Impact
- **Cluster Operations**: Unblocks hourly `CronWorkflow` `project-review` runs on Argo Workflows.

## Feasibility
Confirmed live on the cluster (`project-review-1797026820` failed with `Invalid 'when' expression ' != '''`) and verified with `argo-lint`, `kubeconform`, `kube-linter`, and `pytest`.

## Existing Tool Considered
No new tool is needed; this fixes an Argo Workflows expression quoting defect in an existing manifest.
