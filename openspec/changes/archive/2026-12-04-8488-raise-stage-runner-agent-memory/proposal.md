# Proposal: #8488

## Why
The kernel killed the stage Jobs of two items in the init container `agent` at its limit of 2Gi, after about 15 minutes each. The owner set the memory of the planning (stage) Jobs and of the implementation (runner) Jobs to about 12 to 16 GiB.

## What Changes
- `agent` of the stage template: memory request 12Gi, limit 16Gi (was 1Gi and 2Gi).
- `agent` of the runner template: memory request 12Gi, limit 16Gi (was 4Gi and 8Gi).
- The row of `RUNNER_SIZES`: 16Gi, with the limit equal to the request (was 11Gi). The implement pods that the kernel killed at 11Gi (11,264 MiB) peaked at 11,217 MiB (99.6 %) over 7 days, so 12Gi would leave about 9 % of room above a run that already hit the old limit. The owner rule is 12 to 16 GiB, doubled on an OOM until none shows for a reasonable period, so the row has the top of the range. A tune down waits for a quiet period.
- The admission policy `roadmap-service-jobs` pins the new stage and runner sizes.
- `docs/CLUSTER.md` and the specs state the new numbers.

## Capabilities
- `roadmap-stage`: the stage template sizes `agent` at 12Gi requested and 16Gi at most.
- `roadmap-implement-job`: the runner Job has one row of 4 CPU and 16Gi.
- `roadmap-fix-checks`: the fix Job has the same row.

## Impact
A stage Job needs 12Gi, and a runner Job needs 16Gi, of free requested memory on a node. The nodes that can take them have more than 16 GiB allocatable, and a Job with no room waits `Pending`. The setting `roadmap.model_jobs` is 6, and six runner Jobs at 16Gi request 96 GiB. On 2026-12-04, `kubectl describe nodes` showed about 128 GiB of memory with no request, and the nodes that can take a 16Gi Job had about 112 GiB of it: `hog` has room for 2 such Jobs, `gemini` for 2, `condor` for 1, and `bombas` (13.9 GiB free) and `hawk` (1.7 GiB free) for none. So 5 runner Jobs run at once, and the sixth waits `Pending` until a Job ends. A wait is no failure. Namespace `devops` has no ResourceQuota and no LimitRange.

## Feasibility
`kubectl kustomize k8s/devops` renders both templates with the new numbers and `kubeconform` accepts them. A server dry run of the policy compiles its CEL. The scoped tests of `tests/k8s` and of the size table pass.

## Existing Tool Considered
The Kubernetes scheduler and the request of a pod cover the placement. No new tool or label is needed.
