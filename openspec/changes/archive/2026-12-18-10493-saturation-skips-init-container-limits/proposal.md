# Fix the saturation and limit panels for init containers

## Why

Issue #10493 reports that the saturation, request, limit and headroom panels of a service dashboard read only `kube_pod_container_resource_{limits,requests}`. kube-state-metrics gives the limits and requests of an init container in its own families, `kube_pod_init_container_resource_{limits,requests}`, and the template reads neither (`_RESOURCE_SERIES` of `src/devops_cli/grafana/service_dashboard.py:280`). A runner Job does its work in init container `agent`, so the panels of a runner Job table count only container `publish`.

The issue reports two effects from the live cluster. Over 7 days with the pod pattern of the runner Jobs, the memory saturation reads at most 19 % (container `publish`), while the use of `agent` reaches 16 GB. On 2026-12-17 at about 21:00 UTC no runner pod runs, and the memory limit sum reads 48 GiB, because the sums hold the pods of ended Jobs, succeeded or failed, that still exist.

## What Changes

- `src/devops_cli/grafana/service_dashboard.py`: `_RESOURCE_SERIES` names each of the two kube-state-metrics families. A new method `_Queries._running_series` pairs each family with the running state of the same container (`kube_pod_container_status_running == 1` for a regular container, `kube_pod_init_container_status_running == 1` for an init container) on `namespace`, `pod` and `container`, and joins the two families with `or`. `_Queries.resource_series` (the Request and the Limit line) and `_Queries.saturation` read that union, so the Limit, Request, Saturation and Headroom panels count the requests and the limits of the containers that run, init container `agent` included, and drop the pods whose container does not run.
- `tests/grafana/test_service_dashboard.py` gains two tests of the generated queries of a `Job` spec: each request, limit and saturation query reads both families with `or`, and each family joins the running state of its own container.
- `tests/fixtures/dashboard_queries/service-template-job.yaml` is a new promtool case file for the dashboard that the template builds from a runner Jobs spec. Its cases hold the memory saturation on container `agent` while it runs, the memory limit and the memory headroom of the containers that run, and the pod of an ended Job that no panel counts.
- `docs/DESIGN.md`, the row "Service dashboard" of the feature table, gains one sentence on the families and the running-state join of the resource queries.
- The change alters the PromQL that a generated service dashboard holds. That is observable Grafana behavior, so the change carries a spec delta for `service-dashboard-template`. It defines no new field, command or option.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `service-dashboard-template`: three requirements are added. A request and a limit query reads the regular and the init container families combined with `or`. A resource query counts only the containers that run, and each family joins the running state of its own container. The saturation, limit and headroom queries count the limits of the running containers.

## Impact

- `src/devops_cli/grafana/service_dashboard.py`
- `tests/grafana/test_service_dashboard.py`
- `tests/fixtures/dashboard_queries/service-template-job.yaml` (new)
- `docs/DESIGN.md`
- No change to the panels' titles, units, thresholds, legends or colors, to `ServiceSpec`, to the recording rules, or to the committed dashboards of `k8s/devops/dashboards/`, which no service spec of this repository builds (`git grep -n "Saturation: highest share of a container limit" -- k8s` prints no line).
- No new dependency and no new setting. The repository already reads an init container family at `src/devops_cli/roadmap/project_review/catalog.yaml:800`, and that query is not part of this change.

## Feasibility

**Premise verdict:** holds

