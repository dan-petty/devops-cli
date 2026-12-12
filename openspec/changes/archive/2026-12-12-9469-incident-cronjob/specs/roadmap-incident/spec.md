# Spec delta: roadmap-incident

## MODIFIED Requirements

### Requirement: Cluster-wide incident triggers run in one repository

The step `devops roadmap step incident` SHALL evaluate the Alertmanager triggers of the cluster for the first repository of `service.repos`, or for the repository of `--repo`, and SHALL evaluate no repository trigger and no SLO-budget trigger.

#### Scenario: Active CI job-time alert across two repositories

- **WHEN** the test `test_step_files_ci_alert_only_in_first_repo` runs the step with `--confirm` in mode `on` while `service.repos` holds two repositories and Alertmanager serves one unsilenced `CIJobTimeOverBudget` alert
- **THEN** one P0 issue is created in `repos[0]` and no request goes to `repos[1]`

#### Scenario: The step evaluates no repository trigger

- **WHEN** the test `test_step_evaluates_no_repository_trigger` runs the step with `run_incident_job` patched to record its arguments
- **THEN** the call holds `include_repo_triggers=False` and `include_slo_triggers=False`

### Requirement: Cluster manifest enables incident polling and egress
`k8s/devops/configmap.yaml` SHALL set `roadmap.incident.alertmanager_url` to `http://prometheus-alertmanager.monitoring.svc.cluster.local:9093` and `roadmap.incident.mode` to `"on"`. NetworkPolicy `roadmap-incident-egress` SHALL admit egress of the pods of CronJob `roadmap-incident` to Alertmanager in namespace `monitoring` on TCP `9093` only, and the egress policy of the Service SHALL admit no TCP `9093`.

#### Scenario: Cluster configuration validation
- **WHEN** `devops k8s lint k8s/devops` runs, and `kubectl apply --dry-run=server` runs on the CronJob and the NetworkPolicy that `kustomize build k8s/devops` renders
- **THEN** both pass, and the API server accepts both objects

## REMOVED Requirements

### Requirement: The cluster row fails alone
**Reason**: The Service has no row `incident_cluster` after #9469: CronJob `roadmap-incident` runs the cluster triggers (ADR 0069).
**Migration**: See the added requirement "A failed Alertmanager read fails the incident step".

### Requirement: The cluster row runs in the first repository only
**Reason**: The Service has no row `incident_cluster` after #9469: CronJob `roadmap-incident` runs the cluster triggers (ADR 0069).
**Migration**: See the modified requirement "Cluster-wide incident triggers run in one repository".

### Requirement: The cluster row evaluates no repository trigger
**Reason**: The Service has no row `incident_cluster` after #9469: CronJob `roadmap-incident` runs the cluster triggers (ADR 0069).
**Migration**: See the scenario "The step evaluates no repository trigger" of the modified requirement "Cluster-wide incident triggers run in one repository".

## ADDED Requirements

### Requirement: A CronJob runs the incident step

CronJob `roadmap-incident` SHALL run `devops roadmap step incident --confirm` every 10 minutes, one run at a time, with a Job deadline under 10 minutes.

#### Scenario: The rendered CronJob
- **WHEN** `kubectl apply --dry-run=server` runs on the CronJob that `kustomize build k8s/devops` renders
- **THEN** the API server accepts it

### Requirement: The incident step reads no shared state

The step `devops roadmap step incident` SHALL read no key of `valkey-roadmap` and SHALL install no shared request window, so a missing sentinel, a store that is down or a Service that crash-loops cannot stop it.

#### Scenario: The store holds no sentinel

- **WHEN** the test `test_step_opens_the_issue_while_the_store_has_no_sentinel` runs the step with `--confirm` in mode `on` while a critical alert fires and the tier of the roadmap state is a Valkey that holds no `roadmap:v1:sentinel`
- **THEN** the step exits 0, opens the incident issue, sends no command to the store and leaves no request gate

#### Scenario: A run with no signal

- **WHEN** the test `test_step_with_no_signal_sends_no_github_request` runs the step while Alertmanager serves no alert
- **THEN** the step sends the two Alertmanager reads and no GitHub request

### Requirement: The incident step writes only in mode on with confirm

The step SHALL write only when `roadmap.incident.mode` is `on` and `--confirm` is given. Without `--confirm` it SHALL plan, mode `off` SHALL send no request, and `--dry-run` SHALL send no request.

#### Scenario: Mode on without confirm

- **WHEN** the test `test_step_without_confirm_writes_nothing` runs the step in mode `on` with no `--confirm` while a critical alert fires
- **THEN** the step prints the signal and sends no write to GitHub

#### Scenario: Dry run

- **WHEN** the test `test_step_dry_run_sends_no_request` runs the step with `--dry-run`
- **THEN** the step prints the planned requests and sends no request

### Requirement: A failed Alertmanager read fails the incident step

The step SHALL print one error line and exit 1 when the Alertmanager read fails, so the Job of the CronJob ends `Failed`. Each Alertmanager read SHALL wait at most `CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS` for an answer, so a read with no answer fails the step before `activeDeadlineSeconds` of the Job stops the pod.

#### Scenario: Alertmanager refuses the connection

- **WHEN** the test `test_step_exits_1_when_alertmanager_refuses` runs the step while the Alertmanager read raises `httpx2.ConnectError`
- **THEN** the step exits 1 and opens no issue

#### Scenario: Alertmanager sends no answer

- **WHEN** the test `test_step_exits_1_when_alertmanager_does_not_answer` runs the step with a short read bound against a loopback listener that takes the connection and sends no answer
- **THEN** the step prints one error line that names the timeout and exits 1

### Requirement: The incident commander is the assignee of a new incident issue

`raise_incident_alarm` SHALL send the login of `roadmap.incident.commander` as the only entry of `assignees` when it opens an incident issue and GitHub can assign that login in the repository, and SHALL send no `assignees` when the setting is empty. A repeat comment SHALL assign nobody and SHALL send no assignee check.

#### Scenario: A new incident issue with a commander

- **WHEN** the test `test_new_incident_issue_assigns_the_commander` runs `run_incident_job` in mode `on` with `commander` set while a trigger fires, and the assignee check answers 204
- **THEN** the issue POST holds `assignees` with the one login of the commander, and the repeat run sends no assignee check

#### Scenario: No commander

- **WHEN** the test `test_incident_issue_without_commander_sends_no_assignees` runs `run_incident_job` in mode `on` with no `commander`
- **THEN** the issue POST holds no key `assignees`

### Requirement: The incident issue opens when GitHub cannot assign the commander

GitHub refuses a new issue with HTTP 422 when it cannot assign a login of `assignees`. Thus, before the issue POST, `raise_incident_alarm` SHALL read `GET /repos/{repo}/assignees/{login}` ("Check if a user can be assigned") for each login. On a 404 it SHALL open the issue without that login and log a warning that names the login and the repository.

#### Scenario: GitHub cannot assign the commander

- **WHEN** the test `test_incident_issue_opens_when_github_cannot_assign_the_commander` runs `run_incident_job` in mode `on` with `commander` set while a trigger fires, and the assignee check answers 404
- **THEN** the issue opens, its POST holds no key `assignees`, and one warning names the login and the repository
