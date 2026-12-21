## REMOVED Requirements

### Requirement: A Workflow Pending for 15 minutes warns
**Reason**: A queue on a mutex or a semaphore keeps the Pending count above 0 while it moves, so the Pending count alone fires on normal queues (#10732).
**Migration**: The requirement "Pending Workflows with no lock take warn" replaces it.

## ADDED Requirements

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
