# roadmap-read-api Specification

## Purpose

Cluster-private read-only HTTP API at `/api/v1/roadmap/` served by the roadmap Service over `valkey-roadmap` with named SHA-256 bearer tokens, cursor pagination, OpenAPI snapshot, and NetworkPolicy isolation (ADR 0029, #4586).

## Requirements

### Requirement: Read-only roadmap API routes and envelope
The roadmap Service SHALL serve `GET /api/v1/roadmap/health`, `/repos`, `/repos/{owner}/{name}/items`, `/repos/{owner}/{name}/items/{number}`, `/claims`, `/budgets`, and `/openapi.json` exclusively through `ValkeyReader`, returning `as_of`, `links`, and one data field with zero write routes.

#### Scenario: Authenticated read routes answer with envelope and reject POST
- **WHEN** a test client sends GET with a valid `cli` bearer token to each route and POST to `/api/v1/roadmap/repos`
- **THEN** each GET answers 200 with `as_of`, `links`, and its data field, and POST answers 405

### Requirement: Constant-time SHA-256 named bearer tokens and telemetry
`service.api.tokens` SHALL parse a JSON token map from `DEVOPS_CLI_SERVICE_API_TOKENS`. Every data route MUST compare SHA-256 digests with `hmac.compare_digest`, reject invalid or missing tokens with 401, record `token.name` as a span attribute, and never log a token value.

#### Scenario: Wrong token calls compare_digest per stored token and valid token tags span
- **WHEN** a request presents an unknown token or the valid `grafana` token
- **THEN** the unknown token calls `hmac.compare_digest` once per stored digest and returns 401, and the valid token records `token.name=grafana` on the span without logging the token value

### Requirement: Cursor paging, 503 degradation, and OpenAPI snapshot
List routes SHALL default `limit` to 50, cap at 100 (refusing 101 with 422), and page via opaque cursors. When `ValkeyReader` fails, data routes MUST return 503 and `/health` MUST report `status: "down"`. `/api/v1/roadmap/openapi.json` SHALL match `docs/roadmap/service-api.openapi.json` with webhooks and probes excluded, and `/docs` and `/redoc` MUST return 404.

#### Scenario: Paging, Valkey outage, and OpenAPI schema checks
- **WHEN** tested with 60 repos, `limit=101`, a failing `ValkeyReader`, and schema inspection
- **THEN** repos page 50 then 10, `limit=101` returns 422, outage gives 503 on data routes and `down` on `/health`, `/docs` and `/redoc` return 404, and OpenAPI matches the committed snapshot

### Requirement: Cluster secret declaration, NetworkPolicy, and optional pod env
`CLUSTER_SECRETS` SHALL declare `DEVOPS_CLI_SERVICE_API_TOKENS` in `devops/devops-cli` as a `DerivedSource` over generated `urlsafe(32)` keyring inputs `roadmap_api_token_grafana`, `roadmap_api_token_startpage`, and `roadmap_api_token_cli` with no Secret in other namespaces. Deployment `roadmap-service` SHALL mount it via optional `secretKeyRef`, and `roadmap-service-ingress` SHALL admit TCP 8000 from Grafana in `monitoring` and from `startpage`.

#### Scenario: Push plan and Kubernetes manifest checks pass
- **WHEN** `plan_push` runs with an empty keyring and `kube-linter` and `kubeconform` validate the manifests
- **THEN** `DEVOPS_CLI_SERVICE_API_TOKENS` builds valid JSON for `grafana`, `startpage`, and `cli` in `devops/devops-cli` only, and both manifest validators exit 0

### Requirement: Run routes
The roadmap Service SHALL serve `GET /api/v1/roadmap/runs`, newest run first, with the filters `repo`, `item`, `row` and `since`, the cursor and the limit of the other list routes, and `GET /api/v1/roadmap/runs/{run_id}` with the required query `repo`. Both routes SHALL use the token check and `ValkeyReader`. Each served record SHALL hold `repo` and, when `grafana.url` is set, a Tempo link and a Loki link that select the Job name and the time window of the run.

#### Scenario: A client lists and reads runs
- **WHEN** a client with a valid token lists the stage runs of item 42, then reads a known and an unknown run id
- **THEN** the list holds only those runs with the newest first, the known id answers 200 with its links, and the unknown id answers 404
