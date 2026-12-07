# Tasks

## 1. The traffic hold (behavior)

- [x] 1.1 Write the failing tests in `tests/github/test_github_metrics.py`: 2 rounds in one hour read `repos/<repo>` and each traffic endpoint once and give equal reports; a round after the hour reads again; a failed read of the repository is not held.
  - Verification: `$ uv run pytest tests/github/test_github_metrics.py -q`
- [x] 1.2 Hold the complete read of `get_repository_traffic_metrics` in a `TTLCache` of 1 hour, add `repo_id` to `TrafficSummaryMetric`, and register `reset_traffic_reads` in `tests/conftest.py`.
  - Verification: `$ uv run pytest tests/github/test_github_metrics.py -q`

## 2. The delivery list (behavior)

- [x] 2.1 Write the failing tests in `tests/github/test_hook_deliveries.py`: 2 repositories in one interval send 1 list request and no detail request; the hold ends after 13 minutes; an earlier start reads again; an id of 0 is refused.
  - Verification: `$ uv run pytest tests/github/test_hook_deliveries.py -q`
- [x] 2.2 Hold the list for 13 minutes, find the repository from `repository_id`, delete the detail read, and pass `report.traffic.repo_id` from the metrics row.
  - Verification: `$ uv run pytest tests/github/test_hook_deliveries.py tests/roadmap/test_roadmap_run_metrics.py -q`

## 3. The documents (documents)

- [x] 3.1 Give `docs/CLUSTER.md` step 12 the 24-hour status `none` check with the limit 15 in place of the band of 222 to 305, and state the delivery list reads.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 4118-metrics-row-traffic-hourly-cache --strict`

Pending an agent: 24 hours after the first rollout, with the watched repositories unchanged, run `uv run devops prometheus query --time <time> 'sum(increase(devops_cli_github_requests_total{job="roadmap-service", row="metrics", status="none"}[24h])) / 24 / count(count by (repo) (increase(devops_cli_github_requests_total{job="roadmap-service", row="metrics"}[24h]) > 0))'`, expect a value below 15, and comment the value and the date on #4118.
