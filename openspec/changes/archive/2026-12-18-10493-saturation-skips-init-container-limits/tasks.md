# Tasks

## 1. The resource queries read the running containers of both families

Kind: behavior. Reads: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`. Changes: `tests/grafana/test_service_dashboard.py`, `src/devops_cli/grafana/service_dashboard.py`.

- [x] 1.1 Write the two failing tests first in `tests/grafana/test_service_dashboard.py`. Both build `service_dashboard(_spec(namespace="devops", workload="devops-cli-runner", kind="Job", pods="devops-cli-(implement|fix-checks)-.*"))` and read the queries with `_by_title` and `targets`.
  - `test_each_resource_query_reads_the_running_containers_and_the_init_containers`: read the targets of the panels "Saturation: highest share of a container limit" (refId A for memory, B for CPU), "Memory: use, request and limit" (B and C), "CPU: use, request and limit" (B and C) and the tiles "Headroom: memory under the limit" (A) and "Headroom: CPU under the limit" (A). For each of the 8 queries, assert that it holds the regular branch `kube_pod_container_resource_<kind>{namespace="devops", pod=~"devops-cli-(implement|fix-checks)-.*", resource="<resource>"} and on (namespace, pod, container) (kube_pod_container_status_running == 1)`, that it holds the init branch `kube_pod_init_container_resource_<kind>{...same selector...} and on (namespace, pod, container) (kube_pod_init_container_status_running == 1)`, and that the init branch comes after ` or `.
  - `test_saturation_limit_and_headroom_count_the_limits_of_the_running_containers`: with `limits` the union of the two memory limit branches of the query above, assert that the memory saturation refId A is `max(sum by (pod, container) (container_memory_working_set_bytes{namespace="devops", pod=~"devops-cli-(implement|fix-checks)-.*", container!=""}) / sum by (pod, container) (<limits>))`, that the memory Limit line refId C is `sum(<limits>)`, that the memory Request line refId B is `sum(<the same union for requests>)`, and that the tile "Headroom: memory under the limit" refId A is `sum(<limits>) - sum(container_memory_working_set_bytes{namespace="devops", pod=~"devops-cli-(implement|fix-checks)-.*", container!=""})`.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k running_containers` (fails before 1.2: the queries read `kube_pod_container_resource_<kind>` only and hold no running-state join; passes after 1.2)
- [x] 1.2 Change `src/devops_cli/grafana/service_dashboard.py`.
  - At `_RESOURCE_SERIES` (line 280), add the family placeholder: `'kube_pod_{family}container_resource_{kind}{{namespace="$namespace", pod=~"{pods}", resource="{resource}"}}'`. Next to it, add the constants `_FAMILIES: Final[tuple[str, ...]] = ("", "init_")`, `_RUNNING: Final = "kube_pod_{family}container_status_running == 1"` and `_CONTAINER_LABELS: Final = "namespace, pod, container"`, each with a one-line comment on the two kube-state-metrics families and the running state of a container.
  - Add `_Queries._running_series(self, kind: str, resource: str) -> str`: it reads `pods = _pods(self._spec)` and joins, with `" or "`, the two branches `f"{_RESOURCE_SERIES.format(family=family, kind=kind, pods=pods, resource=resource)} and on ({_CONTAINER_LABELS}) ({_RUNNING.format(family=family)})"` for `family` in `_FAMILIES`.
  - `_Queries.resource_series` returns `f"sum({self._running_series(kind, resource)})"` and its docstring says "of the containers that run". `_Queries.saturation` reads `limits = self._running_series("limits", resource)` and keeps `max(sum by (pod, container) (<use>) / sum by (pod, container) (<limits>))`. Do not change `_Queries.use`, `_Queries._use`, the panel titles, descriptions, units, legends or the headroom expression `f"{queries.resource_series('limits', resource)} - {queries.use(resource)}"`.
  - Keep every line at 100 characters or fewer. Do not add a helper module or a setting.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run ruff check src/devops_cli/grafana/service_dashboard.py tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run mypy src/devops_cli/grafana/service_dashboard.py`

## 2. A promtool case file for a table of runner Jobs

Kind: tests. Reads: `tests/fixtures/dashboard_queries/service-template.yaml`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, `docs/TESTING.md`, `src/devops_cli/prometheus/dashboard_queries.py`. Changes: `tests/fixtures/dashboard_queries/service-template-job.yaml` (new).

- [x] 2.1 Add `tests/fixtures/dashboard_queries/service-template-job.yaml`. Its `spec` is `uid: service-template-job`, `title: "Runner Jobs: saturation and capacity"`, `description: "The saturation and the capacity of the runner Jobs."`, `namespace: devops`, `workload: devops-cli-runner`, `slo_target: "0.99"`, `kind: CronJob`, `pods: "devops-cli-(implement|fix-checks)-.*"`, `logs: false`. Give it one group with `name: the saturation and the limit read the init container agent of a running runner Job`, `interval: 1m` and `shape: snapshot_gauge`.
  - The `input_series` of the group: `kube_pod_init_container_resource_limits` and `kube_pod_init_container_resource_requests` for pod `devops-cli-implement-77-abcde`, container `agent`, resource `memory`, unit `byte` with `values: '24696061952x10'` and `'6442450944x10'`; `kube_pod_init_container_status_running` for the same pod and container with `values: '1x10'`; `kube_pod_container_resource_limits` and `kube_pod_container_resource_requests` for the same pod, container `publish`, resource `memory`, unit `byte` with `values: '2147483648x10'` and `'1073741824x10'`; `kube_pod_container_status_running` for the same pod and container with `values: '1x10'`; `container_memory_working_set_bytes` for the same pod, container `agent` with `values: '17179869184x10'` and container `publish` with `values: '1073741824x10'`. Add the pod of an ended Job: `kube_pod_container_resource_limits` and `kube_pod_container_resource_requests` for pod `devops-cli-fix-checks-78-fghij`, container `publish`, resource `memory`, unit `byte` with `values: '2147483648x10'` and `'1073741824x10'`, and `kube_pod_container_status_running` for the same pod and container with `values: '0x10'`. Name the labels `container`, `namespace`, `pod`, `resource`, `unit` on the resource series and `container`, `namespace`, `pod` on the status series.
  - Four `promql_expr_test` cases, each `eval_time: 5m`, with `expr` copied from the build of that spec after 1.2 (the test refuses an `expr` that is not the query of its target):
    - panel `Saturation: highest share of a container limit`, refId A: `exp_samples` `{}` with value `0.6956521739130435`, the share of the 16 GiB working set of `agent` in its 23 GiB limit.
    - panel `Memory: use, request and limit`, refId B: `{}` with value `7516192768`, the 6 GiB request of `agent` and the 1 GiB request of `publish`.
    - panel `Memory: use, request and limit`, refId C: `{}` with value `26843545600`, the 23 GiB limit of `agent` and the 2 GiB limit of `publish`, with no 2 GiB limit of the pod of the ended Job.
    - panel `Headroom: memory under the limit`, refId A: `{}` with value `8589934592`, that limit less the 17 GiB working set.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -k "service-template-job"`

