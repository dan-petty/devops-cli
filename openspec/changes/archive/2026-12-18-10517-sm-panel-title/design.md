# Design

## Context

`dashboard_targets` in `src/devops_cli/prometheus/dashboard_queries.py` matches a case by `(panel title, refId)`.

## Decision

The case file names the title as the dashboard writes it.

## Rejected alternatives

- Match titles without regard to case in `dashboard_targets`. The function also serves the product dashboards through `tests/prometheus/test_dashboard_queries.py`, where an exact title finds a stale case. It also keeps a case file that names a title that no dashboard holds, which the context of `openspec/config.yaml` calls a legacy mode.
