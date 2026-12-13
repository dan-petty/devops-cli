# Design

## Context

Four of the five metrics are OTLP instruments declared in `INSTRUMENTS` and sent by short-lived processes: the brain pod (`job="roadmap-brain"`), the premise step and the watch row (`job=~"roadmap-service|roadmap-.+"`). The fifth is a `prometheus_client` counter of the Service `/metrics` registry (`job="roadmap-service"`). The repository already has two zero-sample helpers: `prime_counter` for OTLP counters (`src/devops_cli/telemetry/instruments.py:1232`, #5210) and `GLOBAL_METRICS.prime_counter` for the Service counters (`src/devops_cli/telemetry/metrics.py:103`, #3495). See `proposal.md` for the problem.

## Goals / Non-Goals

**Goals:**

- Give each of the five metrics a series before its first event.
- Keep the five alert expressions, except the `BrainTaskLate` text.
- Use the existing helpers and add no dependency.

**Non-Goals:**

- Remove the `ignoreMetrics` entries in dan-petty/homelab (dan-petty/homelab#1369).
- Add a metric or an alert.
- Change an alert expression.

## Decisions

### Prime the OTLP counters with `prime_counter`

`devops roadmap brain` calls a new `prime_brain_task_series` helper that calls `prime_counter(BRAIN_TASK_RUNS_TOTAL, label_sets)`. The premise step and the watch row call `prime_counter(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL, [{"repo": repo, "cause": cause}])`. `prime_counter` emits 0 and flushes the tracer, so the zero sample reaches the collector before the first increment (#5210). `run_premise` primes only when the mode is `on` and the round is not a dry run, because the emit has the guard `active_mode == "on"`; so it creates no series for a round that can emit no cause.

### Emit the gauges at start, then flush with `prime_counter`

`prime_brain_task_series` emits `BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS` with the process start time for each task that the command runs, and `BRAIN_UNDURABLE_ENTRIES` with 0 for the repository. It calls `prime_counter` last, so the flush of that helper exports the gauges too. A start time, and not 0, keeps `BrainTaskLate` quiet until its 26-hour threshold. The command sets the gauges only after it opens the Valkey tiers. A start with no Valkey primes the counters only, counts one `tempfail` run for the task, and exits 75, so the gauge keeps the time of the last start or success.

### Prime only the label sets that the process can emit

The brain command primes only the (task, result) pairs that the code records (`src/devops_cli/roadmap/brain_audit.py:240-246`, `src/devops_cli/roadmap/brain_upkeep.py:393-823`): `repair` with `ok`, `stopped`, `tempfail` and `off`; `consolidate` and `evaluate` each with `ok`, `partial`, `tempfail` and `off`; `daily` with `ok`, `partial`, `stopped`, `tempfail` and `off`. That is 17 pairs, a closed table in `brain_audit.py`. The pairs `repair`/`partial`, `consolidate`/`stopped` and `evaluate`/`stopped` have no call, so they get no series. It primes the undurable gauge only for `repair` and `daily`, the two tasks that run the repair scan. The premise step primes `premise_reject` and the watch row primes `watch_cycles`, because those are the only causes with an `emit()` call (`src/devops_cli/roadmap/steps/premise.py:518`, `src/devops_cli/roadmap/watch_row.py:752`). The other four causes in the instrument text are not primed, so no dead series appears.

### Prime the Service identity counter in `prime_service_counters`

The Service passes `config.github_app.bot_login or "unknown"`, the identity that `RoundPause` already uses (`src/devops_cli/server/service.py:911`), to `prime_service_counters`, which calls `GLOBAL_METRICS.prime_counter(CONST_SERVICE_METRIC_IDENTITY_REFUSED, [{"identity": identity}])`. The Service knows the identity at start, so the series exists before the first refusal. This replaces the #3495 exception that `docs/TELEMETRY.md:82` and `docs/CLUSTER.md:55` state.

### Name the last start or success in `BrainTaskLate` and in the gauge description

The gauge now holds the process start time when no task has succeeded. So the instrument description of `BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS` in `src/devops_cli/telemetry/instruments.py:845-850` says that the gauge holds the process start time until the first successful run, and `devops docs generate` copies that text to `docs/TELEMETRY.md:235`. The alert text says "has not started or succeeded within 26 hours". A failing task that runs daily is still caught by `BrainTaskFailing`, which reads the run counter.

## Rejected alternatives

- **Change the rules to tolerate a missing series (`absent()` or `or vector(0)`).** A stopped scrape would look like an event, and the alert would fire for the wrong cause. Evidence: the `BrainTaskLate` and `BrainUndurable` expressions read the metric directly at `k8s/devops/monitoring/prometheus-rules-values.yaml:1165` and `:1217`.
- **Prime all six person causes.** Four of the six causes have no `emit()` call in `src/`; only `premise_reject` and `watch_cycles` do. Evidence: `grep -rn "ROADMAP_PERSON_CAUSE_INFLOW_TOTAL" src/` returns the two `emit()` calls and the instrument declaration.
- **Set `devops_cli_brain_task_last_success_timestamp_seconds` to 0 at start.** `time() - 0` is larger than the 93600-second threshold, so `BrainTaskLate` fires at each start. Evidence: the expression at `k8s/devops/monitoring/prometheus-rules-values.yaml:1165`.
- **Read the last successful run from Valkey at start.** The run record holds the last run, not the last success (`src/devops_cli/roadmap/brain_audit.py:205-236`), so it cannot tell a failing run from a successful one. The read would add a Valkey dependency to the start path for no gain.
- **Add a separate always-present gauge for each counter.** A second metric doubles the series, and each rule must read the new metric. Evidence: the rules read the counters directly at `k8s/devops/monitoring/prometheus-rules-values.yaml:669-684` and `:1172-1182`.

## Risks / Trade-offs

- **A failing-but-running brain task no longer fires `BrainTaskLate`.** The gauge resets at each start that reaches Valkey. A start that cannot reach Valkey does not reset it, and it counts a `tempfail` run. A task that raises an error after the reset also counts a `tempfail` run, and then the error ends the command. → `BrainTaskFailing` reads the run counter and fires on a result outside `ok` or `partial`, and the `BrainTaskLate` text says "started or succeeded".
- **The zero samples add series.** The brain pod adds 17 counter series (the closed table above), 4 timestamp series and 1 undurable series; the premise and watch rows add 1 series each; the Service adds 1 series. These stay under the short-pod budget of 100/150 OTLP series and the Service limit of 2,000 primed label sets per counter (`openspec/specs/telemetry-series-budget/spec.md`).
- **The gauges need a flush to exist before the first event.** → `prime_brain_task_series` calls `prime_counter` last, whose flush exports the gauges.
- **The homelab watch config is outside this repository.** → The `ignoreMetrics` removal and the pint missing-series proof are dan-petty/homelab#1369; the post-merge Prometheus query in `tasks.md` proves that the five series exist.

## Migration Plan

Deploy the Service and the image of the brain and row pods. The zero samples appear on the next start of each process. Rollback is `git revert` of the pull request.

## Open Questions

None.
