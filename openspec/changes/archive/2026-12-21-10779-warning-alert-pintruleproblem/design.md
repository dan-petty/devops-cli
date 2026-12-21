# Design

## Context

See `proposal.md` - Why. The counter `devops_cli_decision_point_total` is an OTel counter (`src/devops_cli/telemetry/instruments.py:539-557`). Its one writer is `emit(DECISION_POINT_TOTAL, 1, {...})` in `ResolverChain._counted` (`src/devops_cli/roadmap/decision_point.py:426-435`) with the labels `point`, `resolver`, `band` and `mode`. `DecisionPoint.series()` (`src/devops_cli/roadmap/decision_point.py:178-192`) lists the label sets that a point can count across its modes, and `Registry` refuses a catalogue whose label sets are more than `CONST_ROADMAP_DECISION_POINT_MAX_SERIES` = 128 (`:795-810`, `src/devops_cli/config/constants.py:4940-4944`).

`prime_counter(instrument, label_sets)` (`src/devops_cli/telemetry/instruments.py:1359-1372`) sends a zero sample for each label set through the process's OTel tracer and flushes. `devops_cli_command_total` of a cluster pod and `devops_cli_brain_task_runs_total` already start through it, and `tests/telemetry/test_telemetry_instruments.py:1073-1090` asserts that a later `emit` of the same label set adds to the primed series.

The Service pod is the only long-running process with `OTEL_SERVICE_NAME=roadmap-service` (`k8s/devops/roadmap-service/deployment.yaml:160-161`); it runs `serve --service` (`:77-79`), and `ServiceManager` is built in one place, `run_service` (`src/devops_cli/server/service.py:1644`). `ServiceManager.__init__` already primes the `/metrics` counters with `prime_service_counters` and the state gauge with `prime_state_gauges` (`:1006-1011`). The row pods of the WorkflowTemplates carry `roadmap-<row>` names (for example `k8s/devops/workflowtemplate-stage.yaml:261-262`), which the alert selector also matches.

The OTLP stream of a label set holds a point only when the Service sends a measurement, and a stream with no delta for `max_stale` (`1h`) starts again from zero (`docs/TELEMETRY.md:75-78`, `k8s/devops/monitoring/prometheus-rules-values.yaml:64-70`; `opentelemetry.sdk.metrics._internal.aggregation._SumAggregation.collect` returns `None` while no new measurement arrives).

## Goals / Non-Goals

**Goals:**

- The counter has a zero sample for each of the 104 label sets of the registry when the Service starts, before the process resolves any decision point.
- A decision adds to the series of its label set, and the count, the label sets and the alert expression do not change.
- A new registered point gets its zero series with no second edit of the priming code.

**Non-Goals:**

- Change the alert rule `RoadmapServiceDecisionFallbackHigh`, its expression or its `for` time (`k8s/devops/monitoring/prometheus-rules-values.yaml:931-945`), or the promtool fixture of the rule.
- Add a `pint disable` comment or an allowlist entry that hides the missing series.
- Prime the counter in a row pod (a `devops roadmap ...` command, or a WorkflowTemplate pod): such a pod ends after its row, and the series it sends ends with the pod (`docs/TELEMETRY.md:80`).
- Change which label sets a point writes when a decision resolves (`DecisionPoint.series()`).
- Prime the counter on a timer while the Service runs.

## Decisions

### D1: Add `prime_decision_point_counters(registry)` to `decision_point.py` and call it in `ServiceManager.__init__`

A new function after `Registry` in `src/devops_cli/roadmap/decision_point.py`:

```python
def prime_decision_point_counters(registry: Registry) -> None:
    """Send a zero sample of `devops_cli_decision_point_total` for each label set that the points
    of `registry` can count when the Service starts (#10779), so each series exists before the
    first decision."""
    prime_counter(
        DECISION_POINT_TOTAL,
        (
            {"point": point, "resolver": resolver, "band": band, "mode": mode}
            for name in registry.names
            for point, resolver, band, mode in registry.point(name).series()
        ),
    )
```

`decision_point.py` imports `DECISION_POINT_TOTAL` from `devops_cli.telemetry.instruments` at `:76-81`; the import of `prime_counter` joins that block, the entry `"prime_decision_point_counters"` joins `__all__` (`:826-847`), and `prime_counter` itself stays as it is.

`ServiceManager.__init__` (`src/devops_cli/server/service.py:1011`) calls it after `prime_state_gauges()`:

