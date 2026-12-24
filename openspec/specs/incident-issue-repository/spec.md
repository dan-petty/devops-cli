# incident-issue-repository Specification

## Purpose

The setting `roadmap.incident.issue_repo` names the repository of the issues of cluster alerts.

## Requirements

### Requirement: A setting names the repository of the cluster alert issues
With `roadmap.incident.issue_repo` set, the step SHALL search, open, comment on, assign and close the issues of the classes `critical_alert`, `slo_burn` and `warning_alert` in that repository. The issue of a `CIJobTimeOverBudget` alert and the releases of the timeline SHALL stay in the first repository of `service.repos`. Unset, the step SHALL send no request to another managed repository. `--repo` SHALL go before the setting.

#### Scenario: A new cluster alert
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py -k "opens_its_issue or without_the_setting or repo_option"` runs the step while a warning alert fires
- **THEN** one issue opens in `issue_repo`, and in the first repository when the setting is unset or `--repo` names it

#### Scenario: A CI job-time alert
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py -k ci_job_time` runs the step while a `CIJobTimeOverBudget` alert fires
- **THEN** the issue opens in the first repository

### Requirement: The Service manages the repository of the alert issues
The step SHALL exit 1 with an error that names `roadmap.incident.issue_repo` and `service.repos`, and SHALL send no request, when `service.repos` does not hold the value. The settings SHALL refuse a value that is not `owner/name`.

#### Scenario: A repository that the Service does not manage
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py -k refuses` runs the step with such a value
- **THEN** the step sends no request and exits 1

### Requirement: An open issue in the first repository gets no second issue
When `issue_repo` holds no open issue of a class and the first repository holds one, the step SHALL use the issue of the first repository and SHALL open none.

#### Scenario: Issues from before the setting
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py -k first_repository` runs the step while two alerts have open issues in the first repository
- **THEN** each comment goes to the open issue, and no issue opens

### Requirement: The quiet close reads the two repositories
The step SHALL close the issue of a quiet alert in `issue_repo` and in the first repository. An open pull request of each of the two repositories that closes the issue SHALL keep it open.

#### Scenario: A quiet alert and an open fix
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py -k "quiet_alert or open_pull_request"` runs the step while no alert fires
- **THEN** each issue closes, except an issue that an open pull request closes
