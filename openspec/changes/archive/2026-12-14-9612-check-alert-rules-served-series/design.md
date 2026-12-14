# Design: #9612

## Context

`tests/prometheus/test_k8s_monitoring_alerting.py` holds `SERVED_SERIES` and `_unserved`, which parses PromQL expressions to find metric selectors absent from `SERVED_SERIES`. Previously only three literal expressions were checked.

## Goals / Non-Goals

- **Goals**: Check every expression of every group of every product rule file against `SERVED_SERIES`; ensure every `record` name in the product rule files is explicitly listed in `SERVED_SERIES` with its source; take metric names from `Instrument` constants where available; update the module docstring.
- **Non-Goals**: Do not query a live Prometheus server in unit tests; do not derive recorded names dynamically from the YAML under test.

## Decisions

- **Helper `_unserved_in_rules(groups)`**: Iterates over each rule in each group and returns `(group_name, rule_name, expr, unserved)` entries whenever `_unserved(expr)` is non-empty.
- **Explicit allowlist entries**: Keep `SERVED_SERIES` explicit with comments naming each source (scrape, OpenTelemetry collector, Prometheus recording rule group, or Loki ruler remote-write) so a broken or orphaned rule fails the check.
