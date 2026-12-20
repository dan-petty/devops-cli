# Proposal

## Why

#10779: the warning alert `PintRuleProblem` fires for the rule `RoadmapServiceDecisionFallbackHigh`, whose expression reads `devops_cli_decision_point_total{job=~"roadmap-service|roadmap-.+", resolver="fallback"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:931-945`). A resolver chain sends the first sample of a label set only when a decision of that label set resolves (`src/devops_cli/roadmap/decision_point.py:426-435`), so after the Service pod starts, Prometheus holds no series of the selector and `pint` reports `promql/series` with severity `bug`; `PintRuleProblem` fires for `bug` and `fatal` only.

Cause: the Service sends no sample of `devops_cli_decision_point_total` for a label set until a decision of that label set resolves, so the series does not exist when `pint` checks the rule.

## What Changes

- The Service sends a zero sample of `devops_cli_decision_point_total` for each label set that the registered decision points can count, when it starts and before the process resolves any decision point. A new function `prime_decision_point_counters(registry)` in `src/devops_cli/roadmap/decision_point.py` calls `prime_counter` (`src/devops_cli/telemetry/instruments.py:1359-1372`) with the label sets of each point of `registry.series()`, and `ServiceManager.__init__` calls it after `prime_state_gauges()` (`src/devops_cli/server/service.py:1011`).
- The label sets come only from the registry: 10 points and 104 label sets in all, 23 of them with the resolver `fallback`, and the bound is `CONST_ROADMAP_DECISION_POINT_MAX_SERIES` = 128. A decision then adds to the primed series and needs no new series.
- The description of `devops_cli_decision_point_total` and the zero-series paragraph of `src/devops_cli/docs/generator.py` state the zero sample at Service start, and `docs/TELEMETRY.md` is regenerated from them.
- The spec of `decision-workflows` changes: the requirements "No decision model configured means today's behavior" and "One bounded metric counts the decisions" say that such a point counts no decision, because the Service sends the zero series of every registered label set at start, and a new requirement fixes that start to the registry.
- The change adds no `pint disable` comment, no allowlist entry, and no change to the alert rule, its expression or its `for` time. The Service's behavior as a consumer observes it changes: the counter has series before its first decision, so the change carries the spec delta above.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `decision-workflows`: the requirements "No decision model configured means today's behavior" and "One bounded metric counts the decisions" change from "write no metric series" and "write no series" to "count no decision", and the new requirement "The decision counter series exist when the Service starts" fixes the label sets of the Service start to the registry.

## Impact

- Source: `src/devops_cli/roadmap/decision_point.py` (`prime_decision_point_counters`, its import of `prime_counter` and its entry in `__all__`), `src/devops_cli/server/service.py` (the call in `ServiceManager.__init__`), `src/devops_cli/telemetry/instruments.py` (the description of `DECISION_POINT_TOTAL`), `src/devops_cli/docs/generator.py` (the zero-series paragraph).
- Tests: `tests/roadmap/test_roadmap_decision_point.py`, a new `tests/server/test_service_decision_point_series.py`, and the existing tests of a Service manager that read the OTLP export.
- Documents: `docs/TELEMETRY.md` (generated).
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, to the promtool fixture `tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml`, to a setting, to a manifest or to a dependency. The 104 series of the counter are inside the bound of 128 that the registry already enforces.

## Feasibility

**Premise verdict:** holds

