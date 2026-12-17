# Design

## Context

See `proposal.md` - Why. The rule `RoadmapServiceRestarted` in `k8s/devops/monitoring/prometheus-rules-values.yaml:184-191` fires on:

```promql
max by (namespace, pod, container) (increase(kube_pod_container_status_restarts_total{namespace="devops", pod=~"roadmap-service-.+", container="service"}[1h])) > 0
```

Its fixture case in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:339-365` has no termination reason series. The production Prometheus already reads `kube_pod_container_status_last_terminated_reason` in the project review catalog (`src/devops_cli/roadmap/project_review/catalog.yaml:795-810`), whose test gives the series shape `{namespace, pod, container, reason}` with value 1 (`tests/roadmap/project_review/test_review_catalog.py:654-680`). `tests/prometheus/test_k8s_monitoring_alerting.py:615-618` refuses any rule selector whose metric is not in `SERVED_SERIES` (`:289-...`).

## Goals / Non-Goals

**Goals:**

- `RoadmapServiceRestarted` keeps firing for every restart of the `service` container with severity `warning`, `for: 0m` and its existing selectors.
- The alert carries the last termination reason as the `reason` annotation and label from `kube_pod_container_status_last_terminated_reason`, or `Unknown` when no such series exists.
- The promtool fixture covers `OOMKilled`, `Error`, `Completed`, `Unknown` and the quiet cases, and the served-series list accepts the new metric.

**Non-Goals:**

- Change the alert name, severity, threshold, `for` duration, selectors or summary and description text.
- Change the Service memory limit, container lifecycle or the cause of container restarts.
- Change any other alert rule.

## Decisions

### D1. Join the last termination reason on namespace, pod and container

Keep the restart count as the alert series and join the reason with `* on (namespace, pod, container) group_left (reason)`:

```promql
(
  (
    max by (namespace, pod, container) (increase(kube_pod_container_status_restarts_total{namespace="devops", pod=~"roadmap-service-.+", container="service"}[1h])) > 0
  )
  * on (namespace, pod, container) group_left (reason)
  max by (namespace, pod, container, reason) (kube_pod_container_status_last_terminated_reason{namespace="devops", pod=~"roadmap-service-.+", container="service"})
)
```

The left side filters restarts first, so a quiet pod does not fire. The right side keeps the one reason label of the last termination. The join preserves the increase value, and annotate with `reason: '{{ $labels.reason }}'`. The `reason` label stays on the alert because annotations read labels; the fixture pins it in `exp_labels` and `exp_annotations`.

### D2. Set `Unknown` when the termination reason series is absent

A rule that requires the right side would drop a restart when kube-state-metrics has no `kube_pod_container_status_last_terminated_reason` series, for example between a restart and the next scrape or if the metric is missing. The existing restart fixture at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:339-365` has no reason series, and a restart must still fire. Append an `or` fallback over the restart series that has no reason match:

```promql
or
label_replace(
  (
    (
      max by (namespace, pod, container) (increase(kube_pod_container_status_restarts_total{namespace="devops", pod=~"roadmap-service-.+", container="service"}[1h])) > 0
    )
    unless on (namespace, pod, container)
    max by (namespace, pod, container) (kube_pod_container_status_last_terminated_reason{namespace="devops", pod=~"roadmap-service-.+", container="service"})
  ),
  "reason", "Unknown", "namespace", ".*"
)
```

`unless` removes the fallback where D1 already produced a series, so a restart produces one alert. `label_replace` needs the regex `.*`, because Prometheus regex matchers are fully anchored. A scratch fixture with both branches passed `promtool test rules` on promtool 3.17.0 for `OOMKilled`, `Unknown` and the quiet case.

### D3. List the metric in `SERVED_SERIES`

Add `kube_pod_container_status_last_terminated_reason` to `SERVED_SERIES` in `tests/prometheus/test_k8s_monitoring_alerting.py` beside the other kube-state-metrics series, with a comment that it gives the last termination reason of the restarted `service` container (#10481). The guard at `tests/prometheus/test_k8s_monitoring_alerting.py:615-618` fails the rule otherwise.

### D4. State the reason annotation in the two alert documents

Update the `RoadmapServiceRestarted` row of `docs/CLUSTER.md:159` to say that the `reason` annotation names the last termination reason of the container, or `Unknown` when kube-state-metrics has no last terminated reason series, and update the row of `k8s/README.md:352` that lists `RoadmapServiceRestarted` to say the same. The spec delta in `specs/roadmap-service-alerts/spec.md` records the new behavior.

## Rejected alternatives

- **Keep the rule as it is and only update the runbook.** The alert annotations at `k8s/devops/monitoring/prometheus-rules-values.yaml:189-191` carry no termination reason, and Alertmanager sends no other termination label. An operator still cannot tell an `OOMKilled` restart from `Error` or `Completed` without a separate log read, which is the defect in issue #10481.
- **Fire only for `OOMKilled` and `Error`.** The issue decision keeps the warning for every restart of the long-running Service, because the Service has no other restart alert and a `Completed` or liveness restart is also a warning. Adding a reason filter would hide restarts.
- **Drop the alert when the last terminated reason series is absent.** The existing restart case at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:339-365` has no reason series, and a missing series during or just after a restart would silence the alert. The `Unknown` fallback keeps the alert and flags the missing reason.
- **Lower the severity or raise the threshold instead.** The cause is not an over-sensitive threshold; the alert omits the termination reason. A threshold change hides a real restart and leaves the annotations unchanged.

## Risks / Trade-offs

- The `reason` label is part of the alert identity, so two alerts of a pod that restarted with two reasons in the window can be separate series. Alertmanager still delivers both with the reason visible, and the single last termination reason per pod is the value kube-state-metrics exposes.
- kube-state-metrics exposes only the last termination reason for a container. A pod that restarts more than once in an hour with different reasons reports the latest reason. The restart count in the description still shows the number of restarts.
- If kube-state-metrics never exposes the metric, the alert shows `Unknown` and still fires. The metric is already read in production by the project review catalog, so the series is expected.
- No source code, setting or Service image changes, so no data migration is needed. The Prometheus Application syncs the values file from `main`.
