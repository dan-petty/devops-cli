# github-app-identity Specification

## Purpose
How a devops-cli process acts as the roadmap's GitHub App: when it acts as the App, how it mints and renews the App's installation token, which login and ledger it uses, and how the roadmap Service, its webhook consumer, the cluster ConfigMap and the cluster Secret carry the App.

## Requirements

### Requirement: The private key in the environment makes the process act as the App
A process holding `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` SHALL act as the App in `service.github_app`, selecting the installation ID from `installation_ids` by case-insensitive repository owner login (or sole configured entry when unscoped), and SHALL raise `ConfigurationError` without HTTP requests when settings, owner, or scope are missing. Without that key, the process SHALL use gh's login.

#### Scenario: A workstation holds the App's settings but not its key in the environment
- **WHEN** `service.github_app` names App 1001, `installation_ids` maps `example-org` to 42 and slug `devops-roadmap`, the environment holds no `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and the session's login is read
- **THEN** the session sends `GET /user` and sends no request to `/app/installations/42/access_tokens`

#### Scenario: The key is in the environment and an App setting is not set
- **WHEN** the environment holds the key, `service.github_app` sets only the slug, and the process asks for its token
- **THEN** it raises `ConfigurationError` whose message names `service.github_app.app_id` and `service.github_app.installation_ids`

#### Scenario: An owner missing from installation_ids is refused before any HTTP request
- **WHEN** the process is scoped to `stranger/repo` and `service.github_app.installation_ids` maps only `org-one` to 42
- **THEN** token lookup raises `ConfigurationError` naming `stranger` and `service.github_app.installation_ids` and sends zero GitHub HTTP requests

### Requirement: The App mints an installation token and renews it before it expires
A process that acts as the App SHALL sign a JWT whose issuer is the App ID with the private key, and SHALL exchange it at `POST /app/installations/<installation_id>/access_tokens` for an installation token. It SHALL keep the token until less than `DEFAULT_GITHUB_APP_TOKEN_RENEW_SECONDS` are left before GitHub's `expires_at`, and SHALL then mint a new one on the next call. Each gh child and each git child SHALL get the current token.

#### Scenario: A token near its expiry is renewed for the next gh child
- **WHEN** the first exchange gives `ghs_first`, which expires in 5 minutes, the second gives `ghs_second`, which expires in one hour, and three gh children start one after another
- **THEN** the children get `ghs_first`, `ghs_second` and `ghs_second`, GitHub receives two exchanges, and the first exchange carries a bearer JWT whose `iss` is `1001`

### Requirement: A failed exchange names the App and the reason
A refused exchange, or a key that cannot sign a JWT, SHALL raise `GitHubUnauthenticatedError` that names the App's bot login and the reason. For a refused exchange with HTTP 401, the reason SHALL include GitHub's message from the response body and SHALL NOT include `gh auth login` or `GH_TOKEN`. The error SHALL never hold the key.

#### Scenario: GitHub refuses the exchange
- **WHEN** GitHub answers the exchange with HTTP 401 and body `{"message": "A JSON web token could not be decoded"}`
- **THEN** the token lookup raises `GitHubUnauthenticatedError` whose message holds `devops-roadmap[bot]`, `POST /app/installations/42/access_tokens`, `401`, `A JSON web token could not be decoded`, and `Check the App ID, the installation ID and the private key in DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and does not hold `gh auth login` or `GH_TOKEN`

#### Scenario: The key is no RSA key
- **WHEN** the environment holds `not-a-pem-key` as the key
- **THEN** the token lookup raises `GitHubUnauthenticatedError` that says the key is not an RSA private key in PEM form, does not quote the key, and sends no request

### Requirement: The App's identity is its installation and its bot login
A process that acts as the App SHALL use `<slug>[bot]` as its login with no request. The quota ledger and the GitHub session SHALL be keyed by the installation, so a new installation token keeps the same ledger and the same session, and the session SHALL send each request with the current token.

#### Scenario: The login is read
- **WHEN** a process that acts as App `devops-roadmap` reads its session's login
- **THEN** the login is `devops-roadmap[bot]` and the process sends no request

#### Scenario: Two tokens of one installation read through one session
- **WHEN** the session sends two GETs, and the token is renewed between them
- **THEN** the GETs carry `token ghs_first` and `token ghs_second`, the session is the same object, and one ledger holds the quota that the second answer reports

