# Design

## Context

See `proposal.md` - Why. The gauge `devops_cli_service_state_unkept` has one writer, `keep_state_record` (`src/devops_cli/server/service.py:234-251`), which sets it to 1 after a write error and to 0 after the next write that works, with the label `{"record": kind}` of a `StateRecord`. `StateRecord` holds one member, `ledger` (`src/devops_cli/server/service.py:227-231`). The one caller is `FailureLedger._keep_locked` (`src/devops_cli/roadmap/run.py:2186-2195`), which runs only when no state client is active (`src/devops_cli/roadmap/run.py:2075-2098`, `:2135-2142`).

`ServiceManager.__init__` already primes the counters of the Service at zero through `prime_service_counters` (`src/devops_cli/server/service.py:996-1000`), before it reads the state of its rows (`:1013-1014`). The `/metrics` route of the Service answers `generate_latest(GLOBAL_METRICS.registry)` (`src/devops_cli/server/service.py:1717-1722`).

## Goals / Non-Goals

**Goals:**

- The series of `devops_cli_service_state_unkept` exists at 0 for each `StateRecord` from the start of a Service process, before any write of a record and before any wait for the rows Lease or the start gate.
- `keep_state_record` keeps its behavior: 1 after a write error, 0 after the next write that works.
- A new member of `StateRecord` gets its zero series with no second edit.

**Non-Goals:**

- Change the alert rule, its expression or its `for` time (`k8s/devops/monitoring/prometheus-rules-values.yaml:326-339`), or the promtool fixture of the rule.
- Add a `pint disable` comment or an allowlist entry that hides a missing series.
- Prime the gauge in the roadmap command line or in the row pods, which do not carry the job label `roadmap-service`.
- Change the state records, their file format or the Valkey store.

## Decisions

### D1: Prime the gauge in `ServiceManager.__init__`, after `prime_service_counters`

A new function `prime_state_gauges()` in `src/devops_cli/server/service.py` sets `CONST_SERVICE_METRIC_STATE_UNKEPT` to 0.0 for each member of `StateRecord`, with the label set `{"record": kind}` that `keep_state_record` uses (`:251`). `ServiceManager.__init__` calls it after `prime_service_counters` (`:996-1000`) and before `self._read_state()` (`:1013-1014`), so the series exists in the process that a scrape reads as soon as the manager exists, and before any state read can raise.

`GLOBAL_METRICS.set_gauge` creates the series of a label set with the value it sets (`src/devops_cli/telemetry/metrics.py:113-126`), so no new helper is necessary and the priming uses the same call as the writes.

### D2: Iterate `StateRecord` rather than name the record

`for kind in StateRecord` sets the series of each member. The count of the set is 1: `uv run python -c "from devops_cli.server.service import StateRecord; print(len(list(StateRecord)), list(StateRecord))"` prints `1 [<StateRecord.LEDGER: 'ledger'>]`. A later record member gets its zero series without a second edit, and the priming sentence of the requirement in `roadmap-service-limits` names `StateRecord` for the same reason.

### D3: Keep `keep_state_record` unchanged

`keep_state_record` already sets 1 after a write error and 0 after the next write that works, and a good write of a record replaces the 0 that the prime set. A failed write during a running Service sets 1, which the alert reads as before. Only the docstrings of `StateRecord` and `keep_state_record`, and the comment on the metric name in `src/devops_cli/config/constants.py:2042-2043`, state that the series exists from the start.

### D4: MODIFIED requirement of `roadmap-service-limits`

The requirement "The Service shows each state record that it could not write" (`openspec/specs/roadmap-service-limits/spec.md:328-345`) says that the first write of a record creates its series and that a record never written has no series, which this change makes false. The delta MODIFIES the requirement: the priming sentence, "The Service SHALL set the gauge to 0 for each `StateRecord` when it starts, so each series exists before the first write of its record", replaces that sentence, and the delta adds the scenario "A Service that starts with no write". The scenario "A record that cannot be read" keeps its name and changes its THEN to the series `ledger` at 0, not 1, because the prime runs before the state read (`src/devops_cli/server/service.py:1013-1014`).

