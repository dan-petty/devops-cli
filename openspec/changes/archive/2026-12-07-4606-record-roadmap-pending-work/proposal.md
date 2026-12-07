# Record the roadmap pending work

## Why

Closes #4606. The row work moves into Argo Workflows, which removes the row queue, so the gauge `devops_cli_roadmap_row_queue_items` stops and no series shows pending work. The Argo Workflows controller keeps a Workflow that waits for a lock or a semaphore slot in the phase `Pending` (ADR 0049), and its gauge `argo_workflows_gauge{phase="Pending"}` counts them. No recorded series holds that number for the dashboard and the start page.

## What Changes

- The group `roadmap-service-recording` of `k8s/devops/monitoring/prometheus-rules-values.yaml` adds the recording rule `devops_cli:roadmap_pending_work:sum` with the expression `sum(argo_workflows_gauge{phase="Pending"})`.
- A promtool case in `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml` gives the phase `Pending` the value 2 and the phase `Running` the value 1, and expects 2.
- `argo_workflows_gauge` and the record name join `SERVED_SERIES` in `tests/prometheus/test_k8s_monitoring_alerting.py`, with one pin test.
- `docs/CLUSTER.md` and `k8s/README.md` name the new rule beside the other recorded series.
- The capability `product-monitoring-content` gains a requirement for the rule, and its recording group requirement names the job selector as the rule of the row work rules only.

## Capabilities

- `product-monitoring-content`: the recording group holds the pending work rule.

## Impact

A recorded series `devops_cli:roadmap_pending_work:sum` exists. The gauge has no namespace or template label, so it counts each Pending Workflow of the controller, also `infra-drift` and `rag-ingest`. The start page widget change in dan-petty/homelab follows the release.

## Feasibility

- The ServiceMonitor `argo-workflows-workflow-controller` exists, and the triage answer on #4606 records a read of the controller `/metrics` that returned `argo_workflows_gauge{phase="Pending"} 0` on 2026-12-04.
- `promtool` is installed, so the unit test runs.

## Existing Tool Considered

Prometheus recording rules with `promtool check rules` and `promtool test rules`, which the repository already runs over the product rule file. The change builds no tool: one rule, one promtool case and one pin test, about 8k tokens and 1 hour.
