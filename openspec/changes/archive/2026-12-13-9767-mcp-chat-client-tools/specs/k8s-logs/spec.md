## MODIFIED Requirements

### Requirement: The MCP tool k8s_logs publishes no Loki URL

The MCP tool `k8s_logs` of the stdio server SHALL publish `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`. Its LogQL query SHALL go to the configured Loki (`loki.url`), else through the Grafana datasource proxy of `grafana.url`, else fall back to `kubectl logs`. The path SHALL be `/loki/api/v1/query_range`. A call that gives `loki_url` SHALL fail and send no request, and `devops k8s logs` SHALL keep `--loki-url`.

#### Scenario: The tool schema
- **WHEN** an MCP client lists the tools of the stdio server
- **THEN** `k8s_logs` publishes `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`

#### Scenario: A call that gives a Loki URL
- **WHEN** a client of the stdio server calls `k8s_logs` with `loki_url` set to a loopback URL, or to a URL whose host answers a private address
- **THEN** the call fails and the socket gets no dial to that host
- **AND** the error holds no text from an answer of that host

#### Scenario: The default Loki
- **WHEN** a client of the stdio server calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` and `grafana.url` are not set
- **THEN** the tool falls back to `kubectl logs` and sends no HTTP request to `localhost:3100`

#### Scenario: A configured Loki
- **WHEN** a client of the stdio server calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` is `http://example.com:3100`
- **THEN** the tool sends `GET /loki/api/v1/query_range` with the query to `example.com` on port 3100

#### Scenario: A configured Loki and a call that gives a Loki URL
- **WHEN** `loki.url` is `http://example.com:3100` and a client of the stdio server calls `k8s_logs` with `loki_url` set to `http://127.0.0.1:3100`
- **THEN** the call fails and the socket gets no dial

#### Scenario: The command keeps its URL option
- **WHEN** `loki.url` is not set and `devops k8s logs '{app="web"}' --loki-url http://example.com:3100` runs
- **THEN** the command sends `GET /loki/api/v1/query_range` with the query to `example.com` on port 3100
