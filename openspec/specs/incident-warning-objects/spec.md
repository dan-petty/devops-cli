# incident-warning-objects Specification

## Purpose

The incident job comments on an open warning ticket for each new alert object.

## Requirements

### Requirement: The job_name label is allowlisted
The incident job SHALL include the `job_name` label in the allowlisted alert labels, so a `KubeJobFailed` alert names its Job.

#### Scenario: A KubeJobFailed alert names its Job
- **WHEN** a test calls `allowlisted_alert_labels` with the labels `alertname`, `job_name` and `pod`
- **THEN** the result holds `alertname` and `job_name` and no `pod`.

### Requirement: Comment for a new warning object
The incident job SHALL write one event comment on an open warning ticket for each active object that the ticket body does not name.

#### Scenario: A second object under one class key
- **WHEN** a test runs `run_incident_job` with an open ticket that names Job A and active alerts for Jobs A and B, two times
- **THEN** the first run writes one comment that names Job B, and the second run writes no comment.

### Requirement: No comment for a new episode of a known object
The incident job SHALL write no comment when an object that an earlier comment names starts a new episode.

#### Scenario: Job B fires again
- **WHEN** a test runs the job with an alert for Job B, then with an alert for Job B with a later `startsAt`
- **THEN** the job writes one comment in total.

### Requirement: Storage object labels are allowlisted without mountpoint
The incident job SHALL include `persistentvolumeclaim` and `resource` in `ALLOWED_ALERT_LABELS` as warning object labels, SHALL leave the warning class key unchanged, and MUST omit `mountpoint` while `sanitize_public_text` leaves device paths unchanged.

#### Scenario: Storage labels keep claim and resource and drop mountpoint
- **WHEN** a test calls `allowlisted_alert_labels` with `alertname`, `namespace`, `persistentvolumeclaim`, `resource`, and `mountpoint`
- **THEN** the result holds `alertname`, `namespace`, `persistentvolumeclaim`, and `resource`, and no `mountpoint`.

#### Scenario: Two claims under one namespace share one ticket
- **WHEN** a test runs `run_incident_job` with an open storage warning ticket naming `claim-a` and active alerts for `claim-a` and `claim-b`
- **THEN** the job writes one comment naming `claim-b` under the same class key.
