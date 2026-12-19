# Proposal

## Why

#10698: the alert `PintRuleProblem` fires for the rule `RoadmapServiceStateUnkept` with the reporter `promql/series`, because Prometheus holds no series `devops_cli_service_state_unkept{job="roadmap-service"}`. The gauge is set only by `keep_state_record` after a write of a state record (`src/devops_cli/server/service.py:234-251`), and the one caller of that function is the ledger of failed rounds (`src/devops_cli/roadmap/run.py:2193`). A Service pod that writes no failed round therefore exports no series of the gauge. Where the roadmap state lives in the Valkey store (`k8s/devops/configmap.yaml:201-202` sets `roadmap.state.url`), the ledger record is never written at all: `FailureLedger.failed` and `FailureLedger.succeeded` return before `_keep_locked` when a state client is active (`src/devops_cli/roadmap/run.py:2075-2098`, `:2135-2142`), so the series never exists. The alert rule reads a series that the Service does not export.

## What Changes

- The Service sets `devops_cli_service_state_unkept` to 0 for each `StateRecord` when it starts, before it reads the state of its rows. A new function `prime_state_gauges` in `src/devops_cli/server/service.py` sets the gauge once for each member of `StateRecord`, and `ServiceManager.__init__` calls it after `prime_service_counters` (`src/devops_cli/server/service.py:996-1000`).
- `keep_state_record` keeps its behavior: 1 after a write error, 0 after the next write that works. A later write of a record replaces the 0 of its series.
- The change adds no `pint disable` comment, no entry of an allowlist, and no change to the alert rule, its expression or its `for` time.
- The Service's `/metrics` gains the series of the gauge before the first write of a record, so the change carries a spec delta for `roadmap-service-limits`. The requirement "The Service shows each state record that it could not write" says that the first write of a record creates its series and that a record never written has no series; the delta MODIFIES that requirement.
- The comments and the documents that state the same rule change: the comment on the metric name in `src/devops_cli/config/constants.py:2042-2043`, the metric list and the alert row of `docs/CLUSTER.md` (`:55`, `:167`), and the zero-series paragraph of `docs/TELEMETRY.md` (`:95-99`).
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-limits`: the requirement "The Service shows each state record that it could not write" changes from "the first write of a record creates its series, and a record that was never written has no series" to "the Service sets the gauge to 0 for each `StateRecord` when it starts, so each series exists before the first write of its record".

## Impact

- Source: `src/devops_cli/server/service.py` (`prime_state_gauges`, its call in `ServiceManager.__init__`, the docstrings of `StateRecord` and `keep_state_record`), `src/devops_cli/config/constants.py` (the comment on `CONST_SERVICE_METRIC_STATE_UNKEPT`).
- Tests: `tests/server/test_service_state_unkept.py`.
- Documents: `docs/CLUSTER.md`, `docs/TELEMETRY.md`.
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, to the promtool fixture `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, to a setting, to a manifest or to a dependency. One more series on the `/metrics` of a Service pod, which stays inside the series budget of `docs/TELEMETRY.md`.

## Feasibility

**Premise verdict:** holds

- The set of records is one member. `uv run python -c "from devops_cli.server.service import StateRecord; print(len(list(StateRecord)), list(StateRecord))"` prints `1 [<StateRecord.LEDGER: 'ledger'>]`. `grep -rn "keep_state_record(" src/ tests/` returns one call, `src/devops_cli/roadmap/run.py:2193`, so `ledger` is the one record that the Service writes.
- A probe of this checkout builds a `ServiceManager` as `_manager` of `tests/telemetry/test_service_counter_series.py:46-61` builds it, then reads the registry: `get_sample_value("devops_cli_service_state_unkept", {"record": "ledger"})` prints `None`, `export_prometheus_text()` holds no `state_unkept` line, and `get_sample_value("devops_cli_service_round_failures_total", {"repo": "example/app", "lane": "metrics"})` prints `0.0`. The primed counters of the same manager hold their zero series, so the gauge alone is absent at Service start.
- The gauge has one writer: `GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_STATE_UNKEPT, ...)` at `src/devops_cli/server/service.py:251`, inside `keep_state_record`. `keep_state_record` runs only from `FailureLedger._keep_locked` (`src/devops_cli/roadmap/run.py:2186-2195`), and `grep -n "_keep_locked()" src/devops_cli/roadmap/run.py` returns the two calls at `:2108` and `:2144`, each in the branch that runs only when `_active_client()` is `None` (`:2075-2098`, `:2135-2142`). `k8s/devops/configmap.yaml:201-202` sets `roadmap.state.url` to the `valkey-roadmap` store, so the deployed Service has an active state client and calls `keep_state_record` never.
- The alert rule reads the gauge once: `expr: max by (record) (devops_cli_service_state_unkept{job="roadmap-service"}) > 0` at `k8s/devops/monitoring/prometheus-rules-values.yaml:333`. `grep -rn "devops_cli_service_state_unkept" k8s/` returns that one expression, so the rule count that reads the gauge is 1. A series at 0 makes that expression return no sample, and the series exists for `promql/series`.
- The finding has the severity `bug`: the open alert issue #10668 records the `PintRuleProblem` alert for the rule `RoadmapServiceStateUnkept` with the reporter `promql/series` and the text "pint has reported a problem of severity bug or fatal". The 2026-12-19 run of #10698 names the same rule and the same reporter. This checkout holds no Prometheus credential, so the plan reads no live `pint_problem` series and does not re-measure the live finding.
- `GLOBAL_METRICS.set_gauge` creates the series of a label set with the value it sets (`src/devops_cli/telemetry/metrics.py:113-126`), as `keep_state_record` already does with `{"record": kind}`. No new helper is necessary.
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check of #10698 records the verdict `none`: no maintained tool initializes a project-specific gauge of this exporter at Service start. The change builds no tool. It calls the existing `GLOBAL_METRICS.set_gauge` (`src/devops_cli/telemetry/metrics.py:113-126`) once for each `StateRecord`, as `keep_state_record` already does for the same gauge.

Cost to build, keep and fix the code: about 2,000 tokens to build, about 500 tokens to keep, about 1,000 tokens to fix, and about 30 minutes elapsed. Internal code deleted: none.
