# roadmap-service-webhooks Specification

## Purpose
Defines how the public webhook route of the roadmap Service guards itself: the rate limit of the public Gateway in front of the route, and the deliveries that the route refuses before it reads their body.

## Requirements

### Requirement: The route refuses an unsigned delivery before it reads the body
The webhook route SHALL refuse a delivery with no `X-Hub-Signature-256` header, or an empty one, with HTTP 401 and the error `missing signature`, before it reads the body. It SHALL count the delivery once under the outcome `rejected`.

#### Scenario: An unsigned delivery
- **WHEN** a delivery of the `issues` event comes with no signature header
- **THEN** the route answers 401 with `{"error": "missing signature"}`
- **AND** the route does not read the body
- **AND** the deliveries counter has one `rejected` delivery of the `issues` event

#### Scenario: A delivery with an empty signature header
- **WHEN** a delivery of the `issues` event comes with an empty signature header
- **THEN** the route answers 401 with `{"error": "missing signature"}`, and does not read the body

### Requirement: The route refuses a delivery that declares a length above the cap before it reads the body
The webhook route SHALL refuse a delivery whose `Content-Length` is above `CONST_SERVICE_MAX_BODY_BYTES` with HTTP 413 and the error `payload too large`, before it reads the body. It SHALL count the delivery once under the outcome `rejected`.

#### Scenario: A delivery that declares a length above the cap
- **WHEN** a signed delivery of the `issues` event declares a `Content-Length` one byte above the cap
- **THEN** the route answers 413 with `{"error": "payload too large"}`
- **AND** the route does not read the body
- **AND** the deliveries counter has one `rejected` delivery of the `issues` event

### Requirement: The route reads the body of a signed delivery within the cap
The webhook route SHALL read the body of a delivery with a signature header and no declared length above the cap, and SHALL check its signature with one constant-time HMAC-SHA256 digest against `service.github_app.webhook_secret` before parsing the payload.

#### Scenario: A signed delivery within the cap
- **WHEN** a delivery of the `issues` event comes with a signature that `service.github_app.webhook_secret` did not make
- **THEN** the route reads the body and answers 401 with `{"error": "invalid signature"}` without parsing the JSON body

### Requirement: The runbook counts each answer of the route, the 429 of the rate limit included
The subsection Webhook route of `docs/CLUSTER.md` SHALL count the answers of the route with `agentgateway_requests_total`, which the public Gateway counts for each request, so that the count includes each HTTP 429 of the rate limit.

#### Scenario: An operator counts the answers of the route
- **WHEN** an operator reads the query of the subsection Webhook route in `docs/CLUSTER.md`
- **THEN** the query is `sum by (status) (increase(agentgateway_requests_total{route="devops/roadmap-service"}[15m]))`
- **AND** the route in the query is the HTTPRoute `devops/roadmap-service`, as `<namespace>/<name>`

### Requirement: The consumer events are a subset of the hook events
Each event that a GitHub consumer of the Service takes, and each webhook event that a batch key of a due-table row names, SHALL be an event of `CONST_ROADMAP_WEBHOOK_EVENTS`, the events that `devops repos onboard` requires of the repository hook (row 12).

#### Scenario: A test reads the consumers of the Service
- **WHEN** a test reads the events of each GitHub consumer of `service_consumers` and the webhook batch keys of `DEFAULT_DUE_TABLE`
- **THEN** each consumer event is in `CONST_ROADMAP_WEBHOOK_EVENTS`, and each batch key event is a consumer event

### Requirement: The consumer takes the pull request, review, check and release events
The event set of the roadmap consumer, `CONST_ROADMAP_WEBHOOK_EVENTS`, SHALL hold `issues`, `pull_request`, `pull_request_review`, `check_suite`, `issue_comment` and `release`, and step 8 of the roadmap-service runbook, `docs/CLUSTER.md`, SHALL name the same events. `CONST_ROADMAP_INTAKE_BATCH_KEYS` SHALL hold no comment key and no release key, so a comment and a release run no intake batch.

#### Scenario: The event set holds the pull, review and check events
- **WHEN** a test reads `CONST_ROADMAP_WEBHOOK_EVENTS`
- **THEN** the set holds `issues`, `pull_request`, `pull_request_review`, `check_suite` and `issue_comment`

#### Scenario: The runbook step and the event set name the same events
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** each event of the set is named in that step

