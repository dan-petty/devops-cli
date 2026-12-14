## MODIFIED Requirements

### Requirement: The start check covers each set that the Service App mints
`SERVICE_PERMISSION_SETS` SHALL hold `ROW_TOKEN_PERMISSIONS` and each permission set that the Service App mints for the Service and for the cluster jobs, with the read set of the resolve pod, the pages-health set and the incident set. `check_installation_grant()` SHALL compare the union of these sets with the grant of each installation. The tuple SHALL NOT hold `CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS`, because the Renovate App mints that set.

#### Scenario: The read set of the resolve pod is in the check
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `SERVICE_PERMISSION_SETS`
- **THEN** the tuple holds 10 mappings: `ROW_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, in that order

## ADDED Requirements

### Requirement: The incident step asks for the incident permissions
`run_incident_step` SHALL mint its GitHub App tokens in the phase scope of
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` around `run_incident_job`, after its mode `off`
return, so a run asks for the incident set in place of the roadmap jobs' set and the metrics set.

#### Scenario: A run in mode on with confirm asks for the incident set
- **WHEN** a process that acts as the App runs `run_incident_step` for `example-org/app` in mode
  `on` with `confirm=True` and a GitHub fake that records each token request
- **THEN** each `POST /app/installations/42/access_tokens` body asks for exactly `contents: write`,
  `issues: write` and `metadata: read`

### Requirement: The incident constant holds the three permissions
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` SHALL hold `contents: write`, `issues: write` and
`metadata: read`, with a comment that names the call of each permission.

#### Scenario: The constant holds the three permissions
- **WHEN** a test in `tests/github/test_incident_token_permissions.py` reads
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`
- **THEN** the mapping is exactly `{"contents": "write", "issues": "write", "metadata": "read"}`

### Requirement: The incident set keeps the labels and the commander of the issue POST
The incident set SHALL hold `contents: write`, because GitHub drops the labels and the assignee of
a new issue with no error when the caller has no push access, and a token with `contents: read` has
no push access. `raise_incident_alarm` SHALL keep the incident labels and the commander login in
the issue POST.

#### Scenario: The issue POST holds the labels and the commander
- **WHEN** the test `test_new_incident_issue_assigns_the_commander` runs `run_incident_job` in mode
  `on` with `commander` set while a trigger fires
- **THEN** the issue POST holds the incident labels and `assignees` with the one login of the
  commander

### Requirement: ADR 0059 records the incident set
The `Status History` of ADR 0059 SHALL hold a new dated line after the 2026-12-12 line that names
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and the reason for `contents: write`, because the
body of the record is fixed by `body-hash`. The invariant test SHALL name the constant.

#### Scenario: The ADR record test names the incident set
- **WHEN** `uv run pytest
  tests/invariants/test_adr_records.py::test_adr_0059_keeps_all_token_sets_guards_and_restated_rules`
  runs
- **THEN** the test passes and asserts that the text of ADR 0059 holds
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`
