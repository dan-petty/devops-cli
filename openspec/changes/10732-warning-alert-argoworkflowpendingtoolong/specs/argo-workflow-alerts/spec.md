## RENAMED Requirements

- FROM: `### Requirement: A Workflow Pending for 15 minutes warns`
- TO: `### Requirement: A Workflow Pending for 30 minutes warns`

## MODIFIED Requirements

### Requirement: A Workflow Pending for 30 minutes warns
`ArgoWorkflowPendingTooLong` SHALL fire with the severity `warning` when `sum(argo_workflows_gauge{phase="Pending"})` is above 0 for 30 minutes, and MUST NOT fire when the count stays above 0 for 15 minutes only or falls to 0 within 30 minutes. Its `summary` and `description` SHALL name 30 minutes. No rule of the group SHALL read the label `namespace` or `exported_namespace`.

#### Scenario: Pending for 30 minutes
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case `A Pending count above 0 for 30 minutes fires ArgoWorkflowPendingTooLong`
- **THEN** `ArgoWorkflowPendingTooLong` fires with `severity="warning"` at `eval_time: 45m` with a summary and a description that name 30 minutes, and does not fire at `eval_time: 25m`

#### Scenario: Pending for 15 minutes
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case `A Pending count above 0 for 15 minutes does not fire ArgoWorkflowPendingTooLong`
- **THEN** `ArgoWorkflowPendingTooLong` does not fire at `eval_time: 16m` or at `eval_time: 45m`

#### Scenario: Pending that clears
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case `A Pending count that falls to 0 within 30 minutes does not fire ArgoWorkflowPendingTooLong`
- **THEN** `ArgoWorkflowPendingTooLong` does not fire

#### Scenario: The live rule states 30 minutes
- **WHEN** `kubectl -n monitoring get prometheusrule -o yaml` runs after the release that deploys the rule
- **THEN** the `ArgoWorkflowPendingTooLong` rule has a `for` of 30 minutes and annotations that name 30 minutes
