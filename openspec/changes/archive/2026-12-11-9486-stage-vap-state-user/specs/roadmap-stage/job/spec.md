# Delta for roadmap-stage/job

## ADDED Requirements

### Requirement: The stage rule admits the roadmap state user of the template
The stage rule of the policy `roadmap-service-jobs` SHALL admit the plain env `DEVOPS_CLI_ROADMAP_STATE_USER` of a stage Job only with the value `sweep` and only on the containers `prepare` and `publish`, the value and the containers of CronJob `roadmap-stage`. It SHALL refuse the name with another value or on `agent`.

#### Scenario: The stage Job of the template sets the user sweep
- **WHEN** the Service creates the stage Job that `build_job` makes from CronJob `roadmap-stage`, with `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` on `prepare` and `publish`, and Argo CD has synced the policy
- **THEN** the policy admits the Job: `kubectl -n devops get jobs -l app.kubernetes.io/component=roadmap-stage -o name` lists it, and the Service log has no line "A stage Job sets only"

#### Scenario: Another user or another container
- **WHEN** a stage Job of the Service sets `DEVOPS_CLI_ROADMAP_STATE_USER` to a value other than `sweep`, or sets it on `agent`
- **THEN** `kubectl --as=system:serviceaccount:devops:roadmap-service create --dry-run=server -f <job>` of that Job gives the message of the stage rule, and the API server makes no Job
