# Spec Delta

## ADDED Requirements

### Requirement: A finished reconciliation Job expires after one hour
CronJob `openrouter-reconcile` in `k8s/devops/` SHALL set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600`, so the Job TTL controller deletes a finished Job one hour after it ends.

#### Scenario: Rendered CronJob sets the Job TTL
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 3600)'` runs
- **THEN** the command prints the CronJob and exits 0, and it exits 1 when the value is not `3600`

#### Scenario: Schema check accepts the manifest
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** kubeconform exits 0 and reports success for the rendered product base (a regression guard: it also exits 0 before the change)

#### Scenario: Lint check accepts the manifest
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** kube-linter exits 0 and reports no failure for `k8s/devops/cronjob-openrouter-reconcile.yaml` (a regression guard: it also exits 0 before the change)

### Requirement: CronJob keeps the failed Job history limit unset
CronJob `openrouter-reconcile` MUST keep `failedJobsHistoryLimit` unset, so the CronJob default of one failed Job applies and a later failed Job can replace the failed Job.

#### Scenario: Rendered CronJob keeps the history limit unset
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | select(.spec | has("failedJobsHistoryLimit") | not)'` runs
- **THEN** the command prints the CronJob and exits 0, and it exits 1 when `failedJobsHistoryLimit` is set