```python
        from devops_cli.roadmap.decision_point import prime_decision_point_counters
        from devops_cli.roadmap.decision_registry import REGISTRY

        prime_decision_point_counters(REGISTRY)
```

The import stays inside `__init__` as `src/devops_cli/server/counter_series.py` imports the roadmap modules inside its functions: `decision_registry` loads every point of the catalogue (alternatives, intake, premise, resolve, refine), and `service.py` imports at module level in the CLI and in the tests that never touch the decision catalogue. The `ServiceManager` is built once per process, before the state read of the manager when `rows_lease` is `None` (`:1024-1025`) and before the rows loop starts, and in a test that builds a manager directly, as `tests/telemetry/test_service_counter_series.py:46-61` does.

### D2: Iterate the registry's label sets, not a named list

The loop uses `registry.names` and `registry.point(name).series()`. The census of this checkout is 10 points and 104 label sets, 23 of them with the resolver `fallback`: `uv run python -c "from devops_cli.roadmap.decision_registry import REGISTRY; print(len(REGISTRY.names), REGISTRY.series_count, sum(1 for n in REGISTRY.names for s in REGISTRY.point(n).series() if s[1]=='fallback'))"` prints `10 104 23`. A new point of the registry gets its zero series without a second edit, and the label sets stay the ones the registry bounds at 128 (`src/devops_cli/roadmap/decision_point.py:803-810`).

### D3: The requirement says "count no decision", and a new requirement holds the start

`openspec/specs/decision-workflows/spec.md:31` says that with `ai.decision_model` empty a point that has no rule SHALL "write no metric series", and `:93` says that a point with the mode `off` SHALL "write no series". The Service start sends a zero sample for every registered label set, including the label sets of a point in mode `off` and of a point with no rule, so the sentence as written would be false. The delta MODIFIES both requirements to say that such a point counts no decision, which keeps the rule that a point writes no count, and adds the requirement "The decision counter series exist when the Service starts" for the zero samples of the process start. Both MODIFIED blocks keep every scenario of the current spec, because `openspec validate --strict` refuses a MODIFIED block that drops a scenario.

The deployed ConfigMap sets `ai.decision_model` to `typesafe/jev-1.14` (`k8s/devops/configmap.yaml:48`) and sets no `roadmap.decisions`, so the Service runs the 3 soft-cap points in the mode `rule` and `alternatives.adr_conflict_asked` in the mode `shadow` (`src/devops_cli/config/defaults.py:1238-1243`); the other 6 points are `off`. The prime covers all 10 points because the registry, not the settings, bounds the label sets, and a point switched on later already has its series.

### D4: State the start in the metric description and the telemetry document

The description of `DECISION_POINT_TOTAL` (`src/devops_cli/telemetry/instruments.py:543-556`) gets one sentence: the Service sends a zero sample of each label set of the registry at start, so the alert `RoadmapServiceDecisionFallbackHigh` reads a series before the first decision. The zero-series paragraph of `src/devops_cli/docs/generator.py:1423-1429` gets the same sentence, and `uv run devops docs generate` writes it to `docs/TELEMETRY.md:218`.

### D5: Prime the 7 brain proposal outcomes at the start of each brain command

`devops_cli_brain_proposals_total` has the attribute `outcome` with the 7 values of `PROPOSAL_OUTCOMES` (new in `src/devops_cli/roadmap/brain_proposals.py`). `prime_brain_task_series` (`src/devops_cli/roadmap/brain_audit.py`) already sends the zero series of `devops_cli_brain_task_runs_total` for every brain command, with and without a reachable Valkey, and it now sends the 7 zero series of the proposal counter with one more `prime_counter` call. Every brain command primes all 7 outcomes, as it primes all 25 run counter pairs, because the label sets are few and the command already runs in the pod of `job="roadmap-brain"`. The daily CronWorkflow `k8s/devops/cronworkflow-brain-daily.yaml` runs the command each day, so the 1-week range of `pint` holds a sample of the series also in a week with no release.

### D6: Tie each prime to the selector of its rule in a test

`tests/support/alert_rules.py` reads the expression of an alert from the product rules and gives the `=` matchers of each selector of a metric, without `job`, which is the OTel service name. The tests of both primes assert that a zero sample holds the matchers of each selector. A full check of all rules would need a map from each counter of each rule to the code that primes it; that map is no part of this change.

## Rejected alternatives

