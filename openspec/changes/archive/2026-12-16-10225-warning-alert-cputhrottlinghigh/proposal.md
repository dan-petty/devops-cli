# Proposal: #10225

## Why

Warning alert `CPUThrottlingHigh` is active for the `agent` container of the `roadmap-implement` Workflow pod `devops-cli-implement-...-agent-...` at 70.22 % throttled CPU (#10225). Over 7 days the stage agent (CPU limit 1) has a median and maximum throttled share of 0.65 and 0.83 over 14 pods, and the implement agent (CPU limit 2) has 0.28 and 0.74 over 15 pods; T3 of `docs/guidelines/kubernetes.md:31` asks for under 25 % over 7 days. The design in #10225 removes the CPU limit, but that conflicts with the repository rules that each limit equals its request (#7422), that each container has a CPU request (BG4), and that `PYTEST_XDIST_AUTO_NUM_WORKERS` equals the CPU limit (#9223). This change sizes the CPU from the measurement instead.

## What Changes

- `k8s/devops/workflowtemplate-stage.yaml`: set the `agent` CPU request and limit to `2` (was `250m` and `1`) and `PYTEST_XDIST_AUTO_NUM_WORKERS` to `2` (was `1`). Keep the 21Gi memory request and limit.
- `k8s/devops/workflowtemplate-roadmap-implement.yaml`: set the `agent` CPU request and limit to `4` (was `2` and `2`) and `PYTEST_XDIST_AUTO_NUM_WORKERS` to `4` (was `2`). Keep the 23Gi memory request and limit.
- `docs/CLUSTER.md`: update the Size paragraph, the Stage Jobs template paragraph and the Implement Workflows paragraph for the new CPU sizes, the request-equals-limit and worker-equals-limit rules, the node room check, and the 23Gi and 21Gi memory values that those paragraphs describe.
- The change delta in `openspec/specs/roadmap-stage/job/spec.md` and `openspec/specs/roadmap-implement-job/runner-job/spec.md` records the new CPU and worker requirements.
- No code under `src/` changes, no admission policy changes, and no test is added: `docs/TESTING.md:61-62` forbids a test that asserts a manifest value. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: the stage WorkflowTemplate agent CPU request, CPU limit and test worker count change to 2.
- `roadmap-implement-job/runner-job`: the implement WorkflowTemplate agent CPU request, CPU limit and test worker count change to 4.

## Impact

- Manifests: `k8s/devops/workflowtemplate-stage.yaml` and `k8s/devops/workflowtemplate-roadmap-implement.yaml`.
- Document: `docs/CLUSTER.md`.
- No source, dependency, Secret, NetworkPolicy, CronJob or admission policy change.
- The `agent` semaphore of ConfigMap `roadmap-limits` is 2 (`k8s/devops/configmap-roadmap-limits.yaml:11`), so two concurrent agents request at most 8 CPU.
- After the release, measure the 7-day throttled share again; the median must be under 25 %.

## Feasibility

- The alert pod is a step of Argo Workflow `roadmap-implement`, not a runner Job that the Service builds. `k8s/devops/workflowtemplate-roadmap-implement.yaml:1-5` describes the Workflow and `:273-274,302-308` set the agent worker count and CPU resources. `k8s/devops/workflowtemplate-stage.yaml:287-291,308-317` sets the stage agent worker count and CPU resources. The issue design's premise that the Service builds the Job is false for this pod.
- Removing the CPU limit breaks three repository rules: `docs/SERVICE_PATTERNS.md:111` (BG4) requires a CPU request on each container, `openspec/specs/roadmap-implement-job/runner-job/spec.md:200-205` requires the CPU request to equal the CPU limit and the worker count to equal the CPU limit, and `docs/guidelines/kubernetes.md:31` sets T3. The stage spec has the worker rule at `openspec/specs/roadmap-stage/job/spec.md:368-373`.
- The Service runner Job ladder already uses 4 CPU and 23Gi for the first row (`src/devops_cli/roadmap/implement/implement_size.py:75-80`); the WorkflowTemplates hardcode their own agent resources.
- The 7-day Prometheus values (stage 0.65 and 0.83 over 14 pods at 1 CPU; implement 0.28 and 0.74 over 15 pods at 2 CPU) and the node allocatable CPU values (16 CPUs per node, 48 on the control plane) are issue evidence of 2026-12-16. This checkout has no Prometheus or cluster read, so this plan does not re-measure them.
- No test in `tests/` asserts the stage worker count. The #9223 policy rule and its stage Job test were removed when the stage became a WorkflowTemplate (#6594), and `docs/TESTING.md:61-62` forbids a test that asserts a manifest value. The manifest validators `kubeconform`, `kube-linter` and `argo-lint`, and the post-merge live check, prove this change.
- Tool versions used for this plan: `openspec 2.4.1`, `devops-cli 0.371.2`, `kubeconform v0.8.0`, `kube-linter 0.8.3` and `argo v4.1.7`.

## Existing Tool Considered

The alternatives check of 2026-12-16 in #10225 found no tool. Its searches included Vertical Pod Autoscaler, KRR and the kubernetes-mixin `CPUThrottlingHigh` rule. Vertical Pod Autoscaler adjusts requests of running pods and does not edit a WorkflowTemplate manifest or set `PYTEST_XDIST_AUTO_NUM_WORKERS`. KRR reports recommendations and does not edit manifests. The change builds no new tool and adds no code: it edits two existing WorkflowTemplate manifests. Written cost: 0 tokens and 0 elapsed time to build, because there is no new code. Internal code deleted: none.
