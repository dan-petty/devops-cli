# Proposal: #8213

## Why

The small row of `RUNNER_SIZES` (2 CPUs, 5Gi) cannot hold a test run of devops-cli. Job `devops-cli-implement-devops-cli-8128-cd2f92` had the small row, and the kernel killed its container `agent` at 5,068 of 5,120 MiB (`OOMKilled`, exit 137). The agent of a runner Job runs the checks of the repository (#8071), so a plan of few files can still lead it to run the whole suite. The file count of a plan does not predict the memory.

Measures of 2026-12-03:

- A run of `make test` with 2 workers, 2 CPUs and 12 GiB stopped at 75 % of the suite on the limit of 60 minutes: `memory.peak` 11,426 MiB, anonymous 9,273 MiB, anonymous with kernel 9,681 MiB. The memory still grew at about 200 MiB for each 4 minutes. So 2 workers need no less memory than 4.
- Job `devops-cli-implement-devops-cli-8122-95b189` had 4 CPUs and 11Gi. It made two complete runs of 19 minutes. The working set was 8,389 MiB and 8,342 MiB, which is 74.5 % of the limit and 8.80 GB.
- A Node repository (Job 45 of devcontainer-features) peaked at 591 MiB on the small row.

The review fact `prometheus.oom_kills_devops` reads `kube_pod_container_status_last_terminated_reason`. kube-state-metrics gives no series of that name for an init container, and `agent` is an init container. So the fact cannot see the kill.

## What Changes

- `RUNNER_SIZES` holds one row: 4 CPUs and 11Gi, the request equal to the limit (#7422), 4 workers. Its sample is the two complete runs of Job 8122, and `peak_bytes` is `int(8.80 * 10**9)`, which is at most 80 % of 11Gi.
- `SMALL_PLAN_MAX_FILES`, `plan_file_count`, `is_plan_path`, `runner_size` and the field `max_files` leave `implement_size.py`. The implement round reads no plan to size a Job. `fix_checks_row.py` uses the one row for fix-checks and fix-conflict Jobs.
- The admission policy `roadmap-service-jobs` admits 4 CPUs with 11Gi for `agent` and no other size. The table and the policy change in this one pull request.
- The query of `prometheus.oom_kills_devops` joins `kube_pod_init_container_status_terminated_reason`, `kube_pod_container_status_terminated_reason` and `kube_pod_container_status_last_terminated_reason` with `or`, over a subquery `[{range}:5m]`.
- `docs/CLUSTER.md` says that the table has one row.
- This change adds no gate, cap or retry.

## Capabilities

- `roadmap-implement-job/runner-job`: RENAMED and MODIFIED requirement "The Service sizes the runner Job from the plan" (new name "The Service gives the runner Job one row of resources"); REMOVED requirement "The files of a plan are the paths in its tasks".

## Impact

- Each runner Job of the Service (implement, fix-checks, fix-conflict, infra plan and apply) requests 4 CPUs and 11Gi. The cluster has 107 GiB of free request, so 8 such pods fit. `roadmap.model_jobs` is 6 and `roadmap.implement.max_parallel_jobs` is 1 for each repository, so at most 66 GiB are in use at once.
- A Job of a Node repository now requests more than it needs. The cost is a place on the node, not a failure.
- The review reports an OOM kill of an init container, and still reports the `Completed` and `Error` ends and the kills of a container that restarted as before.
- A running Job of the old row keeps its size, because the admission policy admits an update that keeps the pod template.

## Feasibility

The premise holds on `origin/main` at `bf4f26b5b`:

- `src/devops_cli/roadmap/implement/implement_size.py` holds the two rows, `SMALL_PLAN_MAX_FILES = 10`, `plan_file_count` and `runner_size`. `implement_submit.py` sizes each Job with `runner_size(plan_file_count(tasks))`.
- `k8s/devops/roadmap-service/admissionpolicy.yaml` admits `2`/`5Gi` and `4`/`11Gi`.
- `catalog.yaml` reads `kube_pod_container_status_last_terminated_reason` for `prometheus.oom_kills_devops`. A live query over 7 days of the form with the three metrics returned `agent OOMKilled 1`, `agent Error 5`, `service OOMKilled 9`, `service Error 4` and many `Completed` rows.
- The new test of the query fails on this base: the old query returns no row for an init container.
- No open pull request and no branch of origin holds this issue.

## Existing Tool Considered

PromQL `or` and a subquery cover the query, and `promtool test rules` proves it. The sizing needs no new library: the change removes code.