### Requirement: The job clone commits as the identity's account
The job clone SHALL set `user.name` to the session's login and `user.email` to `<id>+<login>@users.noreply.github.com`, where `GET /users/<login>` gives the ID.

#### Scenario: The App's bot commits
- **WHEN** GitHub answers `GET /users/devops-roadmap%5Bbot%5D` with ID 7, and the session's commit email is read
- **THEN** the email is `7+devops-roadmap[bot]@users.noreply.github.com`

#### Scenario: A person's login commits
- **WHEN** `GET /user` gives `test-bot`, `GET /users/test-bot` gives ID 4242, and the job clone is checked out
- **THEN** the clone's `user.name` is `test-bot` and its `user.email` is `4242+test-bot@users.noreply.github.com`

### Requirement: The roadmap's webhook consumer refuses the App bot's own writes
The roadmap's webhook consumer SHALL refuse a delivery whose sender's login is the App's bot login, compared without case, and the router SHALL answer it with HTTP 200 and status `ignored_own_write`. A delivery from another sender SHALL start a round.

#### Scenario: The bot's event comes back as a webhook
- **WHEN** a signed `issues` delivery arrives whose sender is `BOT-ACCOUNT[bot]` and the App's slug is `bot-account`
- **THEN** the answer is HTTP 200 with `{"status": "ignored_own_write"}` and neither lane runs a round

#### Scenario: A person's event arrives
- **WHEN** a signed `issues` delivery arrives whose sender is `human-user`
- **THEN** the answer is HTTP 202

### Requirement: The Service starts only as the App
`devops serve --service` SHALL exit with status 1 and name each App setting that is not set (including any `service.repos` owner absent from `service.github_app.installation_ids`), SHALL verify installation permissions for every owner in `service.github_app.installation_ids` at startup, and SHALL exit with status 1 and name `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and the bot login when the environment does not hold the key.

#### Scenario: The App's settings are not set
- **WHEN** `devops serve --service` runs with `service.repos` set and no App setting
- **THEN** it exits with status 1, and the output names `service.github_app.app_id`, `service.github_app.installation_ids` and `service.github_app.slug`

#### Scenario: The key is not in the environment
- **WHEN** `devops serve --service` runs with the App's settings and no key in the environment
- **THEN** it exits with status 1, and the output names `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and `devops-roadmap[bot]`

#### Scenario: A startup grant check verifies every configured owner installation
- **WHEN** `service.github_app.installation_ids` maps `org-one` to 42 and `org-two` to 99 and installation 99 lacks a required permission
- **THEN** `check_installation_grant()` reads `/app/installations/42` and `/app/installations/99` and raises `ConfigurationError` naming `/app/installations/99`

### Requirement: The cluster Secret and the ConfigMap carry the App
Secret `devops/devops-cli` SHALL hold `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` from keyring `service_github_app_private_key` and SHALL hold no `GH_TOKEN`. `devops k8s push-secrets` SHALL run no gh command. ConfigMap `devops-cli-config` SHALL hold `service.github_app` with the App ID, the `installation_ids` owner map (covering every owner in `service.repos`) and the slug, and a deploy SHALL refuse to render it when one of them is not set, naming each.

#### Scenario: The dry run of the devops Secret
- **WHEN** `devops k8s push-secrets --only devops/devops-cli --dry-run` lists its requests
- **THEN** it lists the keyring read `devops-cli/service_github_app_private_key` and the entry `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` as `<base64 of keyring service_github_app_private_key>`, with no `GH_TOKEN`, no gh request and no value

#### Scenario: A push of the devops stack
- **WHEN** the keyring holds the App's key and `devops k8s push-secrets --stack devops` runs
- **THEN** the live Secret holds the key under `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and no gh child runs

#### Scenario: The ConfigMap without the App's IDs
- **WHEN** the active config sets `service.repos` and only `service.github_app.slug`, and the ConfigMap is rendered
- **THEN** the render raises `KubernetesContextError` naming `service.github_app.app_id` and `service.github_app.installation_ids`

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

### Requirement: A delivery of the App bot's own write counts as self
The router SHALL count a delivery that the roadmap consumer refuses as the App bot's own write in `devops_cli_service_webhook_deliveries_total` with the outcome `self`, apart from the other ignored deliveries, and SHALL still answer it with HTTP 200 and status `ignored_own_write`.

#### Scenario: The bot's write and a repeated delivery
- **WHEN** a signed `issues` delivery arrives twice with one delivery id, and another arrives whose sender is the App's bot
- **THEN** the counter has one `issues` delivery with the outcome `ignored` and one with the outcome `self`

### Requirement: A Job's installation token names one repository
When the setting `service.github_app.token_repository` holds `owner/name`, the installation token request outside a repository scope SHALL send `repositories` with the one entry `name` besides the permissions. With the setting empty, the request SHALL send no `repositories`. The setting SHALL have the variable `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, and a value that is not `owner/name` SHALL be refused.

