## ADDED Requirements

### Requirement: Review Job deadline stays below the container-waiting alert window
The review Job SHALL set `spec.activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, greater than 0 and at most 3300 seconds, so the Job controller ends the Job before the 3600-second `KubeContainerWaiting` window.

#### Scenario: A review Job spec has a deadline below 3600 seconds
- **WHEN** a test builds the review Job with `review_unit` and `runner_job` from `k8s/devops/cronjob-runner.yaml`
- **THEN** the Job spec sets `activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, which is greater than 0 and at most 3300

### Requirement: Review Job keeps a positive completion TTL
The review Job SHALL keep the positive `ttlSecondsAfterFinished` of CronJob `devops-cli-runner` so Kubernetes deletes the Job and its pod after it ends.

#### Scenario: A built review Job keeps the template completion TTL
- **WHEN** a test builds the review Job with `review_unit` and `runner_job` from a CronJob template that sets `ttlSecondsAfterFinished: 86400`
- **THEN** the Job spec sets `ttlSecondsAfterFinished` to 86400

#### Scenario: The runner CronJob keeps its completion TTL
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "devops-cli-runner") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 86400)'` runs
- **THEN** the command exits 0 and prints the CronJob
