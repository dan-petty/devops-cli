# Spec Delta

## ADDED Requirements

### Requirement: Stage input holds the firing state of an alert issue
For an incident issue of an alert, `prepare` SHALL read Alertmanager at `roadmap.incident.alertmanager_url` and the stage input SHALL hold the firing state of the alert as true or false. The alert fires when Alertmanager lists an active, unsilenced and uninhibited alert with label `alertname` equal to the alert of the issue.

#### Scenario: Alertmanager reports the alert as firing
- **WHEN** the stage prepares an alert issue and Alertmanager reports the alert as firing
- **THEN** the stage input holds the firing state as true

#### Scenario: Alertmanager reports the alert as not firing
- **WHEN** the stage prepares an alert issue and Alertmanager reports the alert as not firing
- **THEN** the stage input holds the firing state as false

#### Scenario: A quiet alert with no merged fix still starts the agent
- **WHEN** the stage prepares an alert issue, Alertmanager reports the alert as not firing, and no merged commit since the issue was filed names the alert
- **THEN** the stage input holds the firing state as false and the job starts the agent phase

### Requirement: The stage stops when Alertmanager is unreachable
The stage MUST end the run as `ci_infra`, write no agent input and start no agent when it cannot read the firing state of an alert issue from Alertmanager, including when `roadmap.incident.alertmanager_url` is unset.

#### Scenario: Alertmanager request fails
- **WHEN** the stage prepares an alert issue and `fetch_alertmanager_state` raises `ServiceRequestError`
- **THEN** the stage writes no agent input, starts no agent and ends as `ci_infra`

#### Scenario: Alertmanager URL is unset
- **WHEN** the stage prepares an alert issue and `roadmap.incident.alertmanager_url` is unset
- **THEN** the stage writes no agent input, starts no agent and ends as `ci_infra`

### Requirement: A quiet alert with a merged fix closes the issue
The stage SHALL close an alert issue as completed with a comment when the alert is not firing and a merged commit since the issue was filed names the alert. It SHALL write no agent input, start no agent and open no plan pull request.

#### Scenario: Quiet alert with a merged fix
- **WHEN** the stage prepares an alert issue, the alert is not firing, and the merged-commit lookup finds a commit since the issue was filed that names it
- **THEN** the stage closes the issue and writes no plan

### Requirement: Cause check uses the #10274 and #10056 fixtures
The Cause check test SHALL use the plan of #10283 from pull request #10293 and alert issue bodies in the same form for #10274 and #10056, with the #10283 body already in the test.

#### Scenario: Cause check with #10274 and #10056 fixtures
- **WHEN** the Cause check test runs with the plan of #10293 and alert issue bodies in the same form for #10274 and #10056
- **THEN** the check refuses each plan that has no `Cause:` line
