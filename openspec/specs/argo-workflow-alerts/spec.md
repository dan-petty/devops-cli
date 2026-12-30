# argo-workflow-alerts Specification

## Purpose

The product alerts over the Workflows that the Argo Workflows controller runs in devops: a warning for a failed run of a WorkflowTemplate and a warning for Workflows that stay Pending while no Workflow takes a lock, so a run that fails before its job starts is no longer silent.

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

### Requirement: The alerts are in the Alerting table
`k8s/README.md` SHALL list both alerts in its Alerting table, each with a `Do this` step.

#### Scenario: The table is complete
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the check of the Alerting table reports no missing row

### Requirement: Pending Workflows with no lock take warn
`ArgoWorkflowPendingTooLong` SHALL fire with the severity `warning` when `sum(argo_workflows_gauge{phase="Pending"})` is above 0 and `sum(increase(argo_workflows_locks_taken_total[30m]))` is not above 0, for 15 minutes. It MUST NOT fire while Workflows take locks, and MUST NOT fire when the Pending count falls to 0 within 15 minutes. No rule of the group SHALL read the label `namespace` or `exported_namespace`.

#### Scenario: Lock takes stop
- **WHEN** the promtool case holds a Pending count of 2 and a taken counter that stops rising
- **THEN** the alert fires 45 minutes after the last take, and not before

#### Scenario: A queue that moves
- **WHEN** the promtool case holds a Pending count of 11 for 2 hours and a taken counter that rises each minute
- **THEN** the alert does not fire

#### Scenario: No lock series
- **WHEN** the promtool case holds a Pending count of 1 for more than 15 minutes and no taken series
- **THEN** the alert fires

#### Scenario: Pending that clears
- **WHEN** the Pending count falls to 0 within 15 minutes
- **THEN** the alert does not fire

### Requirement: The failed run alert names the query of a row error
The description of `ArgoWorkflowFailed` SHALL hold the Loki query of the error of a failed row of `roadmap-sweep` or `roadmap-metrics`, because the pod log does not hold it. The rule expression, `for` duration and severity SHALL stay unchanged.

#### Scenario: A failed run
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of a failed template
- **THEN** the description of the alert holds the query
