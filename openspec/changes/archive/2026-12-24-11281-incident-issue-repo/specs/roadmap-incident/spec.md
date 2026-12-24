## MODIFIED Requirements

### Requirement: Cluster-wide incident triggers run in one repository

The step `devops roadmap step incident` SHALL evaluate the Alertmanager triggers of the cluster for the first repository of `service.repos`, or for the repository of `--repo`, and SHALL evaluate no repository trigger and no SLO-budget trigger. `roadmap.incident.issue_repo` can name another managed repository for the issues of the cluster alerts.

#### Scenario: Active CI job-time alert across two repositories

- **WHEN** the test `test_step_files_ci_alert_only_in_first_repo` runs the step with `--confirm` in mode `on` while `service.repos` holds two repositories and Alertmanager serves one unsilenced `CIJobTimeOverBudget` alert
- **THEN** one P0 issue is created in `repos[0]` and no request goes to `repos[1]`

#### Scenario: The step evaluates no repository trigger

- **WHEN** the test `test_step_evaluates_no_repository_trigger` runs the step with `run_incident_job` patched to record its arguments
- **THEN** the call holds `include_repo_triggers=False` and `include_slo_triggers=False`
