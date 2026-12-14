## MODIFIED Requirements

### Requirement: The probe sends one dry-run create for each Job kind
The Service SHALL send one dry-run create (`dry_run="All"`) for each unit kind `stage`, `implement`, `fix-checks`, `fix-conflict`, `docs-audit`, `infra-plan` and `infra-apply`. The `stage` kind SHALL send a dry-run Workflow create built by `stage_workflow`, and the six runner kinds SHALL send dry-run Job creates from CronJob `devops-cli-runner`. Each body SHALL match its real submit except `metadata.name`, making no Workflow, Job, pod, or claim.

#### Scenario: The body of a probe
- **WHEN** the probe runs for each kind with the inputs that the real submit of the kind uses
- **THEN** the API receives 7 dry-run creates (1 stage Workflow and 6 runner Jobs), and the body of each one equals the body of the real submit of its kind except `metadata.name`

#### Scenario: A pause of the Service poll
- **WHEN** a Service poll pause is active and the probe runs
- **THEN** the probe sends its 7 creates and the gauge of each row is 0

### Requirement: The probe runs at the start, outside the round hold
The Service SHALL start the probe before any worker and run it every hour, ignoring the round hold. A round SHALL read CronJob `devops-cli-runner` once for the six runner kinds and send 7 dry-run creates (1 stage Workflow and 6 runner Jobs) with no stage CronJob read. Any round error SHALL log at ERROR without stopping the Service or the hourly task.

#### Scenario: The round hold fails closed
- **WHEN** the Service starts its rows and the read of the round hold fails
- **THEN** the probe still sends its 7 creates

#### Scenario: One kind fails and the others go on
- **WHEN** the request of one kind fails for a reason that is no refusal, such as a missing runner CronJob or an HTTP 500
- **THEN** the probe logs the failure at ERROR with the row and the repository, sends the other kinds, and then raises one error that names the failed kinds

#### Scenario: A CronJob has no deadline
- **WHEN** the runner CronJob has no pod template or fails validation
- **THEN** the probe fails the runner kinds with an error, sends the stage Workflow probe, and runs again in one hour

#### Scenario: An unexpected error
- **WHEN** a round raises an error that is no `DevOpsCLIError`
- **THEN** the Service logs it at ERROR with its trace and runs the next round after one hour

#### Scenario: The hourly run
- **WHEN** one hour passes after a probe
- **THEN** the probe sends its 7 creates again
