# Design

## Context

See `proposal.md` - Why. The rule `RoadmapServiceRestarted` in `k8s/devops/monitoring/prometheus-rules-values.yaml:176-198` has two `increase(...[1h])` branches at `:179` and `:186`, `for: 0m` at `:192` and the description `in the last hour` at `:198`. Its fixture case at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:290-357` increments the restart counter at minute 60 (`0x60 1x60`) and evaluates the alert at 30m and 90m. With the 1-hour window the alert still fires at 90m, 30 minutes after the increment, which is the hold that issue #11008 reports. `docs/CLUSTER.md:161` and `openspec/specs/roadmap-service-alerts/spec.md:82` state the 1-hour window.

## Goals / Non-Goals

**Goals:**

- `RoadmapServiceRestarted` fires for a restart of the `service` container and resolves 10 minutes after the last restart, before the 15-minute incident threshold.
- The alert keeps `for: 0m`, severity `warning`, its selectors, its `reason` join and the `Unknown` fallback.
- The description annotation, the runbook row and the spec say the 10-minute window.
- The promtool fixture proves the alert fires at 1 minute and resolves at 11 minutes after one increment.

**Non-Goals:**

- Change the alert name, severity, `for` duration or selectors.
- Change why the container restarts, the Service memory limit or the container lifecycle.
- Change any other alert rule.

## Decisions

### D1. Use a 10-minute increase window in both branches and keep `for: 0m`

Replace `[1h]` with `[10m]` in the restart selector at `k8s/devops/monitoring/prometheus-rules-values.yaml:179` and at `:186`. Both branches must change together: the fallback branch at `:186` produces the alert for a container with no last terminated reason series, so leaving it at `[1h]` would still hold an `Unknown` restart for an hour. Keep `for: 0m` at `:192` so the alert fires at the restart. A scratch copy of the rule with `[10m]` passed `promtool test rules` on promtool 3.17.0: the alert fired at minute 61 and had no alert at minute 71.

### D2. State the 10-minute window in the description and the documents

Change the description annotation at `k8s/devops/monitoring/prometheus-rules-values.yaml:198` from `in the last hour` to `in the last 10 minutes`, and keep the `(docs/CLUSTER.md, Roadmap service)` suffix. Change the `RoadmapServiceRestarted` row of the Alerts table at `docs/CLUSTER.md:161` from `in the last hour` to `in the last 10 minutes`. The delta in `specs/roadmap-service-alerts/spec.md` records the new window, the kept `for: 0m` and the description text. The `k8s/README.md` row does not state the window, so it does not change.

### D3. Move the fixture evaluations to 1 and 11 minutes after the increment

Keep the input series `0x60 1x60` at interval `1m`, which makes the restart counter increase at minute 60, and the four `kube_pod_container_status_last_terminated_reason` pods (`OOMKilled`, `Error`, `Completed` and no reason series), plus the quiet pod and the other namespace. Replace the evaluations at `30m` and `90m` with `61m` (1 minute after the increment), which expects the four alerts with the description `in the last 10 minutes`, and `71m` (11 minutes after the increment), which expects no alert. A scratch fixture with these evaluations passed `promtool test rules` on promtool 3.17.0 with `SUCCESS`. The last evaluation is 71 rounds, below `MAX_PROMTOOL_ROUNDS` of 1,000 at `tests/prometheus/test_k8s_monitoring_alerting.py:276`.

## Rejected alternatives

- **Keep the 1-hour window and `for: 0m`.** The rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:179` and `:186` holds one increment for an hour, and issue #11008 reports the alert active for 23 minutes after one restart, past the 15-minute incident threshold. The cause stays.
- **Use a 10-minute window and `for: 5m`.** The rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:192` uses `for: 0m`, and a restart counter is an instant event. A 5-minute wait delays the warning and adds no filter; the alert still resolves 10 minutes after the increment.
- **Require more than one restart in 1 hour.** The alert name is `RoadmapServiceRestarted`, and the fixture at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:290-357` pins that one increment fires the alert. One restart is a warning, so a higher count hides it.

## Risks / Trade-offs

- A restart that is older than 10 minutes no longer holds the alert. That is the intended behavior: the operator already gets the alert at the restart, and a second restart raises the counter again and refires the alert.
- The alert can resolve before the operator reads it. Alertmanager still sends the notification at the restart, and the Service log keeps the reason; the 10-minute window is the time before an incident opens.
- No source code, setting or Service image changes, so no data migration is needed. The Prometheus Application syncs the values file from `main`.
