## MODIFIED Requirements

### Requirement: A gateway attempt ends before the deadline of the call
The default of `ai.request_timeout_seconds` SHALL be less than `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS` and the `activeDeadlineSeconds` of `k8s/devops/runner-sizes/base/cronjob-runner.yaml`. The gateway config of the environment tree sets the router timeout, which has to be less than the call deadlines.

#### Scenario: The timeouts nest
- **WHEN** a person runs `kubectl -n llm get configmap -l app.kubernetes.io/name=llm-gateway -o yaml` and `kubectl -n devops get cronjob devops-cli-runner -o yaml` on the cluster
- **THEN** the router timeout and each deployment timeout of the gateway config are less than each default call deadline, and the default of `ai.request_timeout_seconds` is less than the stage margin and the `activeDeadlineSeconds` of the runner CronJob
