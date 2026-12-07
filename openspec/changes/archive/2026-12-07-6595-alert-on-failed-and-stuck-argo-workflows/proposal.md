# Alert on failed and stuck Argo Workflows in devops

## Why

Closes #6595. Since #4566 the Argo Workflows controller runs the CronWorkflows of namespace `devops`, and no product alert fires when a run fails or when a Workflow stays Pending. On 2026-12-06 `roadmap-resolve` had 13 failed runs and no success, and all 480 runs of `rag-ingest` in 24 hours failed. Only `RagIngestBehind` fired. `RoadmapResolveNoSuccess` did not, because a run that fails before its job starts adds no sample.

## What Changes

- The group `argo-workflows` of `k8s/devops/monitoring/prometheus-rules-values.yaml` adds two warning alerts. `ArgoWorkflowFailed` fires for each WorkflowTemplate `name` with a run in the phase Failed or Error in the last hour, also the first failure of a template (a series that starts at 1). `ArgoWorkflowPendingTooLong` fires when `sum(argo_workflows_gauge{phase="Pending"}) > 0` for 15 minutes.
- The fixture `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` holds the six cases of the issue, and the group joins `RULE_GROUP_TESTS`. `argo_workflows_workflowtemplate_triggered_total` joins `SERVED_SERIES`.
- `k8s/README.md` lists both alerts with a `Do this` step.
- The capability `argo-workflow-alerts` states the two rules.

## Capabilities

- `argo-workflow-alerts`: failed and Pending Workflow alerts.

## Impact

A person gets a warning for a failed run of any template and for a Workflow that waits for 15 minutes. The controller-down case stays with `TargetDown`. The causes of the failed runs of 2026-12-06 are not in scope. The alerts only make them visible.

## Feasibility

The issue records the controller series and labels (upstream metrics of v4.1.7). The alert cases pass under `promtool test rules`, and `MAX_PROMTOOL_ROUNDS` holds for each case.

## Existing Tool Considered

`adinhodovic/argo-workflows-mixin` (Apache-2.0). Its failure rule reads a ratio over all Workflows of a namespace and does not name the template. Its Pending rule needs more than 5 Pending Workflows, and its rules group by `namespace`, which holds the namespace of the controller on this scrape. So the product writes two rules over the documented series, as the triage answer of 2026-12-06 decided. Cost: about 30k tokens and 1 hour.