The delta keeps the scenarios "A budget write error" and "A halt write error" as the current spec holds them: `openspec validate --strict` refuses a MODIFIED block that drops a scenario of the current spec (`MODIFIED "The Service shows each state record that it could not write" omits scenario(s) the current spec still has: "A budget write error", "A halt write error"`). No `StateRecord` member holds `budget` or `halt` (the probe of D2 prints one member, `ledger`), so those two scenarios assert no behavior of this change; the change that owns the set of records removes them. The promtool fixture `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:756-764` keeps its `budget` and `halt` input series: the alert rule matches any value of `record`, and that fixture tests the rule, not the exporter.

## Rejected alternatives

- **Prime in `ServiceManager.start`.** `prime_service_counters` primes the counters of the Service in `__init__` (`src/devops_cli/server/service.py:996-1000`), and `start` starts the rows only when this pod takes the rows Lease (`:1059-1065`, `:1102-1112`), so a prime in the row start leaves the series absent while the pod waits. A prime at the top of `start` runs only when the lifespan runs, and a manager that a test builds with no lifespan, as `tests/telemetry/test_service_counter_series.py:46-61` builds it, then exports no series. The gauge stays with the counters in `__init__`.
- **Prime in `_read_state`.** With a rows Lease, `_read_state` runs only when the pod takes the Lease (`src/devops_cli/server/service.py:1136-1144`), so the series stays absent while the pod waits for the Lease, and the `read_row_state` of `src/devops_cli/commands/serve.py:174-182` reads the ledger record, which can raise (`:1042-1045`).
- **Prime in `keep_state_record`.** That function runs only after a write of a record (`src/devops_cli/server/service.py:234-251`), and with an active state client it never runs (`src/devops_cli/roadmap/run.py:2075-2098`, `:2135-2142`). The series would stay absent.
- **Prime in `counter_series.py` beside `prime_service_counters`.** `StateRecord` is defined in `src/devops_cli/server/service.py:227`, and `service.py:110` imports `counter_series` at module level, so a module-level import of `StateRecord` there is a circular import. The gauge name, its label and its writer `keep_state_record` (`service.py:227-251`) also live in `service.py`.
- **Add a `pint disable` comment or allowlist the rule.** The issue names this as not wanted. The series is absent because the Service does not export it, so a disable comment would keep the alert `RoadmapServiceStateUnkept` unable to fire.
- **Remove the alert rule or its expression.** The rule is correct: the Service must export the series. A removed rule loses the alert for a state record that the Service cannot write.

## Risks / Trade-offs

- **One more series on the `/metrics` of a Service pod.** `docs/TELEMETRY.md:121-122` gives at most 8,000 series per `roadmap-service` pod and at most 2,000 label sets per primed counter. The change adds one series for each `StateRecord`, which is 1.
- **A start that fails on an unreadable ledger record leaves the series at 0.** The prime runs before the state read (`src/devops_cli/server/service.py:1013-1014`). The start raises, the pod serves no scrape, so no scrape reports a 0 for a Service that runs. The scenario "A record that cannot be read" states the value as 0, not 1.
- **The live finding is not readable from this checkout.** The `pint_problem` series lives in the cluster Prometheus, and this checkout holds no credential for it. The post-merge agent check of `tasks.md` reads it after the release is deployed. A finding of severity `warning` that the series was absent earlier in the range can stay, because `PintRuleProblem` fires for `bug` and `fatal` only (the design record of the archived change `2026-12-16-10049-warning-alert-pintruleproblem`).
- **The alert issue #10668 is open for the same alert.** If a plan of #10668 modifies the same requirement of `roadmap-service-limits`, archive the two changes one after the other and fold the requirement into one.

## Open Questions

None.
