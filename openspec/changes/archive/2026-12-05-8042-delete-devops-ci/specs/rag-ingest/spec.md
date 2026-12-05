## MODIFIED Requirements

### Requirement: One ingest run at a time
The ingest WorkflowTemplate MUST hold the global `rag-ingest` mutex in the list `spec.synchronization.mutexes`, and MUST NOT set `synchronization.mutex` or `synchronization.semaphore`, which the Argo Workflows controller v4 does not read. The CronWorkflow MUST set `concurrencyPolicy: Forbid`.

#### Scenario: Overlap is impossible
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the check passes, and it prints no finding for WorkflowTemplate `devops/rag-ingest` or CronWorkflow `devops/rag-ingest`

#### Scenario: The render holds the mutexes
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** WorkflowTemplate `rag-ingest` holds `synchronization.mutexes: [{name: rag-ingest}]` and no `synchronization.mutex`, and CronWorkflow `rag-ingest` holds `concurrencyPolicy: Forbid`
