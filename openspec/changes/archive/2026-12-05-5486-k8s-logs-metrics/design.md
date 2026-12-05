# Design

## Decisions

- **Explicit `--metrics` option on `devops k8s logs`**: Keeps stream query behavior untouched and avoids fragile expression heuristics to tell stream queries from metric queries.
- **Reuse `query_loki_metrics` and `PrometheusQueryResult` formatting**: Avoids duplicating HTTP retry/egress logic and matches `devops prometheus query` tabular label/value display as well as `--format json`.
- **Fail fast when Loki URL is absent**: The kubectl fallback reads stream lines only and cannot evaluate instant LogQL metric vectors, so `execute_logql_metrics_query` raises `KubernetesLoggingError` naming `loki.url`.

## Rejected alternatives

- **Sibling subcommand (`devops k8s logs metrics`)**: Duplicates option declarations (`--query`, `--loki-url`, `--format`, `--dry-run`) and documentation.
- **Auto-detecting metric queries**: Regular-expression detection over LogQL pipelines is brittle across arbitrary `| unwrap` / `sum by` compositions.
- **Estimating metrics from `kubectl logs`**: Returns partial container lines rather than an instant vector across the cluster.
