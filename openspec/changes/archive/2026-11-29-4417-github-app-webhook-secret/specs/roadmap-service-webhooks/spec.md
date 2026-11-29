# roadmap-service-webhooks Delta Specification

## MODIFIED Requirements

### Requirement: The route reads the body of a signed delivery within the cap
The webhook route SHALL read the body of a delivery with a signature header and no declared length above the cap, and SHALL check its signature with one constant-time HMAC-SHA256 digest against `service.github_app.webhook_secret` before parsing the payload.

#### Scenario: A signed delivery within the cap
- **WHEN** a delivery of the `issues` event comes with a signature that `service.github_app.webhook_secret` did not make
- **THEN** the route reads the body and answers 401 with `{"error": "invalid signature"}` without parsing the JSON body

## ADDED Requirements

### Requirement: Single App webhook secret
The Service SHALL declare `service.github_app.webhook_secret` (`DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET`) as its GitHub webhook HMAC secret and MUST remove `service.webhook_secrets` (`DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS`) with no compatibility shim.

#### Scenario: Load the App webhook secret
- **WHEN** `validate_service_mode` runs with `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` set and `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS` unset
- **THEN** it returns the configured secret and refuses missing values naming `service.github_app.webhook_secret`

### Requirement: Managed repository only
When a validly signed GitHub delivery carries `payload.repository`, the webhook route SHALL accept it only when `payload.repository.full_name` is in `service_manager.managed_repos`, and MUST refuse any other repository with HTTP 403 before starting any worker round.

#### Scenario: Unmanaged repository event
- **WHEN** a validly signed delivery carries `repository.full_name` outside `service_manager.managed_repos`
- **THEN** the route answers HTTP 403 and starts no round

### Requirement: Repository-less App event and optional repository field
`GitHubWebhookPayload.repository` SHALL be optional so validly signed App-level events without a top-level `repository` validate cleanly. The route SHALL answer a validly signed repository-less `ping` delivery with HTTP 200 and `{"status": "pong"}`, and any other validly signed repository-less unsubscribed App delivery with HTTP 200 and `{"status": "no_subscriber"}`.

#### Scenario: Repository-less App delivery
- **WHEN** a validly signed `installation` or `ping` delivery has no `repository` field
- **THEN** `GitHubWebhookPayload` validates with `repository is None`, `installation` returns HTTP 200 `{"status": "no_subscriber"}`, `ping` returns HTTP 200 `{"status": "pong"}`, and no round starts

### Requirement: App hook deliveries reader
The hook delivery reader SHALL read App webhook deliveries via `GET /app/hook/deliveries` and `GET /app/hook/deliveries/{delivery_id}` using the Service App JWT, and MUST NOT read per-repository `/repos/<owner>/<name>/hooks` routes.

#### Scenario: Failed App delivery for repository
- **WHEN** `report_delivery_failures` reads a failed App delivery within the active window whose detail belongs to the target repository
- **THEN** it requests `/app/hook/deliveries` routes only and updates `devops_cli_service_webhook_delivery_failures`