#### Scenario: The event set holds the pull, review, check and release events
- **WHEN** a test reads `CONST_ROADMAP_WEBHOOK_EVENTS`
- **THEN** the set holds `issues`, `pull_request`, `pull_request_review`, `check_suite`, `issue_comment` and `release`

### Requirement: The payload holds the comment and the pull request marker
`GitHubWebhookPayload` SHALL parse an optional `comment` that holds `body` and `author_association`, and `WebhookIssue` SHALL parse an optional `pull_request` marker. A payload that holds neither SHALL validate as it did before.

#### Scenario: An issue comment payload
- **WHEN** a test validates an `issue_comment` payload that holds a comment and an `issue.pull_request` marker
- **THEN** the payload holds the comment body and its author association, and the issue holds the pull request marker

#### Scenario: A payload with no comment
- **WHEN** a test validates an `issues` payload that holds no comment
- **THEN** the payload holds no comment and the fields of the issue event validate as before

### Requirement: The consumer refuses a comment it does not trust
The roadmap consumer SHALL refuse an `issue_comment` delivery before any GitHub request when its action is not `created`, when its sender login is the Service bot or ends with `[bot]`, when the issue carries a pull request marker, or when `comment.author_association` is outside `CONST_ROADMAP_TRUSTED_AUTHORS`. It SHALL answer the first three with `CONST_SERVICE_STATUS_COMMENT_REFUSED` and the untrusted author with `CONST_SERVICE_STATUS_UNTRUSTED_COMMENT`, which counts as `ignored`.

#### Scenario: A non-created comment
- **WHEN** a test delivers a signed `issue_comment` payload whose action is `edited` or `deleted`
- **THEN** the route answers `CONST_SERVICE_STATUS_COMMENT_REFUSED` and the fake GitHub client records no request

#### Scenario: A bot comment
- **WHEN** a test delivers a signed `issue_comment` payload whose sender login is the Service bot or ends with `[bot]`
- **THEN** the route answers `CONST_SERVICE_STATUS_COMMENT_REFUSED` and the fake GitHub client records no request

#### Scenario: An untrusted author comment
- **WHEN** a test delivers a signed `issue_comment` payload whose `author_association` is outside `CONST_ROADMAP_TRUSTED_AUTHORS`
- **THEN** the route answers `CONST_SERVICE_STATUS_UNTRUSTED_COMMENT`, counts the delivery as `ignored`, and the fake GitHub client records no request

#### Scenario: A pull request comment
- **WHEN** a test delivers a signed `issue_comment` payload whose issue carries a `pull_request` marker
- **THEN** the route answers `CONST_SERVICE_STATUS_COMMENT_REFUSED` and the fake GitHub client records no request

### Requirement: The payload holds the release fields
The model `GitHubWebhookPayload` SHALL parse the optional `release` object of a `release` delivery into `WebhookRelease`, with the fields `draft`, `prerelease` and `published_at`. `published_at` SHALL be optional, so a delivery of a draft still validates and reaches the refusal instead of answering 400. The model SHALL ignore every other field of the release object.

#### Scenario: A published release payload parses
- **WHEN** a test validates a `release` payload with the action `published`, the two flags and the publication time
- **THEN** the payload release holds the publication time, and `draft` and `prerelease` are false

### Requirement: The consumer refuses an unwanted release delivery
The roadmap consumer SHALL refuse a `release` delivery before any GitHub request when its action is not `published`, when the release is a draft, when it is a prerelease, or when it carries no publication time. It SHALL answer each with `CONST_SERVICE_STATUS_RELEASE_REFUSED`, which counts as `ignored`, and SHALL create no Workflow.

#### Scenario: An unwanted release is refused
- **WHEN** a test sends a signed `release` delivery with the action `created`, one of a draft, one of a prerelease and one whose release holds no publication time
- **THEN** each delivery is answered with `CONST_SERVICE_STATUS_RELEASE_REFUSED`, no Workflow exists, and the fake GitHub client records no request

### Requirement: A delivery gives the visibility of its repository
`WebhookRepository` SHALL parse the optional `private` field of a delivery. The roadmap consumer
SHALL take visibility from that field, else the held answer of the visibility check, else unknown.
It SHALL remove the cached issue entry for a public repository or a private repository under the ACL
user `sweep`. For a private repository without `sweep`, it SHALL remove existing repository keys once
per private answer. It SHALL remove nothing for an unknown visibility, and send no GitHub request.

