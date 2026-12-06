# Proposal: #8457

## Why
`devops prometheus query-range` and `devops prometheus analyze` ignored RFC 3339 / Unix timestamp semantics on `--start` and forwarded relative `--end` strings unparsed (`end=1h` or `end=now`), causing HTTP 400 errors or silent 0-second durations that disagreed with `--dry-run`.

## What Changes
Add `parse_time_option` and `format_unix_timestamp` in `src/devops_cli/prometheus/client.py`, wire both into `query_range` and `analyze` (and `--dry-run`) in `src/devops_cli/commands/prometheus.py`, add `ERRORS.prometheus.invalid_time_option` and update `HELP.prometheus.start_time`/`end_time`, regenerate `docs/commands/prometheus.md` and `docs/ERRORS.md`, and add tests in `tests/commands/test_prometheus.py` and `tests/prometheus/test_prometheus_client.py`. Keep `parse_duration` unchanged for its other callers.

## Capabilities
- `monitoring-api-commands`

## Impact
Both live and `--dry-run` invocations of `devops prometheus query-range` and `analyze` accept relative durations, non-negative Unix timestamps, and offset-aware RFC 3339 strings consistently, failing with exit code 2 before any HTTP request on invalid values.

## Feasibility
Confirmed against `src/devops_cli/prometheus/client.py`, `src/devops_cli/commands/prometheus.py`, and existing callers `src/devops_cli/grafana/pipeline_dashboard.py` and `src/devops_cli/prometheus/dashboard_queries.py`.

## Existing Tool Considered
Alternatives check recorded `none`: searches returned only full Prometheus query clients or duration-only parsers; `parse_duration` and stdlib `datetime.fromisoformat` cover all three forms cleanly.
