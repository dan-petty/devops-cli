# Design: the resource queries of the service dashboard read the running containers

## Context

A service dashboard takes the requests and the limits of the workload's containers from kube-state-metrics. `_RESOURCE_SERIES` at `src/devops_cli/grafana/service_dashboard.py:280-283` is one template, `kube_pod_container_resource_{kind}{...}`, and it feeds three places: `_Queries.resource_series` at `src/devops_cli/grafana/service_dashboard.py:414-417` (the Request and the Limit line of a capacity panel), `_Queries.saturation` at `src/devops_cli/grafana/service_dashboard.py:428-434` (the denominator of the ratio of the saturation panel), and through `resource_series` the memory and CPU headroom tiles at `src/devops_cli/grafana/service_dashboard.py:934`.

kube-state-metrics gives the resources of an init container in two other families, `kube_pod_init_container_resource_limits` and `kube_pod_init_container_resource_requests`, with the same labels `namespace`, `pod`, `container`, `uid`, `resource` and `unit` as the regular families (https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md, fetched 2026-12-18). It gives the running state of a regular container in `kube_pod_container_status_running` and of an init container in `kube_pod_init_container_status_running`, both with the labels `namespace`, `pod`, `container` and `uid`. The value is 1 while the container runs.

A runner Job runs its work in the init container `agent` and then the container `publish`. The template counts only `publish`, and it counts every pod that the pattern matches, also the pods of ended Jobs that still exist.

## Goals / Non-Goals

**Goals:**

- The saturation, request, limit and headroom panels read the requests and the limits of the regular containers and of the init containers.
- Those panels count only the containers that run, so a pod of an ended Job that still exists gives no request, no limit and no saturation.

**Non-Goals:**

- The use queries (`container_memory_working_set_bytes` and `container_cpu_usage_seconds_total`) stay as they are. The issue names the request and limit series only, and it reports that the use panel already counts each container.
- The panels' titles, descriptions, units, thresholds, legends, colors and empty cases do not change.
- `ServiceSpec`, the recording rules, the alerts and the committed dashboards of `k8s/devops/dashboards/` do not change.
- The queries of `src/devops_cli/roadmap/project_review/catalog.yaml` and the alert rule `k8s/devops/monitoring/prometheus-rules-values.yaml:212` read `kube_pod_container_resource_limits` for a Deployment pod with the container `service`. They are not part of this change.

## Decisions

### Join each family with the running state of the same container, and union the two families

A new helper `_Queries._running_series(self, kind, resource)` returns the series of each container of the workload that runs:

```
kube_pod_container_resource_limits{namespace="devops", pod=~"devops-cli-(implement|fix-checks)-.*", resource="memory"} and on (namespace, pod, container) (kube_pod_container_status_running == 1) or kube_pod_init_container_resource_limits{namespace="devops", pod=~"devops-cli-(implement|fix-checks)-.*", resource="memory"} and on (namespace, pod, container) (kube_pod_init_container_status_running == 1)
```

`_Queries.resource_series` returns `sum(<that union>)`, and `_Queries.saturation` divides with `sum by (pod, container) (<that union>)` as its denominator. The constants `_RESOURCE_SERIES`, `_FAMILIES` (`""` and `"init_"`), `_RUNNING` and `_CONTAINER_LABELS` at `src/devops_cli/grafana/service_dashboard.py:280` hold the two templates and the reference of the join, so the regular and the init branch cannot drift apart.

