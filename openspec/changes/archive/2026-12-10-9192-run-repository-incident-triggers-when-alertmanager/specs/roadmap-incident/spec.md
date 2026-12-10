# Spec delta: roadmap-incident

## MODIFIED Requirements

### Requirement: Cluster-wide incident triggers run in one repository

The `incident_cluster` row SHALL evaluate the Alertmanager and SLO-budget triggers for the first repository of `service.repos` only.

#### Scenario: Active CI job-time alert across two repositories

- **WHEN** the `incident_cluster` row runs in mode `on` for `repos[0]` of `service.repos` while Alertmanager serves one unsilenced `CIJobTimeOverBudget` alert, and its run for `repos[1]` returns before it reads
- **THEN** one P0 issue is created in `repos[0]` and zero issues are created from Alertmanager or SLO-budget triggers in `repos[1]`

## ADDED Requirements

### Requirement: The incident row reads no Alertmanager state

The `incident` row SHALL call `run_incident_job` with `include_global_triggers=False` in every repository of `service.repos`.

#### Scenario: The incident row runs in each repository

- **WHEN** the test `test_incident_row_sends_no_alertmanager_request` runs the `incident` row for each repository of `service.repos` with `run_incident_job` patched to record its arguments
- **THEN** each call holds `include_global_triggers=False` and the row sends no Alertmanager request

### Requirement: The incident row keeps its repository triggers when Alertmanager refuses the connection

The `incident` row SHALL evaluate the required-check and revert-commit triggers of its repository when the Alertmanager read raises.

#### Scenario: Alertmanager refuses the connection

- **WHEN** the test `test_incident_repo_triggers_survive_alertmanager_connect_error` runs the `incident` row of `service.repos[0]` with `fetch_alertmanager_state` patched to raise `httpx2.ConnectError`
- **THEN** the row calls `evaluate_required_check_triggers` and `evaluate_revert_commit_triggers` and returns a success outcome

### Requirement: The cluster row fails alone

The `incident_cluster` row SHALL raise the error of the Alertmanager read, so that the row fails and no other row does.

#### Scenario: Alertmanager refuses the connection in the cluster row

- **WHEN** the test `test_incident_repo_triggers_survive_alertmanager_connect_error` runs the `incident_cluster` row of `service.repos[0]` with `fetch_alertmanager_state` patched to raise `httpx2.ConnectError`
- **THEN** the row raises `httpx2.ConnectError`, and the `incident` row of the same repository returns a success outcome

### Requirement: The cluster row runs in the first repository only

The `incident_cluster` row SHALL send no request for a repository that is not the first of `service.repos`.

#### Scenario: A repository that is not the first runs the cluster row

- **WHEN** the test `test_incident_cluster_row_sends_no_request_outside_first_repo` runs the `incident_cluster` row for `service.repos[1]`
- **THEN** the adapter returns before it calls `fetch_alertmanager_state`, and the fake HTTP client records no request

### Requirement: The cluster row evaluates no repository trigger

The `incident_cluster` row SHALL call `run_incident_job` with `include_repo_triggers=False`.

#### Scenario: The cluster row runs in the first repository

- **WHEN** the test `test_incident_cluster_row_skips_repo_triggers` runs the `incident_cluster` row for `service.repos[0]` with `run_incident_job` patched to record its arguments
- **THEN** the call holds `include_repo_triggers=False` and the row evaluates no required-check or revert-commit trigger