#### Scenario: A delivery of a private repository writes no key
- **WHEN** the roadmap consumer receives a signed `issues` delivery whose payload holds
  `private: true` and an own-write `issues` delivery of the same repository, the process sends no
  ACL user, and the `valkey_server` fake holds a complete entry of the issue
- **THEN** the first delivery is answered with HTTP 202 and creates a sweep, the `valkey_server`
  fake holds no key, and no sample of `devops_cli_brain_writes_total{store="issue"}` with the
  result `private` or `unknown` rises

#### Scenario: A delivery of a private repository under the sweep user
- **WHEN** the `valkey_server` fake holds the key
  `valkey:roadmap:v1:issue:<owner>/<name>:<number>` of an issue of a repository whose payload holds
  `private: true`, the process sends the `sweep` user, and a signed `issues` delivery arrives for
  that issue
- **THEN** the fake holds no key of that issue after the delivery

#### Scenario: A delivery with no visibility
- **WHEN** a signed `issues` delivery whose payload holds no `private` arrives for an issue, first in
  a process that holds no visibility answer and then after a public answer of the visibility check
  that holds an entry of the issue
- **THEN** each delivery is answered with HTTP 202, the fake keeps the key of the issue after the
  first delivery and holds no key of the issue after the second delivery, and no sample of
  `devops_cli_brain_writes_total{store="issue"}` with the result `unknown` rises

### Requirement: Single App webhook secret
The Service SHALL declare `service.github_app.webhook_secret` (`DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET`) as its GitHub webhook HMAC secret and MUST remove `service.webhook_secrets` (`DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS`) with no compatibility shim.

#### Scenario: Load the App webhook secret
- **WHEN** `validate_service_mode` runs with `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` set and `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS` unset
- **THEN** it returns the configured secret and refuses missing values naming `service.github_app.webhook_secret`

### Requirement: Managed repository only
When a validly signed GitHub delivery carries `payload.repository`, the webhook route SHALL accept it only when `payload.repository.full_name` is in `service_manager.managed_repos`. For any other repository, the route SHALL answer HTTP 200 with `{"status": "unmanaged_repository"}`, SHALL count the outcome `rejected`, and MUST NOT start a worker round. GitHub keeps an answer that is not 2xx as a failed delivery, so a refusal would make the row `redeliver` ask for the same event again.

#### Scenario: Unmanaged repository event
- **WHEN** a validly signed delivery carries `repository.full_name` outside `service_manager.managed_repos`
- **THEN** the route answers HTTP 200 with `{"status": "unmanaged_repository"}`, counts the outcome `rejected`, and no consumer gets the event

#### Scenario: Unmanaged repository event with a wrong signature
- **WHEN** the same delivery has a signature of another secret
- **THEN** the route answers HTTP 401

### Requirement: Repository-less App event and optional repository field
`GitHubWebhookPayload.repository` SHALL be optional so validly signed App-level events without a top-level `repository` validate cleanly. The route SHALL answer a validly signed repository-less `ping` delivery with HTTP 200 and `{"status": "pong"}`, and any other validly signed repository-less unsubscribed App delivery with HTTP 200 and `{"status": "no_subscriber"}`.

#### Scenario: Repository-less App delivery
- **WHEN** a validly signed `installation` or `ping` delivery has no `repository` field
- **THEN** `GitHubWebhookPayload` validates with `repository is None`, `installation` returns HTTP 200 `{"status": "no_subscriber"}`, `ping` returns HTTP 200 `{"status": "pong"}`, and no round starts

### Requirement: App hook deliveries reader
The hook delivery reader SHALL read App webhook deliveries via `GET /app/hook/deliveries` using the Service App JWT, MUST find the repository of a delivery from the `repository_id` of the list item, MUST NOT send `GET /app/hook/deliveries/{delivery_id}`, and MUST NOT read per-repository `/repos/<owner>/<name>/hooks` routes. It SHALL refuse a repository whose id is 0.

#### Scenario: Failed App delivery for repository
- **WHEN** `report_delivery_failures` reads a failed App delivery within the active window whose `repository_id` is the id of the target repository
- **THEN** it requests `/app/hook/deliveries` list routes only, sends no detail request and updates `devops_cli_service_webhook_delivery_failures`

