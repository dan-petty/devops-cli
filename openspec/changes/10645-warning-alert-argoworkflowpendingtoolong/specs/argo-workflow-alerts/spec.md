# Spec Delta

## MODIFIED Requirements

### Requirement: A Workflow Pending for 15 minutes warns
`ArgoWorkflowPendingTooLong` SHALL fire with the severity `warning` when `sum(argo_workflows_gauge{phase="Pending"})` is above 0 and no Workflow is in the phase `Running` for 15 minutes, and MUST NOT fire while a Workflow is in the phase `Running`, or when the count falls to 0 within 15 minutes. The alert description SHALL state that no Workflow is in the phase `Running`. No rule of the group SHALL read the label `namespace` or `exported_namespace`.

#### Scenario: Pending for 15 minutes
- **WHEN** the promtool case holds a Pending count of 2 and no Running Workflow for more than 15 minutes
- **THEN** the alert fires

#### Scenario: Queue behind a Running Workflow
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` runs the promtool case with six Pending Workflows and one Running Workflow for 20 minutes
- **THEN** the command exits 0 and the promtool case asserts no `ArgoWorkflowPendingTooLong` alert

#### Scenario: Controller starts no Workflow
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` runs the promtool case with one Pending Workflow and no Running Workflow for 15 minutes
- **THEN** the command exits 0 and the promtool case asserts the `ArgoWorkflowPendingTooLong` alert with severity `warning`

#### Scenario: Stall shorter than the threshold
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` runs the promtool case with one Pending Workflow and no Running Workflow for 14 minutes
- **THEN** the command exits 0 and the promtool case asserts no `ArgoWorkflowPendingTooLong` alert

#### Scenario: Pending that clears
- **WHEN** the Pending count falls to 0 within 15 minutes
- **THEN** the alert does not fire

#### Scenario: Alert annotation names the no-Running condition
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` runs the promtool case with one Pending Workflow and no Running Workflow for 15 minutes
- **THEN** the command exits 0 and the promtool case asserts the `description` annotation names the no-Running condition
