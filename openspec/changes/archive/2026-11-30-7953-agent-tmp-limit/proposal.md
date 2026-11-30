# Proposal: #7953

## Why

On 2026-11-30 the Job `devops-cli-implement-devtools-145-af89de` was evicted 3.5 minutes after its agent started: `Usage of EmptyDir volume "agent-tmp" exceeds the limit "1Gi"`. The build ended with no result of the agent.

## What Changes

- `agent-tmp` of CronJob `devops-cli-runner` has a size limit of 4Gi in place of 1Gi.
- The `ephemeral-storage` limit of the container `agent` is 17Gi in place of 14Gi, so it still covers each volume of the pod.

## Capabilities

None. No requirement names the sizes.

## Impact

- A Job can write 3 GiB more to the disk of its node. The storage request stays 4Gi, so scheduling does not change. The node of the evicted pod can allocate about 209 GiB.
- The size that the build of devtools needs is not measured: the pod was evicted before it ended.

## Feasibility

`kubectl -n devops get events` gave the eviction message. The namespace `devops` has no LimitRange and no ResourceQuota. `uv run devops ci --check --only k8s,kube-linter` checks that the limits of the volumes stay below the storage limit.

## Existing Tool Considered

The `sizeLimit` of an `emptyDir` is the Kubernetes setting for this limit. The change corrects its value.