#### Scenario: A repository with no id
- **WHEN** `report_delivery_failures` runs with the id 0
- **THEN** it raises `GitHubOperationError` and sends no request

### Requirement: Redeliver failed App webhook deliveries via App JWT
The `redeliver` no-model row (`NO_MODEL_ROWS`) SHALL list `/app/hook/deliveries` with an App JWT, keep a cursor and pending `guid` entries in `redeliver.json` for up to 3 days, clear a `guid` on a later 2xx attempt, and ask for redelivery of each other pending `guid` within the caps of a round. Only the row of the first repository of the service repository list SHALL ask. Each attempt SHALL carry an App JWT signed after its wait.

#### Scenario: Failed delivery retried until later 2xx or 3-day expiry
- **WHEN** `GET /app/hook/deliveries` returns a failed `guid` younger than 3 days with no later 2xx attempt
- **THEN** `redeliver_failed_deliveries` sends one `POST /app/hook/deliveries/{delivery_id}/attempts` with `Authorization: Bearer <jwt>`, keeps it in `redeliver.json` across cursor advances, and drops it once a 2xx attempt arrives or after 3 days

#### Scenario: One round for each App
- **WHEN** the redeliver row runs for each repository of the service repository list
- **THEN** each pending delivery gets one attempt in total, and only the first repository writes the ledger, from the cursor and pending entries that its file already holds

#### Scenario: A round outlives one JWT
- **WHEN** the attempts of a round, or the wait before a resend, last longer than the life of one App JWT
- **THEN** each attempt carries a JWT that has not expired

#### Scenario: One attempt is refused
- **WHEN** GitHub answers one attempt with HTTP 422
- **THEN** the row asks for each other pending delivery, keeps each one pending, and then fails with that refusal, which is no refused identity

#### Scenario: Identity refused or rate limited
- **WHEN** GitHub answers an attempt with HTTP 401, or with a rate limit that outlasts the resends
- **THEN** the round sends no attempt for another delivery

### Requirement: Schedule redeliver row and expose unresolved gauge
The roadmap sweep SHALL run `redeliver` as a no-clone row in `NO_MODEL_ROWS` (`first_run_due` true, interval `DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES = 7`), send `devops_cli_service_webhook_unresolved_deliveries` over OTLP with the pending count (0 on 404 or empty list), and chart it on the telemetry dashboard.

#### Scenario: No App webhook returns 404
- **WHEN** `GET /app/hook/deliveries` returns HTTP 404 or an empty list
- **THEN** the row returns cleanly without sending redelivery requests and sends `devops_cli_service_webhook_unresolved_deliveries` with the value 0

### Requirement: Per-consumer webhook delivery marking and 500 on consumer error
The webhook router SHALL hand a delivery to every subscribed taker, record the `(delivery_id, consumer.name)` entry in `DeliveryLRUCache` only after that consumer target returns without raising, and answer HTTP 500 if any consumer target raised.

#### Scenario: One of two consumers raises on delivery
- **WHEN** a signed delivery reaches two subscribed consumers and the first raises
- **THEN** both consumers run, the route answers HTTP 500, and a retry with the same delivery ID invokes only the consumer that raised

### Requirement: A redeliver round caps its POST attempts
A redeliver round SHALL send at most 40 POST requests to `/app/hook/deliveries/{id}/attempts`, and SHALL choose pending guids by the oldest last attempt time, then by the oldest delivery ID.

#### Scenario: A round with more pending guids than the cap
- **WHEN** The ledger holds 100 pending guids with no accepted record and the fake session accepts each POST.
- **THEN** The fake session records 40 POST requests to the attempts path and 60 pending guids still have no last attempt time.

#### Scenario: The cap rotates over the pending set
- **WHEN** The ledger holds 60 pending guids with a last attempt time of 10:00 and 40 pending guids with a last attempt time of 09:00.
- **THEN** The round sends POSTs for the 40 guids with the time 09:00, oldest delivery ID first.

### Requirement: A redeliver round reads the backlog with a page cap and a stored cursor
A redeliver round SHALL read list pages from the stored page cursor until it reads an entry at or below the delivery cursor or older than 3 days. It SHALL read at most 12 pages. At that cap it SHALL store the next page cursor and keep the delivery cursor. When the scan ends it SHALL set the delivery cursor to the newest delivery ID of the scan and clear the page cursor.

