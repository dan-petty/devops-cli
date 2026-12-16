# Tasks

## 1. Raise the WorkflowTemplate agent CPU and test workers

Kind: manifests. Reads: `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/configmap-roadmap-limits.yaml`, `docs/guidelines/kubernetes.md`, `docs/SERVICE_PATTERNS.md`, `src/devops_cli/roadmap/implement/implement_size.py`. Changes: `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`.

- [x] 1.1 In `k8s/devops/workflowtemplate-stage.yaml`, set the `agent` init container `resources.requests.cpu` and `resources.limits.cpu` to `"2"`, set `PYTEST_XDIST_AUTO_NUM_WORKERS` to `"2"`, and update the comments beside both values to name the 7-day throttled share measurement, the rule that the limit equals the request, and the rule that the worker count equals the limit.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.2 In `k8s/devops/workflowtemplate-roadmap-implement.yaml`, set the `agent` container `resources.requests.cpu` and `resources.limits.cpu` to `"4"`, set `PYTEST_XDIST_AUTO_NUM_WORKERS` to `"4"`, and update the comments beside both values to name the first row of `RUNNER_SIZES`, the rule that the limit equals the request, and the rule that the worker count equals the limit.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.3 Run the manifest validators on the rendered stack.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 2. Update the cluster document

Kind: documents. Reads: `docs/CLUSTER.md`, `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `src/devops_cli/roadmap/implement/implement_size.py`. Changes: `docs/CLUSTER.md`.

- [x] 2.1 In the Size paragraph of `docs/CLUSTER.md`, add the CPU sizing of the two WorkflowTemplate agents: 2 CPU request and limit with 2 workers for `roadmap-stage`, and 4 CPU request and limit with 4 workers for `roadmap-implement`, matching the first row of `RUNNER_SIZES`. State the 7-day throttled share evidence, the T3 target of under 25 %, the request-equals-limit and worker-equals-limit rules, and the `agent` semaphore of 2 with at most 8 CPU of request for two concurrent agents. Correct the stale 16Gi and T1-exception text in the same paragraph to the current 23Gi first row and 21Gi stage memory.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 In the Stage Jobs Template paragraph, set the `agent` resources to 2 CPU and 21Gi request and limit and name `PYTEST_XDIST_AUTO_NUM_WORKERS=2`. In the Implement Workflows paragraph, name the `agent` resources of 4 CPU and 23Gi request and limit and `PYTEST_XDIST_AUTO_NUM_WORKERS=4`.
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10225-warning-alert-cputhrottlinghigh/.openspec.yaml`. Changes: none.

- [x] 3.1 Run the lint target of the repository.
  - Verification: `$ make lint`
- [x] 3.2 Prove that the change folder is valid.
  - Verification: `$ openspec validate 10225-warning-alert-cputhrottlinghigh --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10225-warning-alert-cputhrottlinghigh` after every task is ticked and the checks pass.
- Pending an agent: after the release reaches the cluster and Argo CD syncs, run `kubectl -n devops get workflowtemplate roadmap-stage roadmap-implement -o yaml` and post in one comment on #10225 that the `roadmap-stage` `agent` container has CPU request 2, CPU limit 2 and `PYTEST_XDIST_AUTO_NUM_WORKERS=2`, and the `roadmap-implement` `agent` container has CPU request 4, CPU limit 4 and `PYTEST_XDIST_AUTO_NUM_WORKERS=4`.
- Pending an agent: 7 days after the release reaches the cluster, run `uv run devops prometheus query --json 'quantile(0.5, increase(container_cpu_cfs_throttled_periods_total{namespace="devops",container="agent",pod=~"devops-cli-stage-.*"}[7d]) / increase(container_cpu_cfs_periods_total{namespace="devops",container="agent",pod=~"devops-cli-stage-.*"}[7d]))'`, `uv run devops prometheus query --json 'max(increase(container_cpu_cfs_throttled_periods_total{namespace="devops",container="agent",pod=~"devops-cli-stage-.*"}[7d]) / increase(container_cpu_cfs_periods_total{namespace="devops",container="agent",pod=~"devops-cli-stage-.*"}[7d]))'`, `uv run devops prometheus query --json 'quantile(0.5, increase(container_cpu_cfs_throttled_periods_total{namespace="devops",container="main",pod=~"devops-cli-implement-.*-agent-.*"}[7d]) / increase(container_cpu_cfs_periods_total{namespace="devops",container="main",pod=~"devops-cli-implement-.*-agent-.*"}[7d]))'` and `uv run devops prometheus query --json 'max(increase(container_cpu_cfs_throttled_periods_total{namespace="devops",container="main",pod=~"devops-cli-implement-.*-agent-.*"}[7d]) / increase(container_cpu_cfs_periods_total{namespace="devops",container="main",pod=~"devops-cli-implement-.*-agent-.*"}[7d]))'`, and post the median and maximum throttled share of each agent in one comment on #10225; each median must be under 0.25 (T3).
