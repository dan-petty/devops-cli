## ADDED Requirements

### Requirement: Storage object labels are allowlisted without mountpoint
The incident job SHALL include `persistentvolumeclaim` and `resource` in `ALLOWED_ALERT_LABELS` as warning object labels, SHALL leave the warning class key unchanged, and MUST omit `mountpoint` while `sanitize_public_text` leaves device paths unchanged.

#### Scenario: Storage labels keep claim and resource and drop mountpoint
- **WHEN** a test calls `allowlisted_alert_labels` with `alertname`, `namespace`, `persistentvolumeclaim`, `resource`, and `mountpoint`
- **THEN** the result holds `alertname`, `namespace`, `persistentvolumeclaim`, and `resource`, and no `mountpoint`.

#### Scenario: Two claims under one namespace share one ticket
- **WHEN** a test runs `run_incident_job` with an open storage warning ticket naming `claim-a` and active alerts for `claim-a` and `claim-b`
- **THEN** the job writes one comment naming `claim-b` under the same class key.