#### Scenario: A runner Job
- **WHEN** the setting holds `example/project` and the process mints a token
- **THEN** the request body is `{"permissions": {...}, "repositories": ["project"]}`

#### Scenario: The Service
- **WHEN** the setting is empty and the process mints a token
- **THEN** the request body holds `permissions` and no `repositories`

#### Scenario: A bad value
- **WHEN** the setting holds `project`
- **THEN** the settings refuse it

### Requirement: A timed-out gh auth token lookup is tried again

The process SHALL run `gh auth token` up to `DEFAULT_GH_AUTH_TOKEN_ATTEMPTS` times when an attempt
times out, with the same `DEFAULT_GH_AUTH_TOKEN_TIMEOUT_SECONDS` limit for each attempt. It SHALL
NOT retry an `OSError` or an exit status other than zero. It SHALL keep a token that a retry finds
for the session.

#### Scenario: The first attempt times out and the second answers

- **WHEN** the first `gh auth token` call raises `subprocess.TimeoutExpired` and the second returns
  a token
- **THEN** the lookup returns that token and `run_subprocess` is called exactly twice

#### Scenario: Every attempt times out

- **WHEN** each attempt of `gh auth token` raises `subprocess.TimeoutExpired`
- **THEN** the lookup returns the unauthenticated message, `run_subprocess` is called
  `DEFAULT_GH_AUTH_TOKEN_ATTEMPTS` times, and the message names the time limit

#### Scenario: gh is not on PATH

- **WHEN** the first `gh auth token` call raises `OSError`
- **THEN** the lookup returns the not-found message and `run_subprocess` is called exactly once

#### Scenario: A later GitHub call after a retried lookup

- **WHEN** the lookup finds a token on its second attempt and `github_token()` is called again
- **THEN** `github_token()` returns the same token and runs no subprocess

### Requirement: A mint that GitHub does not answer or rate-limits refuses no identity
An exchange that GitHub answers with a 5xx or does not answer SHALL raise `GitHubUnreadError`, and one that GitHub rate-limits SHALL raise `GitHubRateLimitError`. Each names the App's bot login, and the Service SHALL NOT read it as a refused identity. When a renewal fails, the process SHALL use the kept installation token until it expires, and the next call SHALL mint again.

#### Scenario: GitHub does not answer while a lane fetches
- **WHEN** GitHub answers the exchange with HTTP 502 and a lane runs `git fetch origin`
- **THEN** the fetch raises `GitHubUnreadError`, no child starts, and the Service halts no lane

#### Scenario: GitHub rate-limits the exchange
- **WHEN** GitHub answers the exchange with HTTP 429 and `retry-after: 30` and a lane runs `git fetch origin`
- **THEN** the fetch raises `GitHubRateLimitError`, no child starts, and the Service halts no lane

#### Scenario: GitHub does not answer the renewal
- **WHEN** the kept token has 5 minutes left and GitHub answers the renewal with HTTP 502
- **THEN** the next git child gets the kept token, and the call after it mints a new token

### Requirement: Prepare token holds the permissions of the prepare phase
The installation token of each `prepare` phase SHALL request `contents: read`, `pull_requests: read`, `issues: write`, `checks: read` and `actions: read`, and SHALL NOT request `workflows`.

#### Scenario: Prepare phase token request
- **WHEN** the test builds the token request of the `prepare` phase with a fake GitHub client
- **THEN** the requested permissions equal `contents: read`, `pull_requests: read`, `issues: write`, `checks: read` and `actions: read`, and hold no `workflows` key

### Requirement: Publish token omits workflows write for a plan with no workflow file
The `publish` phase SHALL NOT request `workflows: write` when the merged plan names no workflow file.

