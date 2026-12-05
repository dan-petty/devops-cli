## ADDED Requirements

### Requirement: A fixed-color time series gives each series its own color
In a dashboard that is not an upstream copy, the Grafana linter SHALL report each query of a time series of the color mode `fixed` that draws 2 or more series when no color override (`byFrameRefID` or `byName`) names the query. It SHALL also report each such query whose legend names a label and whose expression has no `topk` of 1 or 2 over a window that `@ end()` or `@ start()` pins. A hidden query draws no series, and a panel that states no color is drawn in the Grafana default palette.

#### Scenario: Two series and one override
- **WHEN** the test lints a fixed-color time series with the queries p50 and p95 and a color override of query A only
- **THEN** the report holds one series color finding, for query B

#### Scenario: One line for each label value
- **WHEN** the test lints a fixed-color time series with the legend `{{job}}` and the query `sum by (job) (x)` with no color override, or with a color override and the query `sum by (job) (x)`, `topk(3, ...)`, `topk(1, ...)` with no `@ end()`, or `bottomk(1, ...)`
- **THEN** the report holds one finding for the query each time, and the finding with the override names `topk`

#### Scenario: The default palette and other panels
- **WHEN** the test lints a time series of the mode `palette-classic`, a time series that states no color, a stat and a bar gauge, each with two series
- **THEN** the report holds no series color finding

### Requirement: The product time series have the colors of the Service template
Each time series of the product dashboards under `k8s/devops/dashboards/` that draws 2 or more series SHALL give its data queries the color, dash and width of slots 1 to 3 of the Service template: `color.data.cat.1` solid, `color.data.cat.2` with the dash `[10, 10]` and `text` with the dash `[30, 3, 3]`, at 1.5 px. Each reference line SHALL have the dots `[0, 10]` at 1 px in its role color.

#### Scenario: The lint of the product dashboards
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** it reports no finding

### Requirement: A product time series of one line for each label value shows 2 entities and Other
A Prometheus time series of the product dashboards with one line for each label value SHALL show the 2 entities with the largest size over the time range (queries A and B) and the rest as Other (query C). It SHALL rank them with `topk` over `sum_over_time` of a `[$__range:$__interval] @ end()` subquery. A Loki time series of one line for each label value SHALL use the mode `palette-classic`.

#### Scenario: The queries of a ranked panel
- **WHEN** promtool evaluates the panel "Rounds: service rounds per hour by lane and result" on fixture series of four lane and result pairs at 372, 48, 28 and 0 rounds per hour
- **THEN** query A gives intake ok at 372, query B gives refine ok at 48, and query C gives Other at 28

#### Scenario: Each case reads its panel query
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs
- **THEN** the expression of each case is the query of its panel and refId