## 3. The design record of the service dashboard

Kind: documents. Reads: `docs/DESIGN.md`. Changes: `docs/DESIGN.md`.

- [x] 3.1 In the row "Service dashboard" of the feature table of `docs/DESIGN.md` (line 283), add one sentence after the sentence "The field `pods` gives a pattern of the pod names in place of it, for pods that no kind names (#10458).": the saturation, request, limit and headroom queries read the limits and the requests of the regular containers (`kube_pod_container_resource_{limits,requests}`) and of the init containers (`kube_pod_init_container_resource_{limits,requests}`), and each family joins the running state of its own container (#10493). Add `#10493` to the issue list of the row. Do not change the other rows.
  - Verification: `$ uv run pre-commit run --files docs/DESIGN.md`
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10493-saturation-skips-init-container-limits/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the tests of the template, of the dashboard lint and of the dashboard queries.
  - Verification: `$ uv run pytest -n 4 tests/grafana tests/prometheus/test_dashboard_queries.py`
- [x] 4.2 Run the repository lint target, which runs the manual hooks including `openspec-validate` and the markdown checks over all files.
  - Verification: `$ make lint`

## Workflow follow-up

- The intake comment of #10493 names the scope `grafana` of the title and says `.github/labels.yml` declares no `scope/grafana` label. This change adds no label: that file is written from the Copier answers (`copier update --data scopes=...`, `.github/labels.yml:7-10`), which is not part of the resource queries of the template. No follow-up issue names it yet.
- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10493-saturation-skips-init-container-limits`.
- Pending an agent: after the release that carries this change is deployed and the environment tree regenerates its service dashboards from it, run `uv run devops prometheus query 'max by (container) (sum by (pod, container) (container_memory_working_set_bytes{namespace="devops", pod=~"devops-cli-.+", container!=""}) / sum by (pod, container) (kube_pod_container_resource_limits{namespace="devops", pod=~"devops-cli-.+", resource="memory"} and on (namespace, pod, container) (kube_pod_container_status_running == 1) or kube_pod_init_container_resource_limits{namespace="devops", pod=~"devops-cli-.+", resource="memory"} and on (namespace, pod, container) (kube_pod_init_container_status_running == 1)))' --json` while a runner Job runs, and post the rows in one comment on #10493. A row with container `agent` shows that the memory saturation of a runner Job reads its init container while it runs.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
