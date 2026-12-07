# argo-workflow-alerts Specification

## Purpose

The product alerts over the Workflows that the Argo Workflows controller runs in devops: a warning for a failed run of a WorkflowTemplate and a warning for a Workflow that stays Pending for 15 minutes, so a run that fails before its job starts is no longer silent.

## Requirements

### Requirement: A failed run of a WorkflowTemplate warns
`ArgoWorkflowFailed` SHALL fire with the severity `warning` and no wait for each WorkflowTemplate `name` that has a run in the phase Failed or Error in the last hour, and SHALL fire for the first failure of a template, whose series starts at 1. It MUST NOT fire for a template with only Succeeded runs, or for a failure older than one hour.

#### Scenario: A rising Failed counter
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with a Failed series of the template `example` that increases in the last hour
- **THEN** the alert fires with `name="example"`

#### Scenario: The first failure
- **WHEN** the case holds a Failed series that first appears with the value 1
- **THEN** the alert fires for that template

#### Scenario: Quiet cases
- **WHEN** the case holds a template with only Succeeded runs, or a Failed series of the value 1 for 3 hours
- **THEN** the alert does not fire

### Requirement: A Workflow Pending for 15 minutes warns
`ArgoWorkflowPendingTooLong` SHALL fire with the severity `warning` when `sum(argo_workflows_gauge{phase="Pending"})` is above 0 for 15 minutes, and MUST NOT fire when the count falls to 0 within 15 minutes. No rule of the group SHALL read the label `namespace` or `exported_namespace`.

#### Scenario: Pending for 15 minutes
- **WHEN** the promtool case holds a Pending count of 2 for more than 15 minutes
- **THEN** the alert fires

#### Scenario: Pending that clears
- **WHEN** the Pending count falls to 0 within 15 minutes
- **THEN** the alert does not fire

### Requirement: The alerts are in the Alerting table
`k8s/README.md` SHALL list both alerts in its Alerting table, each with a `Do this` step.

#### Scenario: The table is complete
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the check of the Alerting table reports no missing row