#### Scenario: Publish token for a plan with no workflow file
- **WHEN** the test builds the token request of `publish` for a merged plan that names no file under `.github/workflows/`
- **THEN** the requested permissions hold no `workflows` key, and `contents` and `pull_requests` stay `write`

### Requirement: Publish token asks workflows write for a workflow file
The `publish` phase MUST request `workflows: write` when the merged plan names a workflow file.

#### Scenario: Publish token for a plan with a workflow file
- **WHEN** the test builds the token request of `publish` for a merged plan that names `.github/workflows/ci.yml`
- **THEN** the requested permissions hold `workflows: write`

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

### Requirement: Per-row token permission table
`src/devops_cli/github/app_installation.py` SHALL define `ROW_TOKEN_PERMISSIONS` covering every `ServiceRow`, with `ServiceRow.STAGE` granting `contents`, `pull_requests`, and `issues` at `write`.

#### Scenario: Table covers each row
- **WHEN** `uv run pytest tests/github/test_job_token_permissions.py` inspects `ROW_TOKEN_PERMISSIONS`
- **THEN** every `ServiceRow` member has an entry and `ServiceRow.STAGE` grants `contents`, `pull_requests`, and `issues` at `write`

### Requirement: Scoped installation token
`mint_row_installation_token` SHALL mint an installation access token carrying `ROW_TOKEN_PERMISSIONS[row]` and `repositories` limited to the job repository.

#### Scenario: Stage mint uses its row
- **WHEN** `mint_row_installation_token` runs for `ServiceRow.STAGE` against the fake GitHub API
- **THEN** `POST /app/installations/{id}/access_tokens` carries the `stage` permissions and only the target repository

### Requirement: Missing permission row
`row_token_permissions` and `mint_row_installation_token` MUST raise `ConfigurationError` naming the unknown row and send zero requests when a row has no permission entry.

#### Scenario: Unknown row stops
- **WHEN** `mint_row_installation_token` is called with an unknown row string
- **THEN** it raises `ConfigurationError` naming that row and sends zero token requests

### Requirement: Required row parameter
`mint_row_installation_token` MUST require the `ServiceRow` argument so omitting it raises `TypeError` with zero requests sent.

#### Scenario: Omitted row raises TypeError
- **WHEN** `mint_row_installation_token` is called without a `row` argument
- **THEN** Python raises `TypeError` and the fake GitHub records zero requests

### Requirement: The onboard round of the Service asks for its own permissions
As the App, each token request inside `run_onboard_for_repo` SHALL ask for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: each permission of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, and `issues`, `pull_requests` and `workflows` with the level `write`. A token request after the round SHALL ask for the set of the Service again.

#### Scenario: The token requests of one round and of the request after it
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs `run_onboard_for_repo` as App 1001 on installation 42 over the onboard fakes, and then asks for a token outside the round
- **THEN** the fake GitHub receives 2 token requests: the first asks for `actions`, `actions_variables`, `checks`, `environments`, `metadata` and `secrets` read and `administration`, `contents`, `issues`, `pull_requests` and `workflows` write, and the second asks for the set of the Service

### Requirement: Each permission set keeps its own token
The process SHALL keep one installation token for each permission set that it asks for. A change of the phase scope SHALL mint no token while the kept token of the new scope is not due for renewal.

#### Scenario: Two scopes in turn
- **WHEN** a test in `tests/github/test_github_app_identity.py` acts as the App and asks for a token outside a phase scope, inside the `prepare` scope, outside it, and inside it again
- **THEN** the fake GitHub receives 2 token requests, and the tokens alternate: the token of the Service, then the token of the scope, two times

### Requirement: A rate-limited exchange holds the installation's requests

An exchange of the App JWT for an installation token that GitHub rate-limits SHALL record a hold on the installation's quota ledger, and every request of that installation that needs a new exchange SHALL wait that hold before it goes. A request that a valid kept token serves SHALL wait no hold. The hold lasts the `retry-after` seconds that GitHub named in its answer.

#### Scenario: A 429 with retry-after holds the next exchange

- **WHEN** The fake API answers the first token exchange with 429 and `retry-after: 30`, and five requests use the GitHub session with a fake clock.
- **THEN** The first exchange raises the rate-limit error, no second exchange starts before 30 fake seconds pass, and the five requests cause exactly two exchanges.

