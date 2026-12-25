## MODIFIED Requirements

### Requirement: A product time series of one line for each label value shows 2 entities and Other
A Prometheus time series of the product dashboards with one line for each label value SHALL show the 2 entities with the largest size over the time range (queries A and B) and the rest as Other (query C). It SHALL rank them with `topk` over `sum_over_time` of a `[$__range:$__interval] @ end()` subquery. A Loki time series of one line for each label value SHALL use the mode `palette-classic`.

#### Scenario: The queries of a ranked panel
- **WHEN** promtool evaluates the panel "Rounds: service rounds per hour by row and result" on fixture series of sweep pods with four row and result pairs at 372, 48, 28 and 0 rounds per hour
- **THEN** query A gives intake ok at 372, query B gives refine ok at 48, and query C gives Other at 28

#### Scenario: Each case reads its panel query
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs
- **THEN** the expression of each case is the query of its panel and refId
