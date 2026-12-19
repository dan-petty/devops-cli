# Proposal

## Why

Warning alert `PintRuleProblem` is reported active since 2026-12-19 for the rule `RoadmapServiceStateUnkept` of the product alerting rules, with the pint problem `promql/series` of severity bug or fatal (#10668). pint reports that the series that the rule selects, `devops_cli_service_state_unkept{job="roadmap-service"}`, does not exist in Prometheus. The alert fires again for as long as the series is absent.

Cause: the roadmap Service sets the gauge `devops_cli_service_state_unkept` only when it writes the failure ledger to its volume, and the cluster sets `roadmap.state.url` to `valkey-roadmap`, so the Service keeps the failure ledger in Valkey and never writes the file.

The gauge is set in one place, `keep_state_record` (`src/devops_cli/server/service.py:234-251`), which `FailureLedger._keep_locked` calls (`src/devops_cli/roadmap/run.py:2186-2195`). With a Valkey client, `FailureLedger.failed` and `FailureLedger.succeeded` return before `_keep_locked` (`run.py:2076-2098`, `:2137-2142`), and `keep_in` only keeps the record path (`run.py:1977-1980`). The ConfigMap sets `roadmap.state.url` to `valkey-roadmap` (`k8s/devops/configmap.yaml:201-202`), which the Service pod mounts (`k8s/devops/roadmap-service/deployment.yaml:269-271`). The series therefore never exists, and the rule `RoadmapServiceStateUnkept` (`k8s/devops/monitoring/prometheus-rules-values.yaml:332-340`) selects a series that Prometheus has never seen.

## What Changes

- The Service publishes the series `devops_cli_service_state_unkept{record="ledger"}` with value 0 when it loads the failure ledger, before any write of that record. This holds when the ledger lives in the file on the volume and when it lives in `valkey-roadmap`.
- A load that fails because the record cannot be read still raises and sets no series, as before.
- A failed write of the ledger record still sets the series to 1, and the next write that works sets it to 0.
- The alert rule `RoadmapServiceStateUnkept`, the alert `PintRuleProblem`, the pint configuration and the alert thresholds do not change: the series exists, so the rule stays as it is.
- The Service behavior and its `/metrics` series change, so the change carries a spec delta for `roadmap-service-limits`, the capability that holds the requirement of the gauge: one added requirement for when the series of a state record exists, and one modified requirement for the value after a write error.
- Update `docs/CLUSTER.md` to say that the `ledger` series exists at 0 once the Service loads the ledger.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-limits`: the added requirement "The series of a state record exists after its write or its load" says that the `ledger` series of `devops_cli_service_state_unkept` exists at 0 when the Service loads the failure ledger, before the first write, and the modified requirement "The Service shows each state record that it could not write" keeps the value after a write error or a write that works.

## Impact

- Source: `src/devops_cli/server/service.py`, `src/devops_cli/roadmap/run.py`.
- Tests: `tests/server/test_service_state_unkept.py`.
- Documents: `docs/CLUSTER.md`.
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, `.pint.hcl`, the alert thresholds, `src/devops_cli/config/settings.py` or the Valkey store. No new dependency, setting, manifest or egress.

## Feasibility

**Premise verdict:** holds

- The alert rule selects the gauge: `max by (record) (devops_cli_service_state_unkept{job="roadmap-service"}) > 0` (`k8s/devops/monitoring/prometheus-rules-values.yaml:332-340`). The Service's `/metrics` is scraped with `job="roadmap-service"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:60-64`). The alert spec requires that selector (`openspec/specs/roadmap-service-alerts/spec.md:420`).
- The gauge has one writer: `GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_STATE_UNKEPT, ...)` at `src/devops_cli/server/service.py:251`, inside `keep_state_record`. `keep_state_record` has one caller, `FailureLedger._keep_locked` (`src/devops_cli/roadmap/run.py:2193`), which only runs on a file write (`run.py:2188`). A search of `src/` for `CONST_SERVICE_METRIC_STATE_UNKEPT` finds its definition (`src/devops_cli/config/constants.py:2044`), its import and use in `service.py:61` and `:251`, and its import and entry in `src/devops_cli/telemetry/instruments.py:52` and `:1598`.
- In the cluster the ledger is kept in Valkey, so the file write never runs: `roadmap.state.url` is `valkey://valkey-roadmap...` (`k8s/devops/configmap.yaml:201-202`), the Service pod mounts that ConfigMap (`k8s/devops/roadmap-service/deployment.yaml:269-271`), and with a Valkey client `failed` and `succeeded` return before `_keep_locked` (`run.py:2076-2098`, `:2137-2142`).
- The series is absent on the base of this branch: `uv run python` with `GLOBAL_METRICS.reset()`, then `FailureLedger(record=tmp/.../service-failures.json)` and, with a client, `FailureLedger(client=ValkeyClient(valkey_endpoint("valkey://example.com"))).keep_in(record)`, prints `None` from `GLOBAL_METRICS.registry.get_sample_value("devops_cli_service_state_unkept", {"record": "ledger"})` in both cases. The same probe after a failed write prints `1.0` and after the next good write prints `0.0`.
- The scenario of #10668 that reads `GLOBAL_METRICS.get_gauge_value` cannot show the fault: that method returns `0.0` when the series does not exist (`src/devops_cli/telemetry/metrics.py:39`), and the probe prints `0.0` on the base. The tests of this change read the sample through `GLOBAL_METRICS.registry.get_sample_value`, which returns `None` when the series is absent, as `tests/server/test_service_state_unkept.py:45-51` does.
- The live `promql/series` problem is not reproducible in this checkout: `pint --offline --no-color lint k8s/devops/monitoring/prometheus-rules-values.yaml` reports 51 warnings and 38 information problems, and none of them names `promql/series` or `RoadmapServiceStateUnkept`. This checkout has no Prometheus credential, so this plan does not re-measure the live problem. The post-release agent check in the tasks confirms it.
- No merged change names `PintRuleProblem` (the run's merged-change list is empty), and no open pull request of the snapshot touches the gauge. The cause stays in this tree.
- One pull request; no dependency.

## Existing Tool Considered

pint (`https://deps.dev/pypi/pint`, BSD-3-Clause, last activity 2026-10-19) is the tool of the alternatives check of 2026-12-19, whose verdict is none. pint is the maintained linter that reports the problem and the repository already runs it in the hook `pint (product alert rules)` (`.pre-commit-config.yaml:368-374`). pint reads and lints the rules; it does not set the application gauge, so no tool covers this need. The change reuses the existing `GLOBAL_METRICS.set_gauge` helper (`src/devops_cli/telemetry/metrics.py:113-123`) and builds no tool. Cost to build and test this change: about 15,000 tokens; to keep and fix it: about 1,000 tokens each month; elapsed time: about half a day. Internal code deleted: none.