#### Scenario: A valid kept token waits no hold

- **WHEN** A hold is recorded on the ledger of the installation, and a request finds a valid kept token.
- **THEN** The request gets the kept token at once and the fake clock records no wait.

### Requirement: An exchange that names no wait holds the installation for sixty seconds

An exchange that GitHub rate-limits without a `retry-after` header SHALL hold every request of the installation for the secondary rate wait of 60 seconds.

#### Scenario: A 429 with no retry-after holds sixty seconds

- **WHEN** The fake API answers the first token exchange with 429 and no `retry-after` header, and the test uses a fake clock.
- **THEN** The next exchange starts only after the fake clock advances 60 seconds.

### Requirement: A 403 that names a rate limit holds the installation too

An exchange that GitHub answers with 403 and `retry-after` SHALL raise the rate-limit error, and the next exchange SHALL wait the seconds of that header.

#### Scenario: A 403 with retry-after holds the next exchange

- **WHEN** The fake API answers the first token exchange with 403 and `retry-after: 30`, and the test uses a fake clock.
- **THEN** The next exchange starts only after the fake clock advances 30 seconds.

### Requirement: A rate-limited renewal holds the next exchange

A renewal of a kept installation token that GitHub rate-limits SHALL record the same hold as a first exchange, while the kept token serves until it expires.

#### Scenario: A rate-limited renewal holds the next mint

- **WHEN** The fake API answers the renewal of a kept token with 429 and `retry-after: 30`, and the test uses a fake clock.
- **THEN** The kept token serves the request, and the next exchange starts only after the fake clock advances 30 seconds.

### Requirement: The hold is recorded after the token lock and waited before it

The token getter MUST record the hold of a rate-limited mint after it releases the token lock, and MUST wait the hold before the next mint takes that lock. A limiter refresh that runs a `gh` child MUST finish while a caller waits a hold.

#### Scenario: A refresh that reads the token finishes during the wait

- **WHEN** A test makes the limiter refresh its quota with a fake `gh` child that reads the token, and then requests a token after a recorded hold.
- **THEN** The token getter and the fake child finish, and the next exchange starts after the hold ends.

