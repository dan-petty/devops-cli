## MODIFIED Requirements

### Requirement: Review Job deadline stays below the container-waiting alert window
The review Job SHALL set `spec.activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, greater than 0 and at most 3300 seconds, so the Job controller ends the Job before the 3600-second `KubeContainerWaiting` window.

#### Scenario: A review Job spec has a deadline below 3600 seconds
- **WHEN** a test builds the review Job with `review_unit` and `runner_job` from `k8s/devops/runner-sizes/base/cronjob-runner.yaml`
- **THEN** the Job spec sets `activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, which is greater than 0 and at most 3300
