# Proposal: #8488

## Why
The kernel killed the stage Jobs of two items in the init container `agent` at its limit of 2Gi, after about 15 minutes each. The owner set the memory of the planning (stage) Jobs and of the implementation (runner) Jobs to about 12 to 16 GiB.

## What Changes
- `agent` of the stage template: memory request 12Gi, limit 16Gi (was 1Gi and 2Gi).
- `agent` of the runner template: memory request 12Gi, limit 16Gi (was 4Gi and 8Gi).
- The row of `RUNNER_SIZES`: 12Gi, with the limit equal to the request (was 11Gi).
- The admission policy `roadmap-service-jobs` pins the new stage and runner sizes.
- `docs/CLUSTER.md` and the specs state the new numbers.

## Capabilities
- `roadmap-stage`: the stage template sizes `agent` at 12Gi requested and 16Gi at most.
- `roadmap-implement-job`: the runner Job has one row of 4 CPU and 12Gi.
- `roadmap-fix-checks`: the fix Job has the same row.

## Impact
A Job needs 12Gi of free requested memory on a node. The nodes that can take it have more than 16 GiB allocatable, and a Job with no room waits `Pending`. Namespace `devops` has no ResourceQuota and no LimitRange.

## Feasibility
`kubectl kustomize k8s/devops` renders both templates with the new numbers and `kubeconform` accepts them. A server dry run of the policy compiles its CEL. The scoped tests of `tests/k8s` and of the size table pass.

## Existing Tool Considered
The Kubernetes scheduler and the request of a pod cover the placement. No new tool or label is needed.
