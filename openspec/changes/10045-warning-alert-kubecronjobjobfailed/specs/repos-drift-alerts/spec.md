# Spec Delta

## ADDED Requirements

### Requirement: A finished Job of the drift check expires after one hour
CronJob `repos-drift` in `k8s/devops/` SHALL set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600`. It SHALL keep `failedJobsHistoryLimit` unset, so the CronJob keeps one failed Job until a later failed Job replaces it or the Job TTL controller deletes it.

#### Scenario: Rendered CronJob sets the Job TTL
- **WHEN** `uv run devops kustomize build k8s/devops` runs
- **THEN** the output includes CronJob `repos-drift` with `spec.jobTemplate.spec.ttlSecondsAfterFinished` equal to `3600`

#### Scenario: Schema check accepts the manifest
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the command exits 0

#### Scenario: Lint check accepts the manifest
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0