- The set is the 10 registered decision points: `uv run python -c "from devops_cli.roadmap.decision_registry import REGISTRY; print(len(REGISTRY.names), REGISTRY.series_count, sum(1 for n in REGISTRY.names for s in REGISTRY.point(n).series() if s[1]=='fallback'))"` prints `10 104 23`. The 104 label sets are the 10 `point` values with the resolvers of each point across the modes `shadow`, `on` and, for the three soft-cap points, `rule`; 23 of them carry the resolver `fallback`, and each point has at least one. The bound `CONST_ROADMAP_DECISION_POINT_MAX_SERIES` is 128 (`src/devops_cli/config/constants.py:4940-4944`).
- `devops_cli_decision_point_total` has one writer: `emit(DECISION_POINT_TOTAL, 1, {...})` at `src/devops_cli/roadmap/decision_point.py:426-435` inside `ResolverChain._counted`. `grep -rn "DECISION_POINT_TOTAL" src/devops_cli --include="*.py"` returns only its declaration and instrument table in `src/devops_cli/telemetry/instruments.py`, and the import and the one `emit` in `decision_point.py`. Nothing primes it, so a label set has no series until a decision of that label set resolves.
- The alert rule reads that selector: `k8s/devops/monitoring/prometheus-rules-values.yaml:931-941` gives `RoadmapServiceDecisionFallbackHigh` with `sum by (point) (increase(devops_cli_decision_point_total{job=~"roadmap-service|roadmap-.+", resolver="fallback"}[1h]))` and the denominator with `job=~"roadmap-service|roadmap-.+"`. The Service Deployment sets `OTEL_SERVICE_NAME` to `roadmap-service` (`k8s/devops/roadmap-service/deployment.yaml:160-161`), which the selector matches.
- The Service is the only long-running process that carries the job label `roadmap-service`: the Deployment runs `args: serve --service` (`k8s/devops/roadmap-service/deployment.yaml:77-79`), `devops_cli.server.service` builds `ServiceManager` in one place, `run_service` (`src/devops_cli/server/service.py:1644`), and `ServiceManager.__init__` already primes the Service counters with `prime_service_counters` and `prime_state_gauges` (`src/devops_cli/server/service.py:1006-1011`). Decision points of the `roadmap-service` job write their series from this same process (`tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml:12-32` gives `devops_cli_decision_point_total{job="roadmap-service", ...}`).
- `prime_counter(instrument, label_sets)` sends a zero sample for each label set and flushes (`src/devops_cli/telemetry/instruments.py:1359-1372`), and a later `emit` of the same label set adds to the primed series. A probe of this checkout with the `FakeCollector` of `tests/support/fakes/otlp.py:341-362` runs `prime_counter(DECISION_POINT_TOTAL, [labels])` then `emit(DECISION_POINT_TOTAL, 1, labels)` and prints `points: [(<labels>, 0.0), (<labels>, 1.0)]`; the test `tests/telemetry/test_telemetry_instruments.py:1073-1090` asserts the same for `COMMAND_TOTAL`.
- `pint` 0.90.0 (`pint version` prints `0.90.0 (revision: ed2d8fafcee74d9dd23872adbfba5f9ce1efc506)`) reports `promql/series` from three queries. A probe with a local HTTP server that answers the Prometheus API and a rule that reads `probe_metric{job=~"roadmap-service|roadmap-.+", resolver="fallback"}` shows: `pint` posts the instant query `count(\nprobe_metric{job=~"roadmap-service|roadmap-.+",resolver="fallback"}\n)`; a non-empty result gives no problem; an empty result makes it post `POST /api/v1/query_range` for `count(\nprobe_metric\n)` over 1 week, and a sample in that week gives the severity `warning` ("only sometimes present"), while no sample gives `Bug` ("didn't have any series ... in the last 1w"). The severity mapping is the one the archived change `openspec/changes/archive/2026-12-16-10049-warning-alert-pintruleproblem/design.md` records: `PintRuleProblem` fires for `bug` and `fatal` only.
- The zero sample of a label set is one point of its OTel stream. `docs/TELEMETRY.md:75-78` and the comment at `k8s/devops/monitoring/prometheus-rules-values.yaml:64-70` record that a stream with no delta for `max_stale` (`1h`) starts again from zero and holds no new point; the OTel SDK `_SumAggregation.collect` returns `None` while no new measurement arrives (`opentelemetry.sdk.metrics._internal.aggregation._SumAggregation.collect`). So the series is in an instant query for the Prometheus lookback delta (5 min) after each Service start, and within the 1 week window of `pint` while a release or a decision happens in that week. The Service pod restarts at each release of the devops-cli image, and the issue timeline holds 5 releases between 2026-12-15 and 2026-12-17.
- This checkout holds no Prometheus credential, so the plan reads no live `pint_problem` series: the alert state is the one that the run that started this task reports. The post-merge agent check of `tasks.md` reads the series and the problem after the release.
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check of #10779 records the verdict `none`: no maintained tool initializes a project-specific Prometheus counter of this exporter at Service start. The change builds no tool. It calls the existing `prime_counter` (`src/devops_cli/telemetry/instruments.py:1359-1372`), which `devops_cli_command_total` and `devops_cli_brain_task_runs_total` already use to send a zero sample before the first count. Internal code deleted: none. Cost to build, keep and fix the code: about 2,000 tokens to build, about 500 tokens to keep, about 1,000 tokens to fix, and about 30 minutes elapsed.
