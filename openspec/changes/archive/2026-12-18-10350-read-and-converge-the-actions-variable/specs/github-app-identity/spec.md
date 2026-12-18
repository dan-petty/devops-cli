## ADDED Requirements

### Requirement: The read token set holds Variables read
`CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` SHALL hold `"actions_variables": "read"`, so the tokens that ask for the read set, the sets that spread it such as `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, and the `devops-settings-reader` App token ask for GitHub repository permission Variables read.

#### Scenario: The read and drift token sets hold the Variables permission
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`
- **THEN** both hold `"actions_variables": "read"`

## MODIFIED Requirements

### Requirement: The drift check asks for its own permissions
When `service.github_app.drift_check` is true, each token request of the App SHALL ask for `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only: `administration` and `contents` with the level `write`, and each other permission of the set with `read`. The setting SHALL have the variable `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK`, and ConfigMap `devops-cli-config` SHALL NOT carry it. A plan with this token SHALL send GET requests only.

#### Scenario: The token request of the drift check
- **WHEN** the process acts as App 1001 on installation 42, the variable `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK` is `true`, and the process mints a token
- **THEN** the body of `POST /app/installations/42/access_tokens` is `{"permissions": {"actions": "read", "actions_variables": "read", "administration": "write", "checks": "read", "contents": "write", "environments": "read", "issues": "read", "metadata": "read", "pull_requests": "read", "secrets": "read"}}`

#### Scenario: The drift check with a write token sends only GET requests
- **WHEN** `devops repos onboard --all --plan` runs as the App with `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK` set to `true` over a repository off its baseline
- **THEN** the command exits 1, the token request asks for `administration: write` and `contents: write`, and each other request is a GET

#### Scenario: The ConfigMap leaves out the drift setting
- **WHEN** the active config sets `service.repos`, the IDs and the slug of the App and `service.github_app.drift_check`, and the ConfigMap is rendered
- **THEN** its `service.github_app` holds no `drift_check`

### Requirement: The onboard round of the Service asks for its own permissions
As the App, each token request inside `run_onboard_for_repo` SHALL ask for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: each permission of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, and `issues`, `pull_requests` and `workflows` with the level `write`. A token request after the round SHALL ask for the set of the Service again.

#### Scenario: The token requests of one round and of the request after it
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs `run_onboard_for_repo` as App 1001 on installation 42 over the onboard fakes, and then asks for a token outside the round
- **THEN** the fake GitHub receives 2 token requests: the first asks for `actions`, `actions_variables`, `checks`, `environments`, `metadata` and `secrets` read and `administration`, `contents`, `issues`, `pull_requests` and `workflows` write, and the second asks for the set of the Service
