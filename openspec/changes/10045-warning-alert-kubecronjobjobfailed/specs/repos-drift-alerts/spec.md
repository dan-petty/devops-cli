# Spec Delta

## ADDED Requirements

### Requirement: A finished Job of the drift check expires after one hour
CronJob `repos-drift` in `k8s/devops/` SHALL set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600`. It SHALL keep `failedJobsHistoryLimit` unset, so the CronJob keeps one failed Job until a later failed Job replaces it or the Job TTL controller deletes it.

#### Scenario: Rendered CronJob sets the Job TTL
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "repos-drift") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 3600)'` runs
- **THEN** the command prints the CronJob and exits 0, and it exits 1 when the value is not `3600`

#### Scenario: Rendered CronJob keeps the history limit unset
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "repos-drift") | select(.spec | has("failedJobsHistoryLimit") | not)'` runs
- **THEN** the command prints the CronJob and exits 0, and it exits 1 when `failedJobsHistoryLimit` is set

#### Scenario: Schema check accepts the manifest
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the command exits 0 (a regression guard: it also exits 0 before the change)

#### Scenario: Lint check accepts the manifest
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0 (a regression guard: it also exits 0 before the change)
