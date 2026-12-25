# Spec Delta

## REMOVED Requirements

### Requirement: Schedule follows the poll interval
**Reason**: The requirement named `service.poll_interval_seconds`, which has no reader and which #11313 removes. The CronWorkflow states its schedule in the checked-in manifest `k8s/devops/cronworkflow-rag-ingest.yaml`.
**Migration**: None: the manifest already holds `schedules: ["*/3 * * * *"]`, and the added requirement states the schedule itself.

## ADDED Requirements

### Requirement: The rag-ingest CronWorkflow holds the three-minute schedule
The CronWorkflow `rag-ingest` MUST hold the cron expression `*/3 * * * *` in the list `spec.schedules`, and MUST NOT set `spec.schedule`, which the Argo Workflows controller v4 refuses with `SpecError`.

#### Scenario: The rendered CronWorkflow holds the schedule
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** CronWorkflow `rag-ingest` holds `schedules: ["*/3 * * * *"]` and no `schedule`

#### Scenario: A Workflow of the CronWorkflow succeeds
- **WHEN** a person runs `kubectl -n devops get workflow -l workflows.argoproj.io/cron-workflow=rag-ingest -o jsonpath='{.items[*].status.phase}'` after Argo CD syncs Application `devops` and one Workflow of `cronwf/rag-ingest` ends
- **THEN** the command prints `Succeeded`
