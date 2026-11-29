## MODIFIED Requirements

### Requirement: The MCP tool k8s_logs publishes no Loki URL
The MCP tool `k8s_logs` SHALL publish `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url` parameter. Its LogQL query SHALL go to the configured Loki (`loki.url`), or fall back to `kubectl logs` when `loki.url` is not set. The request path SHALL be `/loki/api/v1/query_range`. A call that gives `loki_url` SHALL fail and send no request, and `devops k8s logs` SHALL keep `--loki-url`.

#### Scenario: The tool schema
- **WHEN** an MCP client lists the tools
- **THEN** `k8s_logs` publishes `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`

#### Scenario: A call that gives a Loki URL
- **WHEN** a client calls `k8s_logs` with `loki_url` set to a loopback URL, or to a URL whose host answers a private address
- **THEN** the call fails and the socket gets no dial to that host
- **AND** the error holds no text from an answer of that host

#### Scenario: The default Loki
- **WHEN** a client calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` is not set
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

### Requirement: The Loki address of a log query
A log query SHALL go to the first of these that is set: the option `--loki-url` and the setting `loki.url`, or fall back to `kubectl logs` with no HTTP request when neither is set. `devops k8s logs`, its `--dry-run` plan, the live log pane and the MCP tool `k8s_logs` SHALL use this address when configured. The client SHALL dial it at the private egress level, whatever `ai.allow_private_network` says.

#### Scenario: The setting names the Loki
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** the request is `GET /loki/api/v1/query_range` to `example.com` on port 3100

#### Scenario: The option wins over the setting
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}' --loki-url http://192.0.2.1:3100` runs
- **THEN** the socket gets one dial, to `192.0.2.1` on port 3100, and `example.com` is not looked up

#### Scenario: No option and no setting
- **WHEN** `loki.url` is not set and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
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

## ADDED Requirements

### Requirement: Configured Loki URL resolution without a localhost default
`resolve_loki_url` SHALL return the explicit `loki_url` argument when set, else `loki.url`, and SHALL raise `KubernetesLoggingError` naming `loki.url` when neither is set. `DEFAULT_LOKI_URL` SHALL NOT be defined, and `execute_loki_query` SHALL declare `loki_url` without a default value. When no URL is set, `execute_logql_query` SHALL use `execute_kubectl_logql` without making HTTP requests.

#### Scenario: Kubectl fallback without a Loki URL
- **WHEN** `execute_logql_query` runs with `{namespace="devops"}` and no `loki.url` setting
- **THEN** the result has source `k8s_fallback` and no HTTP request is sent
