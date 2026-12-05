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
The kubectl fallback MUST refuse a metric query with a `KubernetesLoggingError` whose message names `loki.url`.

#### Scenario: Metric query with no Loki URL
- **WHEN** a metric query runs with no `loki.url` and no `--loki-url`
- **THEN** `execute_logql_metrics_query` raises `KubernetesLoggingError` naming `loki.url` and stating the fallback cannot run a metric query
