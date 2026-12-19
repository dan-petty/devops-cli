# Tasks

## 1. Gate the Pending alert on no Running Workflow

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [ ] 1.1 Write the failing promtool cases first in `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`. Update the comment at the head of the file. Replace the case that has a Running series and expects the alert with these cases: (a) six Pending Workflows and one Running Workflow for 20 minutes give no `ArgoWorkflowPendingTooLong` alert; (b) one Pending Workflow and no Running Workflow for 15 minutes give the alert with severity `warning` and a `description` annotation that names the no-Running condition; (c) one Pending Workflow and no Running Workflow for 14 minutes give no alert; (d) keep the case where the Pending count falls to 0 within 15 minutes. On the base the rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:840` reads only Pending, so case (a) fails because an alert fires while a Workflow runs.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` (fails before 1.2, passes after)
- [ ] 1.2 Change the expression of `ArgoWorkflowPendingTooLong` in group `argo-workflows` of `k8s/devops/monitoring/prometheus-rules-values.yaml` to `sum(argo_workflows_gauge{phase="Pending"}) > 0 unless sum(argo_workflows_gauge{phase="Running"}) > 0`. Keep `for: 15m`, `severity: warning` and the summary. Change the `description` annotation to state that no Workflow was in the phase `Running`, before the existing list step. Update the comment above the group to state the no-Running condition. Do not change the recording rule `devops_cli:roadmap_pending_work:sum` or another alert group.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_no_promtool_case_evaluates_more_rounds_than_the_budget`

## 2. Document the no-Running condition

Kind: documents. Reads: `k8s/README.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`. Changes: `k8s/README.md`.

- [ ] 2.1 Update the `ArgoWorkflowPendingTooLong` row of the Alerting table in `k8s/README.md:330` so its `Fires when` cell states that at least one Workflow stayed in the phase Pending for 15 minutes while no Workflow was in the phase Running. Write the prose in ASD-STE100. Do not change another row.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_every_active_product_alert_has_a_row_in_the_alerting_table`
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_each_row_of_the_alerting_table_renders_every_cell`
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10645-warning-alert-argoworkflowpendingtoolong/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run the targeted tests, the repository lint target, and the strict OpenSpec validation.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`
  - Verification: `$ make lint`
  - Verification: `$ uv run devops openspec validate 10645-warning-alert-argoworkflowpendingtoolong --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10645-warning-alert-argoworkflowpendingtoolong` after every task is ticked and the checks pass.
- Pending an agent: after the merge and the next Argo CD sync of the Prometheus Application, run `uv run devops prometheus rules list` and `kubectl get configmaps -A --field-selector metadata.name=prometheus-server -o yaml | grep -c 'argo_workflows_gauge{phase="Running"}'`, and post both results in one comment on #10645. The check passes when the group `argo-workflows` lists `ArgoWorkflowPendingTooLong` with health `ok` and the count is 1 or more, which shows the live rule reads the Running phase.