#### Scenario: A backlog larger than the page cap
- **WHEN** The delivery cursor is 1000 and 1,300 newer deliveries span 13 pages of 100 entries, each page with a Link header.
- **THEN** The round sends 12 GET requests, stores the page cursor for page 13, and keeps the delivery cursor at 1000.

#### Scenario: A long stop leaves 1,000 newer deliveries
- **WHEN** The delivery cursor is 1000, 1,000 newer deliveries fill 10 pages, and page 11 holds delivery 1000.
- **THEN** The round sends 11 GET requests, records all 1,000 deliveries as pending, sets the delivery cursor to the newest delivery ID, and clears the page cursor.

### Requirement: A redeliver scan keeps the newest success of each guid
A redeliver round SHALL keep the newest success time of each guid in the ledger until the scan ends. It SHALL treat a guid as pending only when its newest failure is later than its newest success.

#### Scenario: An older success does not clear a newer failure
- **WHEN** The ledger holds a pending failure for a guid at 10:05 and a later page lists a success for the same guid at 10:00.
- **THEN** The guid stays pending.

#### Scenario: A newer success is not undone by an older failure on a later round
- **WHEN** Round one lists a success for a guid at 10:05 on page 12 and stores a page cursor, and round two lists a failure for the same guid at 10:00 on page 13.
- **THEN** The guid is not pending after round two and the round sends no POST for it.

### Requirement: A redeliver round records each accepted attempt
The redeliver row SHALL record each 2xx POST acceptance in the ledger and SHALL save the ledger after each POST and before it sends the next POST. It SHALL send no other POST for that guid before GitHub lists a newer delivery for the guid or the guid passes the 3-day age limit, and it SHALL clear the accepted record when GitHub lists a delivery for the guid with a later delivery time.

#### Scenario: An accepted attempt waits for the GitHub result
- **WHEN** A round accepts the POST for a guid and the next list holds no newer entry for that guid.
- **THEN** The next round sends no POST for that guid and the ledger keeps the accepted record.

#### Scenario: GitHub records a newer failed attempt
- **WHEN** The accepted record has delivery time 10:00 and the next list holds a failed delivery for the same guid at 10:05.
- **THEN** The ledger clears the accepted record and the round sends one POST for the guid.

#### Scenario: A rate limit ends a round after accepted attempts
- **WHEN** The fake session accepts 39 POSTs and then raises `GitHubRateLimitError` on the 40th.
- **THEN** The ledger holds 39 accepted records and the next round sends no POST for those 39 guids.

### Requirement: A redeliver row bounds the attempts of one guid
The `redeliver` row SHALL send at most 5 POST requests to `/app/hook/deliveries/{id}/attempts` for one `guid`, counted across each newer failed delivery of that `guid`, and SHALL save the ledger after each POST.

#### Scenario: A guid at the attempt cap with a newer failed entry
- **WHEN** The ledger holds 5 redelivery attempts for one guid and GitHub lists a newer failed delivery of that guid
- **THEN** The row sends no redelivery request for that guid

#### Scenario: A restart after the row reached the cap
- **WHEN** The Service restarts after the row reached the cap for one guid and GitHub lists a newer failed delivery of that guid
- **THEN** The row reads the count from the ledger and sends no redelivery request for that guid

### Requirement: A redeliver row keeps the attempt count of a guid across its newer failed deliveries
The `redeliver` row SHALL keep the per-guid attempt count when it replaces the pending entry of a `guid` with a newer failed delivery of that `guid`.

#### Scenario: A newer failed entry of a guid with three attempts
- **WHEN** GitHub lists a newer failed delivery of a guid that holds 3 attempts
- **THEN** The row keeps the count at 3 attempts

### Requirement: A redeliver row counts the age limit of a guid from its first failed entry
The `redeliver` row SHALL count the 3-day age limit of a `guid` from its first failed entry, and SHALL NOT move that time when GitHub lists a newer failed delivery of the `guid`.

#### Scenario: A newer failed entry of an old guid
- **WHEN** GitHub lists a newer failed delivery of a guid whose first failed entry is 2 days old
- **THEN** The row keeps the first failed time and does not set the guid age to 0