### Requirement: The webhook router refuses unconfigured installation IDs
The webhook router SHALL refuse any signed App webhook payload whose `installation.id` is not present in `service.github_app.installation_ids` (or mismatches the payload repository owner's configured installation ID), returning HTTP 403, logging the refused installation ID, and enqueueing no Service job.

#### Scenario: Webhook carries an unknown installation ID
- **WHEN** a signed `issues` webhook arrives with `"installation": {"id": 999}` and `service.github_app.installation_ids` maps only `org-one` to 42
- **THEN** the router returns HTTP 403, logs `999`, and starts no Service job

### Requirement: Token lookups keep tokens and reasons apart
Each GitHub token lookup (`_lookup_github_token`, `_lookup_session_token`, `_fetch_and_store_session_token`, `mint_installation_token`, `mint_row_installation_token`) SHALL keep at most one `str` in its return type and SHALL raise `GitHubUnauthenticatedError` holding the reason on failure so renewal warnings log reasons without token-tainted tuples (#8729).

#### Scenario: Failed renewal logs unauthenticated reason cleanly
- **WHEN** `_lookup_session_token` raises `GitHubUnauthenticatedError` during renewal while a kept token serves
- **THEN** `_fetch_and_store_session_token` logs one warning containing the error reason and returns the kept token with no `py/clear-text-logging-sensitive-data` CodeQL alert

### Requirement: An empty installation_ids map names the setting and the overrides file

A process that needs an installation and holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` SHALL refuse an empty `service.github_app.installation_ids` with a message that names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and ConfigMap `devops-cli-config-overrides`. `devops serve --service` SHALL exit with status 1 with that message. Neither SHALL send a GitHub request. The refusal SHALL run where the code needs an installation, not when the settings load.

#### Scenario: A token lookup with an empty map
- **WHEN** `service.github_app` sets App 1001 and slug `devops-roadmap`, `installation_ids` is empty, the environment holds the key, and the process asks for its token
- **THEN** it raises `ConfigurationError` whose message names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and `devops-cli-config-overrides`, and the process sends no GitHub request

#### Scenario: The Service starts with an empty map
- **WHEN** `devops serve --service` reads settings that set `service.repos`, App 1001, slug `devops-roadmap` and an empty `installation_ids`, and the environment holds the key
- **THEN** it exits with status 1, and its output names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and `devops-cli-config-overrides`

### Requirement: The service.github_app section refuses a key that it does not declare
A settings load SHALL accept only the keys that `service.github_app` declares. Any other key of that section SHALL stop the load with the configuration error of a refused config-file key, also when the section sets a declared key beside it.

#### Scenario: The old installation key alone
- **WHEN** a config file sets `service.github_app.installation_id` and sets no `service.github_app.installation_ids`
- **THEN** the load fails with the error code `CONFIGURATION_ERROR`, and the message names that config file, `service.github_app.installation_id` and `service.github_app.installation_ids`

#### Scenario: The old installation key beside the new key
- **WHEN** a config file sets `service.github_app.installation_id` and `service.github_app.installation_ids`
- **THEN** the load fails with the error code `CONFIGURATION_ERROR`, and the message names that config file and `service.github_app.installation_ids`

#### Scenario: Only the new installation key
- **WHEN** a config file sets `service.github_app.installation_ids` with the owner `example-org` and the installation ID 42, and sets no old key
- **THEN** the settings load, and `service.github_app.installation_ids` is `{"example-org": 42}`

### Requirement: The start check covers each set that the Service App mints
`SERVICE_PERMISSION_SETS` SHALL hold `ROW_TOKEN_PERMISSIONS` and each permission set that the Service App mints for the Service and for the cluster jobs, with the read set of the resolve pod, the pages-health set, the incident set and the task set. `check_installation_grant()` SHALL compare the union of these sets with the grant of each installation. The tuple SHALL NOT hold `CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS`, because the Renovate App mints that set.

#### Scenario: The read set of the resolve pod is in the check
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `SERVICE_PERMISSION_SETS`
- **THEN** the tuple holds these sets and no other set: `ROW_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`, `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`, in that order

### Requirement: The pages-health step asks for its own permissions
A run of the pages-health step SHALL mint its tokens in the phase scope of `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`: `actions`, `contents`, `metadata`, `pages` and `pull_requests` read, and `issues` write. GitHub answers `GET /repos/{owner}/{repo}/pages` of a private repository with HTTP 403 for a token with no Pages permission, so the set SHALL hold `pages: read`. The intake duplicate check reads the files of a merged pull request, so the set SHALL hold `pull_requests: read`.

#### Scenario: A private repository with no Pages site
- **WHEN** a process that acts as the App runs the pages-health step in mode `plan` for `example-org/app`, and a GitHub fake answers `GET /repos/example-org/app/pages` with HTTP 404 for a token that asks for `pages` and with HTTP 403 for any other token
- **THEN** the mint asks for exactly `actions: read`, `contents: read`, `issues: write`, `metadata: read`, `pages: read` and `pull_requests: read`, and the run ends with `pages-health: example-org/app has no GitHub Pages site`

### Requirement: The docs-audit run asks for the docs-audit row permissions
`run_docs_audit` SHALL mint its GitHub App tokens in the phase scope of `row_token_permissions(ServiceRow.DOCS_AUDIT)` after its mode and dry-run checks, so the one-process run and its clone ask for the row set in place of the roadmap jobs' set.

#### Scenario: A one-process run as the App asks for the row set
- **WHEN** a process that acts as the App runs `run_docs_audit` for `example-org/app` in mode `on` with `confirm=True`, a clone folder that holds no Markdown page, and a GitHub fake that records each token request
- **THEN** the mint asks for exactly `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and `pull_requests: read`, and the run reconciles its finding plan

### Requirement: The docs-audit publish phase asks for the docs-audit row permissions
`publish_docs_audit` SHALL mint its GitHub App tokens in the phase scope of `row_token_permissions(ServiceRow.DOCS_AUDIT)` after its mode check, so the `publish` container of a push Job holds no write permission for `contents`, `pull_requests` or `workflows`.

#### Scenario: A publish phase as the App asks for the row set
- **WHEN** a process that acts as the App runs `publish_docs_audit` in mode `plan` on a run folder whose `out/groups.json` holds one docs-audit group of `example-org/app`
- **THEN** the mint asks for exactly `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and `pull_requests: read`, and the phase plans its finding issue

### Requirement: The docs-audit prepare phase asks for the prepare permissions
`prepare_docs_audit` SHALL mint its GitHub App tokens in the phase scope of `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` after its mode check, as the `prepare` phase of the other runner Jobs does. The phase clones and writes no finding issue.

#### Scenario: A prepare phase as the App asks for the prepare set
- **WHEN** a test runs `prepare_docs_audit` in mode `plan` with the process call of the clone replaced by a recorder that answers a successful `git clone` and records `active_token_permissions()`
- **THEN** the recorded mapping is exactly `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`: `actions`, `checks`, `contents` and `pull_requests` read, and `issues` write

### Requirement: The docs-audit row set holds each permission that the step uses
`ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]` SHALL hold `contents: read` for the clone, `issues: write` for the finding issues and `pull_requests: read` for the intake duplicate check, and SHALL hold no write permission for `contents`, `pull_requests` or `workflows`.

#### Scenario: The row set of the docs-audit step
- **WHEN** a test in `tests/github/test_job_token_permissions.py` reads `ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]`
- **THEN** the mapping is exactly `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and `pull_requests: read`

