# Design: Steward Rows Monitoring (#4822)

- **Dashboard panels**: Added under a `Steward Rows` row in `k8s/devops/dashboards/roadmap-pipeline.json`.
  - `Steward Inbox by Kind` (`bargauge`, instant): `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items{job=~"$job",repo=~"$repo"}[1h]))`
  - `Steward Row Runs by Result` (`timeseries`, lines): `sum by (row, result) (increase(devops_cli_service_jobs_total{job=~"$job",repo=~"$repo",row=~"resolve|split"}[$__interval]))`
  - `Steward Row Spend` (`bargauge`, instant, `currencyUSD`): `sum by (row) (increase(devops_cli_ai_spend_usd_total{job=~"$job",row=~"resolve|split"}[$__range]))`
  - `Steward Useful Share` (`stat`, instant, `percentunit`): `(sum(increase(devops_cli_roadmap_resolve_useful_total{job=~"$job",useful="true"}[$__range])) or sum(increase(devops_cli_roadmap_resolve_useful_total{job=~"$job"}[$__range])) * 0) / clamp_min(sum(increase(devops_cli_roadmap_resolve_useful_total{job=~"$job"}[$__range])), 1)`
- **Alert group `roadmap-stewards`**:
  - `RoadmapStewardSpendDailyHigh`: `sum(increase(devops_cli_ai_spend_usd_total{row=~"resolve|split"}[24h])) > 1` with `severity: warning`, `for: 0m`.
  - `RoadmapResolveNoSuccess`: `sum by (repo) (increase(devops_cli_service_jobs_total{row="resolve"}[8h])) > 0 unless on (repo) sum by (repo) (increase(devops_cli_service_jobs_total{row="resolve", result="success"}[8h])) > 0` with `severity: warning`, `for: 0m`.
- Split threshold gauges and split no-success alerts remain deferred (#8381, #8382), and `#4813` (`group`) is excluded as closed not planned.
