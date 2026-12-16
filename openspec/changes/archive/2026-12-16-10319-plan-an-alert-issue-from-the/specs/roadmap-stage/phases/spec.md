# Spec Delta

## ADDED Requirements

### Requirement: Stage input holds the firing state of an alert issue
For an incident issue of an alert, `prepare` SHALL read Alertmanager at `roadmap.incident.alertmanager_url` and the stage input SHALL hold the firing state of the alert as true or false. The alert fires when Alertmanager lists an alert with label `alertname` equal to the alert of the issue, a silenced or inhibited alert included.

#### Scenario: Alertmanager reports the alert as firing
- **WHEN** the stage prepares an alert issue and Alertmanager reports the alert as firing
- **THEN** the stage input holds the firing state as true

#### Scenario: Alertmanager reports the alert as not firing
- **WHEN** the stage prepares an alert issue and Alertmanager reports the alert as not firing
- **THEN** the stage input holds the firing state as false

#### Scenario: A silenced or inhibited alert fires
- **WHEN** the stage prepares an alert issue and the alert is silenced or inhibited in Alertmanager
- **THEN** the stage input holds the firing state as true and the issue stays open

#### Scenario: A quiet alert with no merged fix still starts the agent
- **WHEN** the stage prepares an alert issue, Alertmanager reports the alert as not firing, and no merged `fix` commit since the issue was filed names the alert
- **THEN** the stage input holds the firing state as false and the job starts the agent phase

### Requirement: The stage stops when Alertmanager is unreachable
The stage MUST end the run as `ci_infra`, write no agent input and start no agent when it cannot read the firing state of an alert issue from Alertmanager, including when `roadmap.incident.alertmanager_url` is unset.

#### Scenario: Alertmanager request fails
- **WHEN** the stage prepares an alert issue and the request fails, the reply is not JSON, or the list holds no alert of the issue and no `Watchdog`
- **THEN** the stage writes no agent input, starts no agent and ends as `ci_infra`

#### Scenario: Alertmanager URL is unset
- **WHEN** the stage prepares an alert issue and `roadmap.incident.alertmanager_url` is unset
- **THEN** the stage writes no agent input, starts no agent and ends as `ci_infra`

### Requirement: A quiet alert with a merged fix closes the issue
The stage SHALL close an alert issue as completed with a comment when the alert is not firing and a merged commit of the Conventional Commit type `fix` since the issue was filed names the alert as a whole word. It SHALL write no agent input, start no agent and open no plan pull request.

#### Scenario: Quiet alert with a merged fix
- **WHEN** the stage prepares an alert issue, the alert is not firing, and the merged-commit lookup finds a `fix` commit since the issue was filed that names it
- **THEN** the stage closes the issue and writes no plan

#### Scenario: An issue that a person reopened or that quotes an incident
- **WHEN** the alert is not firing and a `fix` commit names it, and a person reopened the issue, or its body does not start as the incident job writes it
- **THEN** the issue stays open and the job starts the agent phase

#### Scenario: A plan or a document that names the alert
- **WHEN** the alert is not firing, and only a `docs` commit, or a commit that names a longer alert name, holds the text
- **THEN** the issue stays open and the job starts the agent phase

### Requirement: Cause check uses the #10274 and #10056 fixtures
The Cause check test SHALL use the plan of #10283 from pull request #10293 and alert issue bodies in the same form for #10274 and #10056, with the #10283 body already in the test.

#### Scenario: Cause check with #10274 and #10056 fixtures
- **WHEN** the Cause check test runs with the plan of #10293 and alert issue bodies in the same form for #10274 and #10056
- **THEN** the check refuses each plan that has no `Cause:` line

## MODIFIED Requirements

### Requirement: The task of an alert issue names the merged changes of the alert
For an incident issue of an alert, `prepare` SHALL read the filing time of the issue and each commit of the staged commit since that time whose message names the alert as a whole word, and the task of the agent SHALL hold them. The task SHALL say whether Alertmanager reported the alert as firing when the run started. A failed read SHALL fail the item with the class `ci_infra`.

#### Scenario: A merged fix names the alert
- **WHEN** `prepare` runs for an issue of alert `GitHubSettingsDriftFailed`, and one commit since the filing time names that alert
- **THEN** the task holds the subject of that commit and no subject of a commit that does not name the alert

#### Scenario: The task states the firing state
- **WHEN** `prepare` runs for an alert issue
- **THEN** the task says that Alertmanager reported the alert as firing, or as not firing

#### Scenario: The read of the filing time fails
- **WHEN** GitHub refuses the read of the issue
- **THEN** the item records the class `ci_infra` and the agent phase writes no output

#### Scenario: Another issue
- **WHEN** `prepare` runs for an issue with no incident marker
- **THEN** the task names no alert and `prepare` does not read the issue again
