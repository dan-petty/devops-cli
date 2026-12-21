# Design

## Context

`src/devops_cli/roadmap/project_review/catalog.yaml` holds the queries of the project review.
`catalog.py` loads and validates it, and `dispatch.py` fills the placeholders, checks `not_before`
and probes a `base` metric when a query gives no series.

#10855 closed as completed scoped the four runner facts to the labels `roadmap.devops-cli/owner`
and `roadmap.devops-cli/repo` in `kube_job_labels` or `kube_pod_labels` and removed their fixed
namespace matchers (`openspec/specs/roadmap-project-review-namespaces/spec.md:54-69`). The
implement row of the Service now creates WorkflowTemplate `roadmap-implement` Workflows
(`docs/CLUSTER.md:93`). Each Workflow has three ordered step pods (`prepare`, `agent`, `publish`;
`k8s/devops/workflowtemplate-roadmap-implement.yaml:118-123`), and each pod has the containers
`main`, `wait` and `gateway-proxy` (`docs/CLUSTER.md:93`). Argo puts the Workflow name on each
pod as the label `workflows.argoproj.io/workflow`. The Workflow name is
`devops-cli-implement-<slug>-<item>-<hex>` (`src/devops_cli/k8s/cluster_job.py:191-193` and
`:568-597`), and each step pod has the repository labels
(`k8s/devops/workflowtemplate-roadmap-implement.yaml:132-138` and `:237-243`).

The three facts still read the old Job series and the `runner|agent` containers
(`catalog.yaml:566-583` and `:1121-1154`). The SLO 2 fact `prometheus.runner_jobs_slo2` stays a
Job fact; this change does not touch it.

## Goals / Non-Goals

**Goals:**

- Count each implement Workflow of the repository that started in the window once.
- Measure the memory and CPU of the containers of the implement Workflow pods of the repository.
- Keep the repository label scope and the `not_before` guard of the facts.
- Keep the `runner_jobs` disagreement comparable with the Service implement counter.

**Non-Goals:**

- Change SLO 2, `prometheus.runner_jobs_slo2` or the runner Jobs of the other rows.
- Count manual implement or runner Jobs that a person starts.
- Add a metric, a label, a Python code path or a dependency.

## Decisions

- The Workflow filter is the pod label `label_workflows_argoproj_io_workflow=~"devops-cli-implement-.+"`
  in `kube_pod_labels`, together with the matchers `label_roadmap_devops_cli_owner="{owner_label}"`
  and `label_roadmap_devops_cli_repo="{repo_label}"`. The query holds no fixed namespace, as
  `openspec/specs/roadmap-project-review-namespaces/spec.md:54` requires. The Workflow pods exist
  only in namespace `devops`, and the repository labels select the pods of the review.
- `prometheus.runner_jobs_started` counts a Workflow once by its Workflow label:
  `max_over_time(kube_pod_start_time[...])` joins the Workflow label from `kube_pod_labels` with
  `group_left`, `min by (label_workflows_argoproj_io_workflow)` gives the start of the first step
  pod, and the query counts the Workflows whose start is at or after `time() - {range}`. It uses:
  ```promql
  count(
    min by (label_workflows_argoproj_io_workflow) (
      max by (namespace, pod) (max_over_time(kube_pod_start_time{
      pod=~"devops-cli-implement-.+"}[{range}]))
      * on (namespace, pod) group_left (label_workflows_argoproj_io_workflow)
      max by (namespace, pod, label_workflows_argoproj_io_workflow) (
      max_over_time(kube_pod_labels{
      label_workflows_argoproj_io_workflow=~"devops-cli-implement-.+",
      label_roadmap_devops_cli_owner="{owner_label}",
      label_roadmap_devops_cli_repo="{repo_label}"}[{range}]))
    ) >= time() - {range}
  )
  ```
  The base becomes
  `kube_pod_labels{label_workflows_argoproj_io_workflow=~"devops-cli-implement-.+", label_roadmap_devops_cli_repo!=""}`.
  It is a metric of the query, and it keeps the guard of #10855: a lost label allowlist gives
  `skipped`, not a false 0. `not_before` becomes `2026-12-08T22:50:00Z`, the first time of the pod
  label series, because the fact is now a pod fact.
- `prometheus.runner_memory_p90` keeps its `max by (namespace, pod)` peak and its join on
  `kube_pod_labels`, changes the container filter to `container=~"main|wait|gateway-proxy"`, and
  changes the pod filter to `pod=~"devops-cli-implement-.+"`. `prometheus.runner_cpu_max` makes
  the same two changes inside its subquery, so each step joins the pods that exist at that step.
  Both keep `not_before` `2026-12-08T22:50:00Z`.
- The definition texts say "implement Workflows", the three container names and the first time of
  the pod labels. The `runner_jobs` disagreement definition says that the Service counts each
  implement run once and the Workflow count counts its three step pods once, and that the right
  fact is skipped before `2026-12-08T22:50:00Z`.
- The tests use the existing `promtool test rules` helper. Workflow pod fixtures add the label
  `label_workflows_argoproj_io_workflow` to `kube_pod_labels` and use `kube_pod_start_time` series
  for the step pods.

## Risks / Trade-offs

- A Workflow that started before the window can have a later step pod that started in the window.
  The `min by` over all pod start series of the Workflow keeps the earlier start, so the Workflow
  does not count. A retried step whose earlier pod series left the range could count, which is
  rare within the retention of a Workflow pod (30 minutes after the end, `docs/CLUSTER.md:93`) and
  below the 0.1 tolerance of the disagreement.
- `kube_pod_start_time` is a STABLE metric of kube-state-metrics, but the issue data did not show
  a live value of that series. The post-merge check reads the fact after the release; a missing
  series needs the kube-state-metrics allowlist of the environment repository.
- A Workflow with no step pod in the window gives no series for the query. The base probe keeps a
  repository with no Workflow pod in the window at 0 when another Workflow pod label exists.

## Rejected alternatives

- Count Workflow pods rather than distinct Workflows. `k8s/devops/workflowtemplate-roadmap-implement.yaml:118-123`
  gives each Workflow three step pods, and the issue live query counts 100 pods of `dan-petty/devops-cli`
  against 40.13 reports of `devops_cli_service_implement_jobs_total`. The `runner_jobs` tolerance
  is 0.1 (`src/devops_cli/roadmap/project_review/catalog.yaml:1288`), so the disagreement would fire.
- Use `argo_workflows_workflowtemplate_triggered_total` or `argo_workflows_gauge`. Their label
  sets hold the WorkflowTemplate name and the phase, not the repository
  (`tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml:476-516`), and the fixture
  `argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve", phase="Failed"}`
  cannot select `dan-petty/devops-cli` or count per Workflow name.
- Keep `kube_pod_labels{label_roadmap_devops_cli_repo!=""}` alone as the base of
  `runner_jobs_started`. The query no longer reads a Job, and the labels alone cannot show
  whether `kube_pod_start_time` has a series. The Workflow label matcher keeps the base on a
  series of the Workflow pods.
- Add `namespace="devops"` to the three queries. #10855 closed as completed removed the fixed
  namespace to keep the repository labels as the scope
  (`openspec/specs/roadmap-project-review-namespaces/spec.md:54`); the fixed namespace would also
  make the facts fail the catalog test of fixed namespaces.

## Open Questions

None.
