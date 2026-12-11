# roadmap-incident Specification

## Purpose

How `devops_cli.roadmap.incident` evaluates Alertmanager v2 alerts and SRE triggers to file and deduplicate P0 incident issues with safe allowlisted public text.

## Requirements

### Requirement: CI job-time alert files one P0 issue
The incident job SHALL file one P0 issue for a firing `CIJobTimeOverBudget` alert from Alertmanager API v2, using labels `type/bug`, `scope/ci`, `status/new`, and `priority/p0-critical`, and a title starting with `fix(ci):` containing the job name.

#### Scenario: First firing alert
- **WHEN** `run_incident_job` receives an active `CIJobTimeOverBudget` alert with labels `ci_workflow`, `ci_job`, and `ci_branch` and annotations `mean_seconds` and `limit_seconds` when no open issue holds its key
- **THEN** GitHub issue creation is called once with a `fix(ci):` title holding `ci_job` and labels `type/bug`, `scope/ci`, `status/new`, and `priority/p0-critical`

### Requirement: One issue for each CI job-time key
The incident job MUST keep one open issue for each `(ci_workflow, ci_job, ci_branch)` key of a `CIJobTimeOverBudget` alert and post one comment on repeats, as an EVENT whose only fact is the class key. The comment SHALL hold no summary and no run time, because the body of the issue holds the summary.

#### Scenario: Repeated firing alert
- **WHEN** `run_incident_job` sees a repeating `CIJobTimeOverBudget` alert while an open issue already holds its marker
- **THEN** GitHub comment creation is called once and issue creation is called zero times

#### Scenario: An alarm that stays active for three runs
- **WHEN** `run_incident_job` runs three times, 11 minutes apart, while the alarm stays active
- **THEN** the issue is opened once, one comment is posted, and the text of that comment holds neither the summary of the issue body nor a run time

### Requirement: One alert files one issue
The incident job MUST file no second issue for a `CIJobTimeOverBudget` alert that also satisfies `critical_alert`.

#### Scenario: Critical severity on the CI alert
- **WHEN** `run_incident_job` receives a firing `CIJobTimeOverBudget` alert with `severity` `critical` older than `critical_alert_minutes`
- **THEN** GitHub issue creation is called once

### Requirement: Silenced alert files no issue
The incident job MUST file no issue and post no comment when a `CIJobTimeOverBudget` alert matches an active Alertmanager silence.

#### Scenario: Silenced alert
- **WHEN** `run_incident_job` receives a `CIJobTimeOverBudget` alert matched by an active silence
- **THEN** issue creation and comment creation are each called zero times

### Requirement: Allowed alert labels
`ALLOWED_ALERT_LABELS` SHALL include `ci_workflow`, `ci_job`, and `ci_branch`, and public incident bodies SHALL omit alert labels outside `ALLOWED_ALERT_LABELS`.

#### Scenario: Public text
- **WHEN** `run_incident_job` files an issue for a `CIJobTimeOverBudget` alert with `ci_workflow`, `ci_job`, `ci_branch`, and an extra unlisted label
- **THEN** the issue body includes `ci_workflow`, `ci_job`, and `ci_branch`, excludes the extra label, and the title holds the job name

### Requirement: Cluster-wide incident triggers run in one repository

The `incident_cluster` row SHALL evaluate the Alertmanager and SLO-budget triggers for the first repository of `service.repos` only.

#### Scenario: Active CI job-time alert across two repositories

- **WHEN** the `incident_cluster` row runs in mode `on` for `repos[0]` of `service.repos` while Alertmanager serves one unsilenced `CIJobTimeOverBudget` alert, and its run for `repos[1]` returns before it reads
- **THEN** one P0 issue is created in `repos[0]` and zero issues are created from Alertmanager or SLO-budget triggers in `repos[1]`

### Requirement: Cluster manifest enables incident polling and egress
`k8s/devops/configmap.yaml` SHALL set `roadmap.incident.alertmanager_url` to `http://prometheus-alertmanager.monitoring.svc.cluster.local:9093` and `roadmap.incident.mode` to `"on"`, and `k8s/devops/roadmap-service/networkpolicy-egress.yaml` SHALL admit TCP `9093` egress to Alertmanager in namespace `monitoring`.

#### Scenario: Cluster configuration validation
- **WHEN** `devops k8s lint k8s/devops` and `tests/k8s/test_k8s_configmap.py` run against the manifests
- **THEN** both pass with `roadmap.incident.mode` set to `"on"` and egress limited to TCP `9093` of namespace `monitoring`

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

### Requirement: Incident row clones and feeds repository SLO budgets
The `incident` row MUST set `needs_clone=True`, and `_run_incident_adapter` SHALL pass 28-day `slo_budget_states` (`slo`, `budget_used_percent`, `events`) read from the clone into `run_incident_job` with `include_global_triggers=False` and `include_slo_triggers=True`.

#### Scenario: Spent repository SLO budget triggers incident signal
- **WHEN** `_run_incident_adapter` runs with a clone path while `read_slo_budgets` returns a spent SLO (`web/requests-availability`, `budget_used_percent=100.0`, `events=100`)
- **THEN** `run_incident_job` receives `slo_budget_states` with `slo`, `budget_used_percent`, and `events`, and `evaluate_slo_budget_triggers` emits signal `slo_budget`
