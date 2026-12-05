# github-app-identity Delta Specification

## MODIFIED Requirements

### Requirement: The private key in the environment makes the process act as the App
A process whose environment holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` SHALL act as the GitHub App that `service.github_app.app_id`, `service.github_app.installation_ids` and `service.github_app.slug` name, selecting the installation ID from `service.github_app.installation_ids` by case-insensitive repository owner login (from explicit owner/repository, `service.github_app.token_repository`, `repo_scope`, or `request_scope`, or the sole configured installation when no owner is in scope). A process without the key in its environment SHALL act as gh's login, from `gh auth token`, also when the App's settings are set. A process with the key and an App setting that is not set SHALL raise `ConfigurationError` naming each setting that is not set, and SHALL raise `ConfigurationError` with no GitHub HTTP request when the scoped owner is absent from `service.github_app.installation_ids` or multiple owners are configured without a repository scope.

#### Scenario: A workstation holds the App's settings but not its key in the environment
- **WHEN** `service.github_app` names App 1001, `installation_ids` maps `example-org` to 42 and slug `devops-roadmap`, the environment holds no `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and the session's login is read
- **THEN** the session sends `GET /user` and sends no request to `/app/installations/42/access_tokens`

#### Scenario: The key is in the environment and an App setting is not set
- **WHEN** the environment holds the key, `service.github_app` sets only the slug, and the process asks for its token
- **THEN** it raises `ConfigurationError` whose message names `service.github_app.app_id` and `service.github_app.installation_ids`

#### Scenario: An owner missing from installation_ids is refused before any HTTP request
- **WHEN** the process is scoped to `stranger/repo` and `service.github_app.installation_ids` maps only `org-one` to 42
- **THEN** token lookup raises `ConfigurationError` naming `stranger` and `service.github_app.installation_ids` and sends zero GitHub HTTP requests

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

## ADDED Requirements

### Requirement: The webhook router refuses unconfigured installation IDs
The webhook router SHALL refuse any signed App webhook payload whose `installation.id` is not present in `service.github_app.installation_ids` (or mismatches the payload repository owner's configured installation ID), returning HTTP 403, logging the refused installation ID, and enqueueing no Service job.

#### Scenario: Webhook carries an unknown installation ID
- **WHEN** a signed `issues` webhook arrives with `"installation": {"id": 999}` and `service.github_app.installation_ids` maps only `org-one` to 42
- **THEN** the router returns HTTP 403, logs `999`, and starts no Service job