- `and on (namespace, pod, container)` keeps the left series only when the running series of the same container exists with the value 1. A container with value 0, or with no status series, drops out of its own branch.
- The right side of each join carries no matcher. The join names `namespace`, `pod` and `container`, so a running series of another namespace or another pod cannot match the left side. Proof: a `promtool test rules` 3.17.0 probe with a running pod of namespace `other` whose labels match the join gives `2.68435456E+10` (25 GiB), the same as the probe without that pod.
- `and` binds tighter than `or`: the Prometheus operator page lists `and` and `unless` above `or` in the binary operator precedence (https://prometheus.io/docs/prometheus/latest/querying/operators/, fetched 2026-12-18). The query reads `(regular and running) or (init and running)`. Proof: the probe gives 25 GiB (23 GiB from `agent` and 2 GiB from `publish`), and the same probe with the parentheses of a left-to-right parse of equal precedence, `((regular and running) or init) and init running`, gives `2.4696061952E+10` (23 GiB).
- One `(namespace, pod, container)` set is in one family only, because Kubernetes requires container names to be unique across the regular and the init containers of a pod (`validateContainers` and `validateInitContainers` of `pkg/apis/core/validation/validation.go`, "Names must be unique within regular and init containers", https://raw.githubusercontent.com/kubernetes/kubernetes/master/pkg/apis/core/validation/validation.go, fetched 2026-12-18). `or` therefore counts no container twice.
- Proof of the result: `promtool test rules` 3.17.0 on a probe with a running pod (`agent` 23 GiB limit, running 1; `publish` 2 GiB limit, running 1; working set 16 GiB and 1 GiB) and a pod of an ended Job (`publish` 2 GiB limit, running 0) gives the limit sum `2.68435456E+10` (25 GiB) and the per-container ratio `{container="agent", pod="devops-cli-implement-77-abcde"} 0.6956521739130435`. The pod of the ended Job is in neither.

### Keep `sum by (pod, container)` in the saturation ratio

The saturation query keeps `max(sum by (pod, container) (<use>) / sum by (pod, container) (<limits>))`. The numerator reads cAdvisor for each container with `container!=""`, which includes the init container `agent`; the denominator now reads the limit of the same container from the running containers. A pod with no limit series in either family has no denominator, so the ratio drops that pod.

### Leave the use queries unchanged

The issue reports that the use panel already counts each container, and its acceptance criteria name the request and limit series only. A running-state join on the use query would change the Use line and the headroom of every dashboard, also for workloads this issue does not name. No work is planned there. Whether cAdvisor keeps a working set series for a container that has stopped is not in this checkout, so it is an open question below, not a claim.

## Rejected alternatives

- **Filter on the pod phase: `and on (namespace, pod) (kube_pod_status_phase{phase="Running"} == 1)` around the union of the two families.** Rejected because a pod is in the phase `Pending` while its init container runs. Proof: the Kubernetes pod lifecycle page says a pod starts "in the Pending phase, moving through Running if at least one of its primary containers starts OK" (https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/, fetched 2026-12-18), and a `promtool test rules` 3.17.0 probe with a pod whose init container `agent` runs and whose `kube_pod_status_phase{phase="Running"}` is 0 returns no sample for the phase query and no sample for the saturation, where the running-state join returns `0.6956521739130435`.
- **Read both families with no running-state filter.** Rejected because the sums keep the pods of ended Jobs that still exist, which is the second defect of the issue. Proof: the same `promtool test rules` 3.17.0 probe gives the limit sum `2.8991029248E+10` (27 GiB) in place of `2.68435456E+10` (25 GiB); the extra 2 GiB is the `publish` limit of the pod of the ended Job, whose `kube_pod_container_status_running` is 0.
- **Join the regular family to the running series and leave the init family unfiltered.** Rejected for the same reason: the pod of the ended Job has the `publish` limit in the regular family only, so it stays in the sum.
- **Add the running-state join to the use queries as well.** Rejected because it changes the Use line, the saturation numerator and the headroom of every dashboard, which the issue does not ask for. Proof: the use selector of both resources is the one `_CONTAINERS` at `src/devops_cli/grafana/service_dashboard.py:279`, with `container!=""` (`git grep -n 'container!=""' src/devops_cli/grafana/service_dashboard.py` prints that one line), and `_Queries.use` at `src/devops_cli/grafana/service_dashboard.py:424-426` is what every capacity panel, the headroom tile and the saturation numerator read.

## Risks / Trade-offs

- The right side of each join reads the running-state gauges with no `namespace` or `pod` matcher. Prometheus reads the samples of the family in the query range whatever the matchers are, and the join drops the series of other pods and namespaces. A matcher there would make the query text longer and would not change the result. `promtool` accepts the query, and `lint_dashboard` reports no error on the build of a Job spec with the planned queries.
- The init resource families are marked EXPERIMENTAL in the kube-state-metrics documentation. The cluster of the environment repository holds the kube-state-metrics allowlists and already scrapes `kube_pod_init_container_status_terminated_reason`, which the repository reads at `src/devops_cli/roadmap/project_review/catalog.yaml:800`. The post-merge check reads the live series.
- The saturation panel keeps its `max` over the containers of each resource, so a runner Job that uses `agent` reads the share of the 23 GiB limit of `agent`, not the share of the 2 GiB limit of `publish`. That is the behavior the issue asks for.
- A restartable init container (a sidecar, `restartPolicy: Always`) is also in the init families. The running-state join counts it while it runs, as it counts any other container, and no panel changes for it.

## Open questions

- Whether cAdvisor keeps a `container_memory_working_set_bytes` series for a container that has stopped, while the pod still exists. If it does, the Use line and the headroom tile of a table count that series while the limit no longer counts the container. The issue reports that the use panel counts each container and asks for no change there; the live cluster of the environment repository shows the answer after the merge.