### Requirement: A docs-audit run in mode off or a dry run mints no token
`run_docs_audit` SHALL return before it enters the token scope when its mode is `off` or its `dry_run` flag is true, so a skipped run and a dry run mint no GitHub App token.

#### Scenario: Mode off and a dry run mint nothing
- **WHEN** a process that acts as the App runs `run_docs_audit` for `example-org/app` in mode `off`, and again with `dry_run=True` in mode `plan`
- **THEN** the GitHub fake records no request to `POST /app/installations/42/access_tokens` for either run

### Requirement: ADR 0059 records the token set of the docs-audit step
The `Status History` of ADR 0059 SHALL hold one dated line that names the token sets of the docs-audit step, because the body of the record states each token set in force.

#### Scenario: The ADR check passes and the line names the sets
- **WHEN** `uv run pytest tests/invariants/test_adr_records.py -q` runs, and `git grep -n 'Fact out of date: the docs-audit step mints only' docs/adr/0059-github-app-token-sets-and-write-guards.md` runs
- **THEN** the test passes, and `git grep` prints the new dated line

### Requirement: The routine task page names the token set of the docs-audit step
`docs/ROUTINE_TASKS.md` SHALL name `row_token_permissions(ServiceRow.DOCS_AUDIT)` and `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` as the token sets of the docs-audit step, beside the set of the pages-health step that it names.

#### Scenario: The routine page names the docs-audit token set
- **WHEN** `git grep -n -e 'row_token_permissions(ServiceRow.DOCS_AUDIT)' -e 'CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS' docs/ROUTINE_TASKS.md` runs
- **THEN** the command prints the line that names both token sets of the step

### Requirement: The incident step asks for the incident permissions
`run_incident_step` SHALL mint its GitHub App tokens in the phase scope of
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` around `run_incident_job`, after its mode `off`
return, so a run asks for the incident set in place of the roadmap jobs' set and the metrics set.

#### Scenario: A run in mode on with confirm asks for the incident set
- **WHEN** a process that acts as the App runs `run_incident_step` for `example-org/app` in mode
  `on` with `confirm=True` and a GitHub fake that records each token request
- **THEN** the fake records at least one `POST /app/installations/42/access_tokens`, and each body
  asks for exactly `actions: read`, `contents: write`, `issues: write` and `metadata: read`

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

### Requirement: The read token set holds Variables read
`CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` SHALL hold `"actions_variables": "read"`, so the tokens that ask for the read set, the sets that spread it such as `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, and the `devops-settings-reader` App token ask for GitHub repository permission Variables read.

#### Scenario: The read and drift token sets hold the Variables permission
- **WHEN** a test in `tests/github/test_service_app_grant.py` reads `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`
- **THEN** both hold `"actions_variables": "read"`

### Requirement: A repository scope names the repository of a token
Inside `token_repository_scope` with an `owner/name`, each request and each `gh` child SHALL have a token that names only that repository, from the installation of its owner. A scope of None SHALL give the token of the setting. The process SHALL keep one token for each repository.

#### Scenario: A scope of another repository
- **WHEN** the setting holds `example-org/app`, and the process sends a request outside a scope, in the scope of `example-org/infra`, in the scope of `other-org/web` and outside a scope again
- **THEN** the requests have the tokens of `app`, `infra`, `web` and `app`, and the process sends three token requests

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
