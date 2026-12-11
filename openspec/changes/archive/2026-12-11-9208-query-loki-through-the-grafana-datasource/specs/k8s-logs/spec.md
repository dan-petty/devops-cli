# Spec Delta

## ADDED Requirements

### Requirement: The Grafana proxy route of a log query

When `--loki-url` and `loki.url` are unset and `grafana.url` is set, `devops k8s logs` SHALL send `GET <grafana.url>/api/datasources/proxy/uid/<uid>/loki/api/v1/query_range` with the Grafana auth header, where `<uid>` is the uid of the one Loki datasource of that Grafana. It SHALL parse the answer as it parses a Loki answer and SHALL report the source `loki`.

#### Scenario: A query through the Grafana proxy
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, the Grafana holds one Loki datasource with uid `loki-1`, and `devops k8s logs '{app="web"}'` runs
- **THEN** the requests are `GET http://grafana.example.com:3000/api/datasources` and `GET http://grafana.example.com:3000/api/datasources/proxy/uid/loki-1/loki/api/v1/query_range`, the second carries `Authorization: Bearer <the Grafana token>`, and the result source is `loki`

#### Scenario: A Grafana with no Loki datasource
- **WHEN** `grafana.url` is set, `loki.url` is unset, and the Grafana holds no datasource of type `loki`
- **THEN** the command exits with status 1, prints a message that names `loki.url`, and sends no query request

#### Scenario: A Grafana with two Loki datasources
- **WHEN** `grafana.url` is set, `loki.url` is unset, and the Grafana holds two datasources of type `loki`
- **THEN** the command exits with status 1, prints a message that names `loki.url`, and sends no query request

### Requirement: The dry-run plan of the Grafana route

`devops k8s logs --dry-run` SHALL plan the route that a run takes and SHALL send no request, so a plan of the Grafana route makes no datasource lookup. The planned target SHALL be the Grafana base URL with `/api/datasources/proxy/uid/<uid>/loki/api/v1/<path>`, where `<uid>` stands for the uid that a run looks up and `<path>` is `query_range` for a log query and `query` for a metric query.

#### Scenario: The plan of a log query
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, and `devops k8s logs -q '{namespace="devops"}' --dry-run` runs
- **THEN** the command sends no request and prints one `GET` plan whose target starts with `http://grafana.example.com:3000/api/datasources/proxy/uid/` and ends with `/loki/api/v1/query_range`

#### Scenario: The plan of a metric query
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, and `devops k8s logs --metrics -q 'count_over_time({app="web"}[1h])' --dry-run` runs
- **THEN** the command sends no request and prints one `GET` plan whose target starts with `http://grafana.example.com:3000/api/datasources/proxy/uid/` and ends with `/loki/api/v1/query`

### Requirement: The help of --loki-url names the Grafana route

The help of the option `--loki-url` SHALL name the `loki.url` setting and the Grafana datasource proxy route, and the generated page `docs/commands/k8s.md` SHALL hold that help.

#### Scenario: The help text
- **WHEN** `devops k8s logs --help` runs
- **THEN** the help of `--loki-url` names `loki.url` and the Grafana proxy route

#### Scenario: The generated page
- **WHEN** `uv run devops docs generate` runs and then `uv run devops docs check` runs
- **THEN** the second command exits 0, and `docs/commands/k8s.md` holds the help of `--loki-url`

## MODIFIED Requirements

### Requirement: The Loki address of a log query

A log query SHALL go to the first of these that is set: the option `--loki-url`, the setting `loki.url`, and then the Grafana datasource proxy of `grafana.url`. It SHALL fall back to `kubectl logs` with no HTTP request when none of the three is set. `devops k8s logs`, its `--dry-run` plan, the live log pane and the MCP tool `k8s_logs` SHALL use this route.

#### Scenario: The setting names the Loki
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** the request is `GET /loki/api/v1/query_range` to `example.com` on port 3100

#### Scenario: The option wins over the setting
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}' --loki-url http://192.0.2.1:3100` runs
- **THEN** the socket gets one dial, to `192.0.2.1` on port 3100, and `example.com` is not looked up

#### Scenario: The setting wins over the Grafana proxy
- **WHEN** `loki.url` is `http://example.com:3100`, `grafana.url` is `http://grafana.example.com:3000`, and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** the only request is `GET /loki/api/v1/query_range` to `example.com` on port 3100, and no request reaches `/api/datasources`

#### Scenario: The option wins over the setting and the Grafana proxy
- **WHEN** `--loki-url http://192.0.2.1:3100`, `loki.url` and `grafana.url` are all set
- **THEN** the only request is `GET /loki/api/v1/query_range` to `192.0.2.1` on port 3100

#### Scenario: No option and no setting
- **WHEN** `loki.url` and `grafana.url` are not set and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** `devops k8s logs` falls back to `kubectl logs` and sends no HTTP request

