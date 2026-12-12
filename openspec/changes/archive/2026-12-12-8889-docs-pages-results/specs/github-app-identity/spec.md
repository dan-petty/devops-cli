## MODIFIED Requirements

### Requirement: The start check covers each set that the Service App mints
`SERVICE_PERMISSION_SETS` SHALL hold `ROW_TOKEN_PERMISSIONS` and each permission set that the Service App mints for the Service and for the cluster jobs. These sets include the read set of the `roadmap-resolve` init container and the set of the pages-health step. `check_installation_grant()` SHALL compare the union of these sets with the grant of each installation. The tuple SHALL NOT hold `CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS`, because the Renovate App mints that set.

#### Scenario: The read set of the resolve pod is in the check
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `SERVICE_PERMISSION_SETS`
- **THEN** the tuple holds 9 mappings: `ROW_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`, in that order

## ADDED Requirements

### Requirement: The pages-health step asks for its own permissions
A run of the pages-health step SHALL mint its tokens in the phase scope of `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`: `actions`, `contents`, `metadata`, `pages` and `pull_requests` read, and `issues` write. GitHub answers `GET /repos/{owner}/{repo}/pages` of a private repository with HTTP 403 for a token with no Pages permission, so the set SHALL hold `pages: read`. The intake duplicate check reads the files of a merged pull request, so the set SHALL hold `pull_requests: read`.

#### Scenario: A private repository with no Pages site
- **WHEN** a process that acts as the App runs the pages-health step in mode `plan` for `example-org/app`, and a GitHub fake answers `GET /repos/example-org/app/pages` with HTTP 404 for a token that asks for `pages` and with HTTP 403 for any other token
- **THEN** the mint asks for exactly `actions: read`, `contents: read`, `issues: write`, `metadata: read`, `pages: read` and `pull_requests: read`, and the run ends with `pages-health: example-org/app has no GitHub Pages site`
