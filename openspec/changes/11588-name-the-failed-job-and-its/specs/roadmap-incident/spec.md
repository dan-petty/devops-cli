## ADDED Requirements

### Requirement: A failed required check lists each failed check run and its failed step
The incident signal of a failed required check SHALL list each failed check run of the same head commit with its failed step. A gate check run SHALL list the failed child job and its failed step.

#### Scenario: Gate check with one failed child job
- **WHEN** the GitHub API fake holds a required check `CI gate` with conclusion `failure` on the head commit of `main`, and a failed job `K8s / Validate` with failed step `Run kubeconform`
- **THEN** `evaluate_required_check_triggers` returns a signal whose `details` names `K8s / Validate` and the failed step `Run kubeconform`

### Requirement: Failed job log lines are bounded, sanitized and fenced
The incident signal SHALL hold at most 10 error lines from the log of each failed job, after `sanitize_public_text`, and SHALL place the lines of a job in a fenced code block. A line that names an error or a failure SHALL be an error line.

#### Scenario: Sanitized and capped log lines
- **WHEN** the log of a failed job holds 25 error lines and one line holds a secret value that `sanitize_public_text` masks
- **THEN** `details` holds at most 10 error lines in a fenced code block, and the masked text stands in place of the secret value

### Requirement: A missing job log leaves the incident in place
When GitHub gives no job log, the incident job SHALL still evaluate the required check and return its signal. The signal SHALL hold one line that says that the log is not available.

#### Scenario: GitHub answers 410 for the job log
- **WHEN** the GitHub API fake answers the job-log request with status 410
- **THEN** `evaluate_required_check_triggers` returns the signal, no error escapes, and `details` holds a line that says that the log is not available

### Requirement: The filed incident body holds the failed job and its error lines
The incident body that the job files SHALL hold each failed child job name, its failed step and its error lines.

#### Scenario: Incident body test with a gate job and one failed child job
- **WHEN** the test `test_gate_required_check_incident_body_names_failed_child_job_and_step` runs `run_incident_job` on the GitHub API fake with a required gate check and one failed child job
- **THEN** the created issue body holds the child job name, its failed step and its error lines