#### Scenario: The dry-run plan shows the setting
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}' --dry-run` runs
- **THEN** the plan holds one `GET` request whose target starts with `http://example.com:3100/loki/api/v1/query_range`, and the command sends no request

#### Scenario: The setting names a loopback or private host
- **WHEN** `loki.url` is `http://example.com:3100`, `ai.allow_private_network` is false, and `example.com` answers `127.0.0.1` or `192.0.2.10`
- **THEN** the socket dials that address

#### Scenario: The setting names a cloud metadata host
- **WHEN** `loki.url` is `http://example.com:3100` and `example.com` answers `169.254.169.254`
- **THEN** the query raises `SSRFBlockedError` and the socket gets no dial

### Requirement: Egress policy enforcement for Loki

A request to a Loki URL SHALL be issued through the HTTP entry point at the private egress level. A request to the Grafana datasource proxy SHALL be issued through the same entry point at the level that `devops grafana` uses, which is loopback and public addresses, and private addresses only when `ai.allow_private_network` is true.

#### Scenario: Loki connection uses private egress level
- **WHEN** `devops k8s logs` executes a query against a Loki URL
- **THEN** the HTTP request is dispatched through the entry point client at `EgressLevel.PRIVATE`

#### Scenario: The Grafana proxy refuses a private address without the flag
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, `ai.allow_private_network` is false, and `grafana.example.com` answers `192.0.2.10`
- **THEN** the query raises `SSRFBlockedError` and the socket gets no dial

#### Scenario: The Grafana proxy dials a private address with the flag
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, `ai.allow_private_network` is true, and `grafana.example.com` answers `192.0.2.10`
- **THEN** the socket dials `192.0.2.10`

### Requirement: Configured Loki URL resolution without a localhost default

`resolve_loki_url` SHALL return the explicit `loki_url` argument when set, else `loki.url`, and SHALL raise `KubernetesLoggingError` naming `loki.url` when neither is set. `DEFAULT_LOKI_URL` SHALL NOT be defined, and `execute_loki_query` SHALL declare `loki_url` without a default value. When no route is set, `execute_logql_query` SHALL use `execute_kubectl_logql` without making an HTTP request.

#### Scenario: Kubectl fallback without a Loki URL
- **WHEN** `execute_logql_query` runs with `{app="web", namespace="devops"}` and no `loki.url` setting
- **THEN** the result has source `k8s_fallback` and no HTTP request is sent

### Requirement: Selector without pod or label refused

The fallback SHALL raise `KubernetesLoggingError` before it runs kubectl when the selector has no `pod` and no label other than `namespace`.

#### Scenario: Namespace-only selector
- **WHEN** `execute_kubectl_logql` gets the query `{namespace="devops"}` with `limit=20`
- **THEN** it raises `KubernetesLoggingError` whose text names a pod, a pod label, `loki.url`, `grafana.url` and `--loki-url`, and the process fake records no call

### Requirement: The MCP tool k8s_logs publishes no Loki URL

The MCP tool `k8s_logs` SHALL publish `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`. Its LogQL query SHALL go to the configured Loki (`loki.url`), else through the Grafana datasource proxy of `grafana.url`, else fall back to `kubectl logs`. The path SHALL be `/loki/api/v1/query_range`. A call that gives `loki_url` SHALL fail and send no request, and `devops k8s logs` SHALL keep `--loki-url`.

#### Scenario: The tool schema
- **WHEN** an MCP client lists the tools
- **THEN** `k8s_logs` publishes `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`

#### Scenario: A call that gives a Loki URL
- **WHEN** a client calls `k8s_logs` with `loki_url` set to a loopback URL, or to a URL whose host answers a private address
- **THEN** the call fails and the socket gets no dial to that host
- **AND** the error holds no text from an answer of that host

#### Scenario: The default Loki
- **WHEN** a client calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` and `grafana.url` are not set
- **THEN** the tool falls back to `kubectl logs` and sends no HTTP request to `localhost:3100`

#### Scenario: A configured Loki
- **WHEN** a client calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` is `http://example.com:3100`
- **THEN** the tool sends `GET /loki/api/v1/query_range` with the query to `example.com` on port 3100

#### Scenario: A configured Loki and a call that gives a Loki URL
- **WHEN** `loki.url` is `http://example.com:3100` and a client calls `k8s_logs` with `loki_url` set to `http://127.0.0.1:3100`
- **THEN** the call fails and the socket gets no dial

#### Scenario: The command keeps its URL option
- **WHEN** `loki.url` is not set and `devops k8s logs '{app="web"}' --loki-url http://example.com:3100` runs
- **THEN** the command sends `GET /loki/api/v1/query_range` with the query to `example.com` on port 3100
