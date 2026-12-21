# Proposal: #10906

## Why

The project review runner facts count Kubernetes Jobs and read the `runner|agent` containers of
the implement step. The implement step now runs as Argo Workflow pods in namespace `devops`
(#3105 closed as completed, #6594 closed as completed), and those pods hold the containers
`main`, `wait` and `gateway-proxy`. The Job count shows about 5% of the runs, and the memory and
CPU facts are skipped with no series. The repository label scope that #10855 closed as completed
added stays.

## What Changes

- `prometheus.runner_jobs_started` counts the implement Workflows of the repository whose first
  pod started at or after the window start. It selects the pods by the Workflow pod label
  `workflows.argoproj.io/workflow` with the value `devops-cli-implement-*` and by the repository
  labels in `kube_pod_labels`, and counts each Workflow once. Its `not_before` becomes
  `2026-12-08T22:50:00Z`.
- `prometheus.runner_memory_p90` and `prometheus.runner_cpu_max` read the containers `main`,
  `wait` and `gateway-proxy` of the implement Workflow pods of the repository. They keep the
  `kube_pod_labels` join on `{owner_label}` and `{repo_label}` and name no `runner|agent`
  container.
- The definitions of the three facts and of the `runner_jobs` disagreement name the Workflow pods
  and the container names.
- The tests of these facts use Workflow pod series, and the runner fact label test finds the
  Workflow pod facts.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review`: the runner Workflow count requirement, the runner pod container
  requirement and the `runner_jobs` disagreement requirement.
- `roadmap-project-review-namespaces`: the runner fact label requirement names Workflow pods and
  the pod start metric in its scenarios.

## Impact

The runner facts count the implement Workflows of the repository and measure the containers of
their pods. A window that starts before `2026-12-08T22:50:00Z` skips the pod facts. The
`runner_jobs` disagreement compares the Service implement counter with one count for each
Workflow. The change touches `src/devops_cli/roadmap/project_review/catalog.yaml` and
`tests/roadmap/project_review/test_review_catalog.py`, and adds no dependency.

## Feasibility

**Premise verdict:** holds

- `k8s/devops/workflowtemplate-roadmap-implement.yaml:118-123` defines the three ordered step
  pods `prepare`, `agent` and `publish`; `:230-256` defines the `agent` step with the sidecar
  `gateway-proxy`; `docs/CLUSTER.md:93` records the `wait` container of Argo in each implement
  pod and the sidecar `gateway-proxy`.
- `src/devops_cli/k8s/cluster_job.py:191-193` and `:568-597` give the implement Workflow the
  name `devops-cli-implement-<slug>-<item>-<hex>` and the labels `roadmap.devops-cli/owner` and
  `roadmap.devops-cli/repo`. `k8s/devops/workflowtemplate-roadmap-implement.yaml:132-138` and
  `:237-243` put the same labels on the step pods.
- `src/devops_cli/roadmap/project_review/catalog.yaml:566-583` still reads
  `kube_job_status_start_time` with `job_name=~"devops-cli-implement-.+"`; `:1121-1154` reads
  `container=~"runner|agent"` with `pod=~"devops-cli-(implement|runner)-.+"`; `:1285-1293` pairs
  `prometheus.runner_jobs_started` with `prometheus.implement_runner_jobs`.
- Live Prometheus on 2026-12-21 from the issue:
  `kube_pod_labels{label_workflows_argoproj_io_workflow=~"devops-cli-implement-.+"}` counts 100
  pods for `dan-petty/devops-cli` in 7 days,
  `container_memory_working_set_bytes{namespace="devops", container=~"runner|agent",
  pod=~"devops-cli-(implement|runner)-.+"}` has no series in 5 days, and
  `devops_cli_service_implement_jobs_total{repo="dan-petty/devops-cli"}` is 40.13 against 2 Jobs.
- `promtool` 3.17.0 evaluated the planned queries over fixture series on 2026-12-21. The
  `runner_jobs_started` query gave 1 for one implement Workflow of `example/project` with three
  step pods in the window, and counted no old Workflow, no Workflow of another repository and no
  stage Workflow. The memory and CPU queries gave the value of the repository pod over the
  containers `main`, `wait` and `gateway-proxy`, and counted no pod of another repository and no
  `runner` or `agent` container.

## Existing Tool Considered

PromQL label matchers, `and on (namespace, pod)` joins and `group_left` with the
kube-state-metrics metrics `kube_pod_start_time` and `kube_pod_labels`, and `promtool test rules`
(promtool 3.17.0) for the fact queries. The kube-state-metrics pod metric list documents
`kube_pod_start_time` as a stable gauge with the pod start time
(https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md).
The change adds no code path, no dependency and no metric label. It deletes no Python code; it
replaces the Job and `runner|agent` selectors in
`src/devops_cli/roadmap/project_review/catalog.yaml`.