### Requirement: A redeliver row clears a page cursor that GitHub refuses
The `redeliver` row SHALL clear the stored page cursor and the newest scan id of the ledger when GitHub answers 404 for the list request with that cursor, and SHALL read the list again from the delivery cursor in the same round.

#### Scenario: A list request with a refused page cursor
- **WHEN** The list request with the stored page cursor answers 404
- **THEN** The row clears the page cursor and the newest scan id, and reads the list again from the delivery cursor in the same round

### Requirement: Absence alert for missing issues webhook deliveries
The alert group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define `RoadmapServiceWebhookEventMissing` with severity `warning`, firing when `sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", event="issues", outcome!="rejected"}[6h])) == 0` or `absent(devops_cli_service_webhook_deliveries_total{job="roadmap-service", event="issues", outcome!="rejected"})`.

#### Scenario: Six hours of only check_suite deliveries fire
- **WHEN** promtool evaluates `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` where 6 hours hold `check_suite` deliveries and zero non-rejected `issues` deliveries
- **THEN** `RoadmapServiceWebhookEventMissing` fires with severity `warning`

#### Scenario: Missing issues series fires
- **WHEN** promtool evaluates `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` with `check_suite` series and no non-rejected `issues` series
- **THEN** `RoadmapServiceWebhookEventMissing` fires with severity `warning`

#### Scenario: Hourly issues deliveries and counter resets stay quiet
- **WHEN** promtool evaluates `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` with one hourly non-rejected `issues` delivery or a counter reset 1 hour before evaluation after prior `issues` deliveries
- **THEN** `RoadmapServiceWebhookEventMissing` does not fire

