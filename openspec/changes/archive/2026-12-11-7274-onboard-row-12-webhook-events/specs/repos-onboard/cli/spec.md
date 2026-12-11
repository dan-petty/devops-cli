## MODIFIED Requirements

### Requirement: The webhook row checks the App webhook config
Row 12 SHALL read `GET /app/hook/config` and `GET /app` with the Service App JWT through `app_get_page` when `service.webhook_url` differs from its default, and SHALL be `present` when the App webhook is configured for `service.webhook_url` with `content_type == "json"`, a set secret, and every event of `CONST_ROADMAP_WEBHOOK_EVENTS` in the App `events` list. When any event of `CONST_ROADMAP_WEBHOOK_EVENTS` is missing from `events`, row 12 SHALL be `person` with one step that names each missing event and the `Permissions & events` page of the App settings, SHALL hold no secret value, and SHALL send no write request. Otherwise row 12 SHALL be `person` (or `not_readable` if GitHub cannot be read), and it MUST NOT create or patch `/repos/<owner>/<name>/hooks` or write `service.webhook_secrets`.

#### Scenario: App webhook already configured
- **WHEN** `GET /app/hook/config` returns `service.webhook_url` and `content_type == "json"`, and `GET /app` returns every event of `CONST_ROADMAP_WEBHOOK_EVENTS`
- **THEN** row 12 is `present` with no missing-event step, no `/repos/<owner>/<name>/hooks` write is sent, and no `service.webhook_secrets` keyring entry is written

#### Scenario: App omits a required webhook event
- **WHEN** `GET /app` omits `issues` from `events` and row 12 runs
- **THEN** row 12 is `person` with one step naming `issues` and `Permissions & events`, holds no webhook secret value, records one `GET /app` request, and sends no write request

#### Scenario: Default webhook URL
- **WHEN** `service.webhook_url` still holds its default value
- **THEN** row 12 is `person` naming `service.webhook_url` and sends no hook request