- **Add a `pint disable` comment or an allowlist entry for the rule.** The issue names this as rejected, and `#10668` (closed as completed) fixed the same class of fault without one. The series is absent because the Service sends none; a disable comment would leave the alert `RoadmapServiceDecisionFallbackHigh` unable to fire for a real absence. The pint probe of `proposal.md` - Feasibility shows that `pint` would also still post the instant `count(...)` query and report a problem on a later absence.
- **Change or remove the alert rule `RoadmapServiceDecisionFallbackHigh`.** The rule reads a true signal: the share of fallback decisions among all decisions of a point over the last hour (`k8s/devops/monitoring/prometheus-rules-values.yaml:931-941`). A removed or relaxed rule loses the alert for fallback decisions, and the issue names the rule as correct.
- **Prime only the 23 label sets with the resolver `fallback`.** The rule reads only `resolver="fallback"`, so those 23 sets would make it pass. Rejected: the other 81 label sets would still have no series before their first decision, so a later rule on the metric or the dashboard query of the other resolvers would read no series, and the issue states the label sets of each point and resolver. All 104 sets are inside the bound of 128.
- **Prime in each row pod's `devops roadmap ...` command.** A WorkflowTemplate pod carries its own `OTEL_SERVICE_NAME` (`k8s/devops/workflowtemplate-stage.yaml:261-262` gives `roadmap-stage`) and ends after its row; `docs/TELEMETRY.md:80` records that such a Job pod exports its metrics once, when it exits. The series of its job ends with the pod, so a pod that runs no decision leaves no series. The Service pod runs continuously (`k8s/devops/roadmap-service/deployment.yaml:20-24`: `RollingUpdate`) and its `job="roadmap-service"` matches the selector (`:160-161`).
- **Prime in `chain_of` or in `ResolverChain`.** Those functions run only when a workflow reaches the point and resolves it, which is exactly the event whose absence leaves the series missing. The point would still have no series before its first decision.
- **Prime in `ServiceManager.start` rather than `__init__`.** `prime_service_counters` and `prime_state_gauges` prime in `__init__` (`src/devops_cli/server/service.py:1006-1011`), and `start` runs only when the pod takes the rows Lease; a manager that a test builds with no lifespan, as `tests/telemetry/test_service_counter_series.py:46-61` builds it, would export no series.
- **Send the zero samples on a timer while the Service runs.** It would keep the series inside the 1-week `pint` window also in a week with no release, but it adds samples for all 104 series on every tick and the issue asks for the samples of the process start. The risk below records the limit.

## Risks / Trade-offs

- **The zero sample is one point of the OTel stream.** The stream gets no point until a decision of the label set, so the instant query of `pint` finds the series for the Prometheus lookback delta after each Service start and no longer. `pint` 0.90.0 then reads the 1-week range of the metric: a sample in the week gives the severity `warning` ("only sometimes present"), and `PintRuleProblem` fires for `bug` and `fatal` only (`openspec/changes/archive/2026-12-16-10049-warning-alert-pintruleproblem/design.md`). The Service pod restarts at each release of its image (`k8s/devops/roadmap-service/deployment.yaml:20-24`), and the issue timeline holds 5 releases between 2026-12-15 and 2026-12-17, so the week keeps a sample while a release or a decision happens. A Service that runs 7 days with neither would make `pint` report `bug` again; the change does not cover that case.
- **104 more series in the export at Service start.** They are the same 104 label sets that the decision counts write, and the metric stays inside the registry bound of 128 (`src/devops_cli/roadmap/decision_point.py:803-810`, `src/devops_cli/config/constants.py:4940-4944`). A test that builds a `ServiceManager` with the `otlp` fixture reads 104 more points of the counter; the two tests that use both `ServiceManager` and `otlp` filter the metric name (`tests/github/test_service_limits.py:1105`).
- **The live finding is not readable from this checkout.** The `pint_problem` series lives in the cluster Prometheus, and this checkout holds no credential for it. The post-merge agent check of `tasks.md` reads it after the release is deployed; a `warning` that the series was absent earlier in the range can stay.
- **The alert rule is in the environment tree, not in this repository's tests.** `k8s/devops/monitoring/prometheus-rules-values.yaml:931-945` is the rule that the environment deploys; the change adds no promtool test because the rule expression and its fixture stay as they are.

## Migration Plan

One release of the devops-cli image. The Deployment rolls the Service pod (`RollingUpdate`, `k8s/devops/roadmap-service/deployment.yaml:20-24`); the new pod sends the 104 zero samples when `ServiceManager` is built, and the old pod's stream goes stale. Rollback is a revert of the commit: the counter loses its zero samples at Service start and no data or manifest changes.

## Open Questions

None. The one limit that a later change may take is the periodic re-send of the zero samples, which the issue does not ask for.
