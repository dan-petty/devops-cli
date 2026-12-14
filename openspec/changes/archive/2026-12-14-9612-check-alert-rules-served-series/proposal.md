# Proposal: #9612

## Why

The module docstring of `tests/prometheus/test_k8s_monitoring_alerting.py` says that an alert expression may name only a series in `SERVED_SERIES`. No test enforces this on the real product rules: `_unserved` runs only on three literal expressions, so a rule over a series that nothing serves passes the suite.

## What Changes

- Add `_unserved_in_rules` to `tests/prometheus/test_k8s_monitoring_alerting.py` and test every expression of every product rule group against `SERVED_SERIES`.
- Add each missing served series (the `devops_cli_brain_*` counters, `devops_cli_roadmap_issue_branches`, the Loki ruler `*:sum1m` / `*:count1m` inputs, and the recorded `devops_cli:job_*` series) to `SERVED_SERIES` with a comment naming what serves it, taking names from `Instrument` constants where one exists.
- Add tests that `_unserved_in_rules` catches an unlisted series and that every recorded series of the product rule files is listed in `SERVED_SERIES`.
- Update the module docstring to name recording rule groups and the Loki ruler alongside scrapes and the OpenTelemetry collector.

## Capabilities

- `product-monitoring-content`: enforce that every product rule expression selects only series listed in `SERVED_SERIES`, and that every recorded product series is listed.

## Impact

- `tests/prometheus/test_k8s_monitoring_alerting.py` only. No runtime or manifest behavior changes.

## Feasibility

Verified by running `_unserved` over every expression of `k8s/devops/monitoring/prometheus-rules-values.yaml`: the missing served series are the `BRAIN_*` instruments, `ROADMAP_ISSUE_BRANCHES`, the Loki ruler `*:sum1m` / `*:count1m` series in `k8s/devops/monitoring/loki-rules-values.yaml`, and the recorded `roadmap-job-grades` series.

## Existing Tool Considered

`pint` (`https://github.com/cloudflare/pint`) is already in use in this repository, but its `promql/series` check queries a live Prometheus server rather than checking the offline `SERVED_SERIES` allowlist in pytest.
