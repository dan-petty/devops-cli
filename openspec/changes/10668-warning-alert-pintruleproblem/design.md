# Design

## Context

See `proposal.md` - Why. The gauge `devops_cli_service_state_unkept` has one writer, `keep_state_record` in `src/devops_cli/server/service.py:234-251`, which writes the file and then sets the gauge of the record to 1 after an error or to 0 after a write that works (`service.py:248-251`). `FailureLedger._keep_locked` is its one caller (`src/devops_cli/roadmap/run.py:2186-2195`), and it writes only when the ledger has a record path (`run.py:2188`).

`FailureLedger` keeps its ledger in `valkey-roadmap` when `roadmap.state.url` names the store (`run.py:1968-1970`, `src/devops_cli/roadmap/state_stores.py:46-52`). In that mode `failed` writes the failure entry to Valkey and returns before `_keep_locked` (`run.py:2076-2098`), and `succeeded` clears the entry and returns before `_keep_locked` (`run.py:2137-2142`). `keep_in` then only keeps the record path (`run.py:1977-1980`). The cluster ConfigMap sets `roadmap.state.url` to `valkey-roadmap` (`k8s/devops/configmap.yaml:201-202`) and the Service pod mounts that ConfigMap (`k8s/devops/roadmap-service/deployment.yaml:269-271`), so the Service never writes the ledger file and never sets the gauge.

The rule `RoadmapServiceStateUnkept` selects `max by (record) (devops_cli_service_state_unkept{job="roadmap-service"}) > 0` (`k8s/devops/monitoring/prometheus-rules-values.yaml:332-340`), and the Service's `/metrics` is scraped with `job="roadmap-service"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:60-64`), from the registry that `GLOBAL_METRICS` holds (`src/devops_cli/server/service.py:1717-1720`). pint reports `promql/series` because no sample of that series exists in Prometheus.

`keep_in` is the one call that the Service makes with the record path: the Service calls it when it takes the rows of the ledger (`src/devops_cli/commands/serve.py:181`), and the constructor of `FailureLedger` calls it when the ledger gets a record path (`run.py:1965-1966`). It runs in both modes, so it is the place where the Service knows that it keeps the ledger.

## Goals / Non-Goals

**Goals:**

- Publish the series `devops_cli_service_state_unkept{record="ledger"}` with value 0 when the Service loads the failure ledger, before any write of that record, in file mode and in Valkey mode.
- Keep the write error behavior: 1 after a failed write, 0 after the next write that works.
- Keep the rule `RoadmapServiceStateUnkept` and the alert `PintRuleProblem` unchanged.
- Keep the error of a record that cannot be read: the start raises and sets no series.

**Non-Goals:**

- Change the alert rule, the pint configuration, the pint hook or a threshold.
- Add a `record` value other than `ledger`, or a writer for the `budget` and `halt` records.
- Change the Valkey store, the ledger record format or the `/metrics` endpoint.
- Change the two gauges of a suspended row (`run.py:2179-2185`).

## Decisions

### D1: Set the gauge of the ledger to 0 when `FailureLedger.keep_in` loads the ledger

`keep_in` sets the gauge of the `ledger` record to 0 in both of its paths. In file mode it sets the gauge after `read_state_record` returns and before the entries load (`run.py:1981-1991`), so a record that cannot be read raises with no gauge set, as `openspec/specs/roadmap-service-limits/spec.md:343-345` and `tests/server/test_service_state_unkept.py:140-149` require. In Valkey mode it sets the gauge before the early return (`run.py:1977-1980`), because no file is read in that mode and the series must exist before the first failed round.

The Service's pod sets the series when it takes the rows (`serve.py:181`), and `service_jobs` sets it when it builds a ledger that reads its record (`run.py:2772-2773`). A Service with the rows therefore shows the series on `/metrics` from its start, and Prometheus keeps a sample of the gauge at each scrape, because the label set stays in the collector (`src/devops_cli/telemetry/metrics.py:113-123`) and the Service removes no series of that gauge (`clear_metric` at `src/devops_cli/telemetry/metrics.py:171` has no caller in `src/`). A Service that holds no Lease sets no series until it takes the rows; that is the same pod, so the series exists while the Service runs the rows.

### D2: The gauge write stays in `server/service.py`

`src/devops_cli/server/service.py` is the module that owns `StateRecord` and `CONST_SERVICE_METRIC_STATE_UNKEPT` (`service.py:227-231`, and the import at `:61`), and it is the one module that sets that gauge. Add one function there, `state_record_kept(kind: StateRecord) -> None`, which sets the gauge of `kind` to 0 with the label `record`. `keep_state_record` calls it for the write that works (`service.py:249-250`), and `FailureLedger.keep_in` imports and calls it with `StateRecord.LEDGER`, as it already imports `keep_state_record` and `StateRecord` (`run.py:193-196`). `run.py` therefore writes no metric by name, which keeps the rule of `tests/telemetry/test_telemetry_instruments.py` and the naming table of `CONTRIBUTING.md`.

