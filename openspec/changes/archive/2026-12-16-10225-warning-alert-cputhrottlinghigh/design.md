# Design

## Context

- `WorkflowTemplate` `roadmap-stage` sets the `agent` init container to a 250m CPU request, a 1 CPU limit and `PYTEST_XDIST_AUTO_NUM_WORKERS` `1` (`k8s/devops/workflowtemplate-stage.yaml:290-291,312-317`), with 21Gi memory request and limit (`:309-317`).
- `WorkflowTemplate` `roadmap-implement` sets the `agent` container to a 2 CPU request, a 2 CPU limit and `PYTEST_XDIST_AUTO_NUM_WORKERS` `2` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:273-274,302-308`), with 23Gi memory request and limit (`:302-308`).
- Alert #10225 reports 70.22 % throttling for an implement agent pod. The issue comment of 2026-12-16 reports a 7-day median and maximum throttled share of 0.65 and 0.83 over 14 stage pods at 1 CPU, and 0.28 and 0.74 over 15 implement pods at 2 CPU. T3 of `docs/guidelines/kubernetes.md:31` asks for under 25 % over 7 days.
- The repository requires each CPU limit to equal its request (#7422; `openspec/specs/roadmap-implement-job/runner-job/spec.md:200-205`), a CPU request on each container (`docs/SERVICE_PATTERNS.md:111`), and `PYTEST_XDIST_AUTO_NUM_WORKERS` to equal the CPU limit (`openspec/specs/roadmap-stage/job/spec.md:368-373`).
- The first row of `RUNNER_SIZES` is 4 CPU and 23Gi (`src/devops_cli/roadmap/implement/implement_size.py:75-80`). The `agent` semaphore of ConfigMap `roadmap-limits` is 2 (`k8s/devops/configmap-roadmap-limits.yaml:11`).

## Goals / Non-Goals

**Goals:**

- Set the stage `agent` CPU request and limit to 2 and `PYTEST_XDIST_AUTO_NUM_WORKERS` to 2.
- Set the implement `agent` CPU request and limit to 4 and `PYTEST_XDIST_AUTO_NUM_WORKERS` to 4.
- Keep each CPU limit equal to its request, each worker count equal to the CPU limit, and each memory value unchanged.
- Keep the two concurrent agents at no more than 8 CPU of request.

**Non-Goals:**

- Change `RUNNER_SIZES`, the Service runner Jobs, CronJob `devops-cli-runner`, the project-review Workflow, or the admission policy.
- Remove a CPU limit.
- Add a test that asserts a manifest value.

## Decisions

- **Stage agent: 2 CPU request, 2 CPU limit, 2 workers.** The 7-day median and maximum throttled share at 1 CPU is 0.65 and 0.83 (issue comment of 2026-12-16), so doubling the CPU gives headroom toward the T3 target of under 25 % (`docs/guidelines/kubernetes.md:31`). The request equals the limit (#7422), and the worker count equals the limit (#9223). The current values are at `k8s/devops/workflowtemplate-stage.yaml:290-291,312-317`.
- **Implement agent: 4 CPU request, 4 CPU limit, 4 workers.** The 7-day median and maximum throttled share at 2 CPU is 0.28 and 0.74 (issue comment of 2026-12-16), so doubling the CPU gives headroom toward T3. It also matches the first row of `RUNNER_SIZES` (4 CPU and 23Gi, `src/devops_cli/roadmap/implement/implement_size.py:75-80`), so the WorkflowTemplate and the Service runner Job ladder agree. The current values are at `k8s/devops/workflowtemplate-roadmap-implement.yaml:273-274,302-308`.
- **Keep the memory limits at 21Gi and 23Gi.** Memory was sized from the 7-day peak plus 50 % (#9828; `k8s/devops/workflowtemplate-stage.yaml:309-311` and `src/devops_cli/roadmap/implement/implement_size.py:70-73`). Memory is not the signal of #10225. The post-merge check watches memory and OOM as well as throttling.
- **Verify with manifest validators and live checks, not a manifest-value test.** `docs/TESTING.md:61-62` forbids a test that asserts a manifest value. No test in this checkout asserts the stage worker count; the #9223 stage Job rule and test went with the move to a WorkflowTemplate (#6594).

## Rejected alternatives

- **Remove the CPU limit (the design in #10225).** This breaks `docs/SERVICE_PATTERNS.md:111` (BG4 CPU request), `openspec/specs/roadmap-implement-job/runner-job/spec.md:200-205` (request equals limit and workers equal limit), and `openspec/specs/roadmap-stage/job/spec.md:368-373` (workers equal CPU limit). `docs/guidelines/kubernetes.md:79` names the CPU limit as the CFS quota and T3 as the guard, so the change sizes the limit instead of removing it.
- **Raise only the CPU limit and keep the current request.** The stage request of 250m with a limit of 2, or the implement request of 2 with a limit of 4, violates `openspec/specs/roadmap-implement-job/runner-job/spec.md:200-205` (#7422). The scheduler places a pod by its request, not its limit (`docs/guidelines/kubernetes.md:92`), so the node room check would not cover the limit.
- **Raise the agents to 8 CPU.** The implement agent measured a median throttled share of 0.28 and a maximum of 0.74 at 2 CPU (issue comment of 2026-12-16), and 4 CPU matches the first row of `RUNNER_SIZES` (`src/devops_cli/roadmap/implement/implement_size.py:75-80`). With the `agent` semaphore of 2 (`k8s/devops/configmap-roadmap-limits.yaml:11`), two 8 CPU agents would request 16 CPU, the full allocatable CPU of a 16 CPU node from the issue evidence.
- **Change `RUNNER_SIZES` or the Service runner Jobs.** The first row is already 4 CPU and 23Gi (`src/devops_cli/roadmap/implement/implement_size.py:75-80`), and the alert pod is a WorkflowTemplate step (`k8s/devops/workflowtemplate-roadmap-implement.yaml:1-5,302-308`), not a Service-built runner Job.
- **Add CPU and worker assertions to `tests/k8s/test_k8s_cluster_job.py`.** `docs/TESTING.md:61-62` forbids a test that asserts a manifest value, and the #9223 test named in the issue comment is not in this checkout.

## Risks / Trade-offs

- **More test workers can use more memory.** The memory limits stay at 21Gi and 23Gi, which keep 50 % room above the measured peaks (`src/devops_cli/roadmap/implement/implement_size.py:70-73`). The 7-day post-merge check watches OOM and the working set of the two `agent` containers.
- **A node with less free CPU delays a pod.** Two agents request at most 8 CPU because the `agent` semaphore is 2 (`k8s/devops/configmap-roadmap-limits.yaml:11`). A pod that finds no room waits `Pending`; it does not fail.
- **The median can stay at or above 25 %.** The post-merge check measures the 7-day throttled share after the release. If a median is at or above 0.25, file a follow-up issue for the next sizing step.
- **Running Workflows keep their old pod spec.** The WorkflowTemplate change applies to Workflows and step pods created after the Argo CD sync. A revert of the commit and a sync returns the old values.

## Migration Plan

- Merge the manifest and document changes. Argo CD syncs WorkflowTemplates `roadmap-stage` and `roadmap-implement`.
- No Service release, ConfigMap, Secret or data migration is needed.
- Roll back by reverting the commit and syncing the WorkflowTemplates.
- Run the two post-merge checks in `tasks.md` after the sync and after 7 days.

## Open Questions

- The node allocatable CPU values (16 CPUs per node, 48 on the control plane) are from the issue comment of 2026-12-16 and were not re-measured in this checkout. Confirm them with `kubectl get nodes -o json` before the rollout; the semaphore bound of 2 is verified at `k8s/devops/configmap-roadmap-limits.yaml:11`.
- The issue comment names a pod test of #9223. No test in this checkout asserts the stage worker count; confirm that no test outside this checkout expects the old values 1 and 2.

## Build check (2026-12-16)

- Prometheus, 3 days, step pods only: the stage `agent` at 1 CPU had a median throttled share of 0.46 and a maximum of 0.68 over 34 pods. The implement agent step pods at 2 CPU had 0.28 and 0.65 over 11 pods. Each `CPUThrottlingHigh` series of the last 14 days was an agent container.
- `kubectl describe nodes`: node `hog` had more than 30 CPUs and 21 GiB of memory with no request, and `condor` 4 CPUs and 28 GiB, so two agents find room.
- The post-release query of the implement agent selects the pods `devops-cli-implement-.*-agent-.*`, because the `prepare` and `publish` step pods also have a container `main`.
