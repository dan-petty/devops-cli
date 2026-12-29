## MODIFIED Requirements

### Requirement: The incident step asks for the incident permissions
`run_incident_step` SHALL mint its GitHub App tokens in the phase scope of
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` around `run_incident_job`, after its mode `off`
return, so a run asks for the incident set in place of the roadmap jobs' set and the metrics set.

#### Scenario: A run in mode on with confirm asks for the incident set
- **WHEN** a process that acts as the App runs `run_incident_step` for `example-org/app` in mode
  `on` with `confirm=True` and a GitHub fake that records each token request
- **THEN** the fake records at least one `POST /app/installations/42/access_tokens`, and each body
  asks for exactly `actions: read`, `contents: write`, `issues: write` and `metadata: read`

## REMOVED Requirements

### Requirement: The incident constant holds the three permissions
**Reason**: The constant holds a fourth permission, `actions: read`, and the requirement name states the count of its keys.
**Migration**: None. The requirement "The incident constant holds the four permissions" replaces it and states the four keys of the constant.

## ADDED Requirements

### Requirement: The incident constant holds the four permissions
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` SHALL hold `contents: write`, `issues: write`, `metadata: read` and `actions: read`, with a comment that names the call of each permission. The set SHALL hold `actions: read` for the failed job read and the job log read of the incident step, which GitHub answers with HTTP 403 in a private repository for a token with no Actions permission.

#### Scenario: The constant holds the four permissions
- **WHEN** a test in `tests/github/test_incident_token_permissions.py` reads
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`
- **THEN** the mapping is exactly `{"actions": "read", "contents": "write", "issues": "write", "metadata": "read"}`

### Requirement: The cluster document names the fourth incident permission
The identity item of the `roadmap-incident` CronJob in `docs/CLUSTER.md` SHALL list `contents: write`, `issues: write`, `metadata: read` and `actions: read` for `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, and no other permission.

#### Scenario: The identity item lists the four permissions
- **WHEN** `git grep -n -F 'CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS' -- docs/CLUSTER.md` runs
- **THEN** the identity item lists `contents: write`, `issues: write`, `metadata: read` and `actions: read` and no other permission

### Requirement: ADR 0059 records actions read for the incident set
The `Status History` of ADR 0059 SHALL hold a dated line, at the end of the section after the 2026-12-25 line, that names `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and `actions: read` for the failed job and log reads, because the body of the record is fixed by `body-hash`.

#### Scenario: The status history line names actions read
- **WHEN** `uv run pytest tests/invariants/test_adr_records.py -q` runs, and `git grep -n -F 'actions: read' docs/adr/0059-github-app-token-sets-and-write-guards.md` runs
- **THEN** the test passes and `git grep` prints the new dated line of the `Status History` that names `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and `actions: read`