### Requirement: Runbook row documents RoadmapServiceWebhookEventMissing
`docs/CLUSTER.md` SHALL include a row for `RoadmapServiceWebhookEventMissing` next to `RoadmapServiceWebhookDeliveriesFailed` directing the reader to inspect GitHub App event subscriptions (#7944) and the `/metrics` scrape of the Service.

#### Scenario: Alert table contains the row
- **WHEN** searching `docs/CLUSTER.md` for `RoadmapServiceWebhookEventMissing`
- **THEN** one row in the alert table names App event subscriptions (#7944) and the `/metrics` scrape

### Requirement: One delivery list read for each interval
The hook delivery reader SHALL hold the delivery list for 13 minutes, the interval of the metrics row, so the repositories of the Service share one read. A repository that counts from a time earlier than the held list reaches SHALL get a new read. A repository SHALL count from the time of the read that served it.

#### Scenario: Two repositories in one interval
- **WHEN** `uv run pytest tests/github/test_hook_deliveries.py` runs the rounds of 2 repositories in the same interval
- **THEN** the test counts 1 `GET /app/hook/deliveries` request, and the gauge of each repository and each status code holds the failures with its id

#### Scenario: The hold ends
- **WHEN** a round runs after the 13 minutes
- **THEN** the list is read again and a new failure is counted

### Requirement: The webhook route is on the public Gateway of agentgateway
`k8s/devops/roadmap-service/route.yaml` SHALL declare an `HTTPRoute` with parent Gateway `public` in `ingress-public`, one explicit host and the path `/webhooks/github`, and an `AgentgatewayPolicy` with a rate limit keyed on `Cf-Connecting-Ip`, a body limit of 25 MiB and a request timeout. The folder `k8s/devops/roadmap-service` SHALL hold no Ingress and no `traefik.io` Middleware.

#### Scenario: The route keeps the limits of the Traefik route
- **WHEN** the manifest `route.yaml` is read
- **THEN** the bucket is 60 requests, the body limit is 25 MiB and the timeout is 10 seconds

#### Scenario: The folder has no Traefik object
- **WHEN** the manifests of `k8s/devops/roadmap-service` are read
- **THEN** none is an Ingress or a `traefik.io` Middleware
- **AND** the network policy `roadmap-service-ingress` has no rule on a Traefik pod

### Requirement: The Service admits the pods of the public Gateway
`roadmap-service-ingress` SHALL admit TCP 8000 from the pods with the label `gateway.networking.k8s.io/gateway-name: public` in `ingress-public`.

#### Scenario: The rule names the Gateway label
- **WHEN** the network policy is read
- **THEN** a rule admits that label

### Requirement: A dropped unmanaged repository delivery logs its repository after a valid signature
When a validly signed delivery carries `repository.full_name` outside `service_manager.managed_repos`, the webhook route SHALL set the delivery log record field `repo` to that value, with the `event` and `delivery` fields, and keep HTTP 200 with `{"status": "unmanaged_repository"}` and no repository name in the body. It SHALL count the outcome `rejected` and MUST NOT log a repository name from an absent or invalid signature.

#### Scenario: Signed unmanaged repository event
- **WHEN** a validly signed `issues` delivery with id `unmanaged-1` carries `repository.full_name` `example-org/unmanaged` outside `service_manager.managed_repos`
- **THEN** the route answers HTTP 200 with `{"status": "unmanaged_repository"}` and no repository name in the body
- **AND** the delivery log record has `repo` equal to `example-org/unmanaged`, `event` equal to `issues` and `delivery` equal to `unmanaged-1`

#### Scenario: Absent or invalid signature
- **WHEN** a delivery of the same payload has no signature header or a signature of another secret
- **THEN** the route answers HTTP 401 with `missing signature` or `invalid signature`
- **AND** no delivery log record has `repo` equal to `example-org/unmanaged`

### Requirement: The Webhook route runbook finds unmanaged repositories in Loki
The subsection Webhook route of `docs/CLUSTER.md` SHALL document a LogQL query that parses the Service log records, filters the dropped delivery records with a non-empty `repo` field, and shows `repo`, `event` and `delivery` for the reader to compare with `service.repos`.

#### Scenario: A reader finds the dropped repositories
- **WHEN** a reader opens the subsection Webhook route of `docs/CLUSTER.md`
- **THEN** the subsection holds a LogQL query with `| json`, `outcome="rejected"` and a non-empty `repo` filter, and the query shows the `repo`, `event` and `delivery` fields

### Requirement: The roadmap consumer removes the cached issue of a delivery
For each delivery that it takes and whose payload carries an issue with a number, the roadmap
consumer MUST remove the cached issue entry of that issue before it creates the intake unit or the sweep of the delivery, and
MUST write no cached issue record from the payload. It MUST send no GitHub request for the removal,
MUST write nothing for a repository that the shared tier does not take from the process, and MUST
create the Workflow as before.

#### Scenario: A labeled issue event removes the entry and creates a sweep
- **WHEN** The roadmap consumer receives an `issues` event with action `labeled` for an issue of a
  Service repository whose payload holds `private: false`, and the shared tier holds a complete
  entry of that issue.
- **THEN** The fake tier holds no entry of that issue when the Service submits the sweep, the fake
  GitHub client records no request, and the fake cluster holds one `roadmap-sweep` Workflow.

#### Scenario: A comment delivery removes the entry of its issue
- **WHEN** The roadmap consumer receives an `issue_comment` event with action `created` from a
  person with write access, whose payload carries an issue that the shared tier holds.
- **THEN** The route answers 202, the fake tier holds no entry of that issue, and the fake cluster
  holds one `roadmap-sweep` Workflow.

### Requirement: Own-write deliveries remove the cached issue and create no Workflow
When `roadmap_consumer` refuses a delivery as an own write of the App bot, it SHALL remove the
cached issue entry of the issue of the payload when the payload carries an issue with a number, and
SHALL write no cached issue record from the payload. It SHALL still return
`CONST_SERVICE_STATUS_OWN_WRITE`, count outcome `self`, make no GitHub request, and create no
Workflow.

#### Scenario: A newer own-write issue webhook removes the brain entry
- **WHEN** `valkey-devops` holds a complete entry of an issue of a public repository, and an
  App-bot `issues` webhook arrives for that issue with a newer `updated_at`
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, counts outcome
  `self`, creates no Workflow, and `valkey-devops` holds no entry of that issue

#### Scenario: An own-write comment webhook removes the brain entry
- **WHEN** `valkey-devops` holds an entry of an issue of a public repository, and an App-bot
  `issue_comment` webhook arrives for that issue
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, creates no Workflow,
  and `valkey-devops` holds no entry of that issue

#### Scenario: An own-write webhook that carries no issue
- **WHEN** `valkey-devops` holds an entry of an issue of a public repository, and an App-bot
  `pull_request` webhook arrives whose payload holds no issue
- **THEN** the route answers HTTP 200 with `{"status": "ignored_own_write"}`, creates no Workflow,
  and `valkey-devops` keeps the entry
