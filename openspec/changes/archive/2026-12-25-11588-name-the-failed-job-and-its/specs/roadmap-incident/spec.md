## ADDED Requirements

### Requirement: A failed required check lists each failed check and its failed step
The body of a new incident of a failed required check SHALL list each failed check of the same head commit with the failed steps of its GitHub Actions job. The checks that no rule requires SHALL come first, because a required check that joins other jobs names no cause. A check with no job of GitHub Actions SHALL keep its entry.

#### Scenario: Gate check with one failed child job
- **WHEN** a required check `CI gate` failed on the head commit of `main`, and the job `K8s / Validate` with the failed step `Run kubeconform` failed on the same commit
- **THEN** the body lists `K8s / Validate` with the step `Run kubeconform`, and then `CI gate` with its failed step

### Requirement: Failed job log lines are bounded, sanitized and fenced
The body of a new incident SHALL hold the last 10 error lines of the log of each failed job, for the first 5 jobs. A failed step has these error lines: each line that names an error or a failure, the last output line, and the line of GitHub for the failure. A line of the script of the step SHALL be no error line. Each line SHALL go through `sanitize_public_text` and SHALL then have at most 500 characters. The lines of a job SHALL stand in a fence that no line of the log can close.

#### Scenario: Sanitized and capped log lines
- **WHEN** the log of a failed job holds 26 error lines, and one of the last lines holds a secret value that `sanitize_public_text` masks
- **THEN** the body holds the last 10 error lines in a fenced code block, and the masked text stands in place of the secret value

#### Scenario: Cause with no word for an error
- **WHEN** the last output line of a failed step is `✗ 1 manifest does not resolve`, and a step before it, which passed, wrote `the last download failed`
- **THEN** the body holds the line of the failed step, and not the line of the step that passed

#### Scenario: More than five failed jobs
- **WHEN** 7 jobs failed on the head commit
- **THEN** the body lists each of the 7 jobs with its failed step, and the incident job reads the log of 5 jobs

### Requirement: A missing job log leaves the incident in place
When GitHub gives no job or no job log, or when the log names no error, the incident job SHALL still file the incident. The entry of the job SHALL give the reason.

#### Scenario: GitHub gives no log
- **WHEN** GitHub refuses the read of the log of a failed job
- **THEN** the incident job files the incident, no error escapes, and the entry of the job says that the log is not available

### Requirement: Only a new incident reads the failed jobs
The incident job SHALL read the failed jobs and their logs only for the body of a new issue. A run that finds the incident open SHALL send no such request. When more than one required check failed on the commit, the run SHALL read each log one time.

#### Scenario: The incident is open
- **WHEN** the check is still red and the incident of its class is open
- **THEN** the run reads no job and no log

#### Scenario: Two required checks failed on one commit
- **WHEN** two required checks failed on the head commit, and the run opens one incident for each
- **THEN** the body of each incident holds the same evidence, and the run reads each log one time
