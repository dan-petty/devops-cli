# k8s-logs-metrics Specification

## Purpose

Execute instant LogQL metric queries via `devops k8s logs --metrics`, format vector series labels and values cleanly, and refuse the kubectl fallback with a `loki.url` error (`#5486`).

## Requirements

### Requirement: Metric query uses instant endpoint
`devops k8s logs --metrics` SHALL send each LogQL metric query to `/loki/api/v1/query` as an instant query with no `limit` parameter.

#### Scenario: Instant query request
- **WHEN** a metric query runs with `--metrics` and `loki.url` set against Loki
- **THEN** Loki receives a GET to `/loki/api/v1/query` with `query` and no `limit` parameter

### Requirement: Metric series output
The metric mode SHALL print each returned series with its label set and its value.

#### Scenario: Two metric series
- **WHEN** Loki returns two vector series with labels `reason="Pulled"` and `reason="Failed"` and values `3` and `1`
- **THEN** the command prints one row for each series with its labels and value

### Requirement: Stream query output
A stream query SHALL keep its current output when `--metrics` is absent.

#### Scenario: Stream query unchanged
- **WHEN** a stream query runs against Loki without `--metrics`
- **THEN** the command queries `/loki/api/v1/query_range` and prints the same entries in order

### Requirement: Fallback refusal

The kubectl fallback MUST refuse a metric query with a `KubernetesLoggingError` whose message names `loki.url` and `grafana.url`.

#### Scenario: Metric query with no Loki URL
- **WHEN** a metric query runs with no `loki.url`, no `grafana.url` and no `--loki-url`
- **THEN** `execute_logql_metrics_query` raises `KubernetesLoggingError` naming `loki.url` and `grafana.url` and stating the fallback cannot run a metric query

### Requirement: The Grafana proxy route of a metric query

When `--loki-url` and `loki.url` are unset and `grafana.url` is set, `devops k8s logs --metrics` SHALL send `GET <grafana.url>/api/datasources/proxy/uid/<uid>/loki/api/v1/query` with the Grafana auth header, where `<uid>` is the uid of the one Loki datasource of that Grafana, and SHALL parse the answer as an instant vector answer.

#### Scenario: A metric query through the Grafana proxy
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, the Grafana holds one Loki datasource with uid `loki-1`, and `devops k8s logs --metrics -q 'count_over_time({app="web"}[1h])'` runs
- **THEN** the query request is `GET http://grafana.example.com:3000/api/datasources/proxy/uid/loki-1/loki/api/v1/query`, it carries `Authorization: Bearer <the Grafana token>`, and it holds no `limit` parameter