- The template reads one family on the base tree. `_RESOURCE_SERIES` at `src/devops_cli/grafana/service_dashboard.py:280-283` holds `kube_pod_container_resource_{kind}` only. `git grep -n _RESOURCE_SERIES src tests` prints 3 lines of `src/devops_cli/grafana/service_dashboard.py`: the constant at `:280`, its use in `_Queries.resource_series` at `:416`, and its use in `_Queries.saturation` at `:430`. A probe with `uv run python -` that builds `service_dashboard(ServiceSpec(uid="probe", ..., kind="CronJob", workload="devops-cli-runner", pods="devops-cli-(implement|fix-checks)-.*"))` prints `kube_pod_container_resource_limits{namespace="devops", pod=~"devops-cli-(implement|fix-checks)-.*", resource="memory"}` in the memory saturation, the memory limit line and the memory headroom tile, with no `kube_pod_init_container` series and no running-state filter.
- kube-state-metrics documents the four families: `kube_pod_container_resource_limits`, `kube_pod_container_resource_requests`, `kube_pod_init_container_resource_limits` and `kube_pod_init_container_resource_requests` are gauges with the labels `namespace`, `pod`, `container`, `uid`, `resource` and `unit`, and `kube_pod_container_status_running` and `kube_pod_init_container_status_running` are stable gauges with the labels `namespace`, `pod`, `container` and `uid` (https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md, fetched 2026-12-18). The init resource families are marked EXPERIMENTAL in that table.
- `promtool test rules` (promtool 3.17.0) evaluates the planned queries on a temporary probe file with a running runner Job pod (init container `agent` with the limit 24696061952 = 23 GiB and `kube_pod_init_container_status_running` 1, container `publish` with the limit 2147483648 = 2 GiB and `kube_pod_container_status_running` 1), a pod of an ended Job (`publish` with the limit 2 GiB and `kube_pod_container_status_running` 0) and a running pod of another namespace. The limit sum reads `2.68435456E+10` (25 GiB) and the per-container ratio reads `{container="agent", pod="devops-cli-implement-77-abcde"} 0.6956521739130435`; the pod of the ended Job and the pod of the other namespace are in neither.
- The same probe without the running-state join reads `2.8991029248E+10` (27 GiB) for the limit sum: it adds the 2 GiB limit of the container that does not run. The probe with `and on (namespace, pod) (kube_pod_status_phase{phase="Running"} == 1)` in place of the running-state join reads no sample for a pod whose init container runs and whose phase is `Pending`.
- The Kubernetes pod lifecycle page says a pod starts "in the Pending phase, moving through Running if at least one of its primary containers starts OK" (https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/, fetched 2026-12-18). A pod is therefore Pending while its init container runs.
- The Prometheus operator page lists `and` and `unless` above `or` in the binary operator precedence (https://prometheus.io/docs/prometheus/latest/querying/operators/, fetched 2026-12-18). The query reads `(regular and running) or (init and running)`.
- `validateContainers` and `validateInitContainers` of `pkg/apis/core/validation/validation.go` of kubernetes require container names to be unique across the regular and the init containers of a pod ("Names must be unique within regular and init containers", https://raw.githubusercontent.com/kubernetes/kubernetes/master/pkg/apis/core/validation/validation.go, fetched 2026-12-18). One `(namespace, pod, container)` set is therefore in one family only, and `or` counts no limit twice.
- The planned queries pass the repository linter: an `uv run python -` probe that replaces the four resource selectors of a Job spec build and calls `lint_dashboard(load_dashboard(dashboard))` prints `errors: []`.
- The fixture of the plan passes `promtool test rules` 3.17.0 through `promtool_file_for_dashboard`: memory saturation `0.6956521739130435`, memory limit `26843545600` (25 GiB), memory request `7516192768` (7 GiB), memory headroom `8589934592` (8 GiB).
- The live values of the issue (a saturation of at most 19 %, the 16 GB use of `agent`, the 48 GiB limit sum at about 21:00 UTC on 2026-12-17) are issue data. This checkout holds no credential or access to the cluster Prometheus; the post-merge check of `tasks.md` reads it.

## Existing Tool Considered

The alternatives check of 2026-12-17 in the issue body records verdict none: its searches found no open tool or library that reads init container resources in a Grafana service dashboard query. kube-state-metrics is the open, maintained metric source and already serves both families; the template holds the PromQL of the project's own panels, so the change edits `src/devops_cli/grafana/service_dashboard.py` and adds one promtool case file. `promtool` (promtool 3.17.0) is the open test tool of the dashboard queries and stays the test tool. Cost to build, keep and fix a new tool: 0 tokens and no elapsed time, because no tool is built. Internal code deleted: none; `_RESOURCE_SERIES` keeps its name and gains the prefix of the two families.