### D3: Keep the rule, the pint configuration and the thresholds

The rule already ignores an absent series at evaluation: `> 0` gives no result when no sample exists, so the alert is quiet and only pint reports the fault. The series now exists, so the rule, the pint configuration `.pint.hcl` and the alert `PintRuleProblem` need no change. The requirement of `openspec/specs/roadmap-service-alerts/spec.md:420` keeps its selector.

### D4: Update the requirement and the metric description

The requirement "The Service shows each state record that it could not write" (`openspec/specs/roadmap-service-limits/spec.md:328-345`) holds two rules: the value of the gauge after a write, and the sentence that a record that was never written has no series. The delta moves the second rule into a new requirement of the same capability, "The series of a state record exists after its write or its load", which states the `ledger` series at the load and carries the scenario of the load. The modified requirement keeps the write-error behavior and all four scenarios of the living spec, because a MODIFIED block replaces the whole requirement and archive refuses a block that drops a scenario. The delta therefore has one added and one modified requirement.

`docs/CLUSTER.md:55` names the gauge in the list of the Service's `/metrics`, and `docs/CLUSTER.md:167` gives the runbook of the alert; the change adds one sentence to `docs/CLUSTER.md:55` that the `ledger` series is at 0 once the Service loads the ledger.

## Rejected alternatives

- **Add an exception for the rule to the pint configuration.** `.pint.hcl` holds only a parser block, and the hook `pint (product alert rules)` runs `pint --offline` (`.pre-commit-config.yaml:368-374`). An offline run cannot check `promql/series`: `pint --offline --no-color lint k8s/devops/monitoring/prometheus-rules-values.yaml` reports 51 warnings and 38 information problems and none of them names `promql/series` or `RoadmapServiceStateUnkept`. The exception would silence the report and leave the series absent in Valkey mode (`run.py:2076-2098`), and a later missing series of another rule would stay unseen.
- **Change the rule expression.** The rule already gives no result for an absent series (`k8s/devops/monitoring/prometheus-rules-values.yaml:333`), and the requirement of `openspec/specs/roadmap-service-alerts/spec.md:420` pins the selector `devops_cli_service_state_unkept` of the job `roadmap-service`. A different expression does not make the series exist for `promql/series`.
- **Set the gauge in `_keep_locked` or in the write path.** That is the present state: `keep_state_record` sets the gauge only on a file write (`service.py:234-251`), and the Valkey paths of `failed` and `succeeded` never reach it (`run.py:2076-2098`, `:2137-2142`). The series would still never exist in the cluster.
- **Set the gauge in `FailureLedger.__init__`.** A ledger with no record path (`FailureLedger()` at `serve.py:168`) would publish the series of a record that it does not keep. `keep_in` is the one call that the Service makes with the record path.
- **Set the gauge before `read_state_record` in file mode.** A record that cannot be read must raise with no series (`openspec/specs/roadmap-service-limits/spec.md:343-345`, `tests/server/test_service_state_unkept.py:140-149`). Setting the gauge after the read keeps that behavior.
- **Assert the value with `GLOBAL_METRICS.get_gauge_value`.** That method returns `0.0` when the series does not exist (`src/devops_cli/telemetry/metrics.py:37-39`), and a probe on the base prints `0.0` before the fix. The test reads `GLOBAL_METRICS.registry.get_sample_value`, which returns `None` when the series is absent (`tests/server/test_service_state_unkept.py:45-51`), and prints `None` on the base.

## Risks / Trade-offs

- The gauge shows 0 for the `ledger` record from the start, also when no round has failed yet. A reader of `/metrics` cannot tell a record that was never written from a record that was written with no error; the alert reads `> 0` only, and `docs/CLUSTER.md:55` and `:167` describe the value.
- The series exists after the pod takes the rows. A pod that waits for the Lease, or a Service that is stopped, publishes no series until it starts. The gauge lives in the memory of the process (`docs/CLUSTER.md:167`), so the series exists only while the Service runs the rows. This change does not address a stopped Service; the alert `RoadmapServiceUnavailable` (`k8s/devops/monitoring/prometheus-rules-values.yaml:259`) covers it.
- The live problem is not reproducible offline: `pint --offline --no-color lint k8s/devops/monitoring/prometheus-rules-values.yaml` reports no `promql/series` problem, so the checks of this repository cannot confirm the fix. The post-release agent check in the tasks confirms the series and the problem in Prometheus.

## Open Questions

- The living requirement `openspec/specs/roadmap-service-limits/spec.md:328-345` names the `record` values `budget` and `halt`, and `StateRecord` holds only `LEDGER` (`src/devops_cli/server/service.py:227-231`). A search of `src/` for `CONST_SERVICE_METRIC_STATE_UNKEPT` finds the gauge written only by `keep_state_record`, so no code path writes those two values in this tree. This change keeps that text as it is and narrows nothing; a follow-up issue can decide whether the requirement names those two records or the code writes them.
