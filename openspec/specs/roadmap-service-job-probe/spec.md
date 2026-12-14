# roadmap-service-job-probe Specification

## Purpose

The roadmap Service sends a dry-run create of each Job kind to the Kubernetes API when it starts its rows and every hour, and sets the gauge of the refused creates, so a refusal of the admission policy shows at once and not at the first real create.

## Requirements

### Requirement: The probe sends one dry-run create for each Job kind
The Service SHALL send one dry-run create (`dry_run="All"`) for each unit kind `stage`, `implement`, `fix-checks`, `fix-conflict`, `docs-audit`, `infra-plan` and `infra-apply`. The `stage` kind SHALL send a dry-run Workflow create built by `stage_workflow`, and the six runner kinds SHALL send dry-run Job creates from CronJob `devops-cli-runner`. Each body SHALL match its real submit except `metadata.name`, making no Workflow, Job, pod, or claim.

#### Scenario: The body of a probe
- **WHEN** the probe runs for each kind with the inputs that the real submit of the kind uses
- **THEN** the API receives 7 dry-run creates (1 stage Workflow and 6 runner Jobs), and the body of each one equals the body of the real submit of its kind except `metadata.name`

#### Scenario: A pause of the Service poll
- **WHEN** a Service poll pause is active and the probe runs
- **THEN** the probe sends its 7 creates and the gauge of each row is 0

### Requirement: A probe does not collide with a real Job or a pause
The name of a probe SHALL keep the prefix of its kind and SHALL be used only by the probe. The probe SHALL NOT call `launch`, because `launch` raises while a Service poll pause is active. A create that gets 409 SHALL count as no refusal.

#### Scenario: The name of a probe
- **WHEN** the probe builds the Job of each kind
- **THEN** the name starts with the prefix of the kind, `devops-cli-stage-` for the stage kind, and no real Job of the Service has it

### Requirement: The gauge shows the last refused create of each row
The Service SHALL set the gauge `devops_cli_service_job_create_refused{row, repo}` to 1 when the API refused the last dry-run create or the last real create of the row with HTTP 403 or 422, and to 0 after a create that the API accepted. A create that gets 409 or no answer SHALL leave the gauge as it was. The Service SHALL log the message of the API server at ERROR with the row and the repository.

#### Scenario: The API refuses the stage probe
- **WHEN** the API answers the dry-run create of the stage kind with 403
- **THEN** the gauge of the row `stage` is 1, the gauge of each other row is 0, and the log has one ERROR line with the message, the row and the repository

#### Scenario: A real create that the API refuses
- **WHEN** a real create of a Job of a row gets 403, and then a real create gets 409
- **THEN** the gauge of the row is 1 after the 403 and still 1 after the 409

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
