## MODIFIED Requirements

### Requirement: Each installation token asks only for the roadmap jobs' permissions
Unless `drift_check` or a phase scope overrides it, `POST /app/installations/<installation_id>/access_tokens` SHALL request `CONST_GITHUB_APP_TOKEN_PERMISSIONS` (`issues`, `pull_requests`, `contents`, `workflows` write; `checks`, `actions`, `metadata` read), plus `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` (`administration: read`) when `token_repository` is empty.

#### Scenario: The token request names the roadmap jobs' permissions
- **WHEN** the process acts as App 1001 on installation 42, `service.github_app.token_repository` is empty, and the process mints a token outside a phase scope
- **THEN** the body of `POST /app/installations/42/access_tokens` is `{"permissions": {"issues": "write", "pull_requests": "write", "contents": "write", "checks": "read", "actions": "read", "metadata": "read", "workflows": "write", "administration": "read"}}`

#### Scenario: The token request of a runner Job
- **WHEN** the process acts as App 1001 on installation 42, `service.github_app.token_repository` holds `example-org/app`, and the process mints a token outside a phase scope
- **THEN** the body of `POST /app/installations/42/access_tokens` is `{"permissions": {"issues": "write", "pull_requests": "write", "contents": "write", "checks": "read", "actions": "read", "metadata": "read", "workflows": "write"}, "repositories": ["app"]}`, with no `administration`

### Requirement: The log names the minted token's permissions only
After GitHub gives a token, the process SHALL log the names of the permissions in GitHub's reply, sorted, without their levels and without the token. It SHALL use the token when the reply grants more permissions than the request asks for.

#### Scenario: GitHub's reply grants one more permission
- **WHEN** GitHub's reply gives the token `ghs_first` with the permissions of the request and `pages: write`
- **THEN** the token is `ghs_first`, and one log record ends with `actions, administration, checks, contents, issues, metadata, pages, pull_requests, workflows` and holds no `ghs_first`, `write` or `read`

### Requirement: A refused permission names each permission that the token asks for
When GitHub answers the exchange with HTTP 422, the `GitHubUnauthenticatedError` SHALL name each permission that the token of this process asks for, with its level, because GitHub's reply does not say which permission the installation does not grant.

#### Scenario: The installation does not grant a permission that the token asks for
- **WHEN** `service.github_app.token_repository` is empty and GitHub answers the exchange with HTTP 422 and "The permissions requested are not granted to this installation."
- **THEN** the token lookup raises `GitHubUnauthenticatedError` whose message holds `devops-roadmap[bot]`, `HTTP 422` and `actions (read), administration (read), checks (read), contents (write), issues (write), metadata (read), pull_requests (write), workflows (write)`

#### Scenario: The installation does not include the repository of a runner Job
- **WHEN** `service.github_app.token_repository` holds `example-org/app` and GitHub answers the exchange with HTTP 422
- **THEN** the message names the repository `example-org/app` and each permission of the token, and holds no `administration`
