# Proposal: #8491

## Why

The kernel killed container `service` of `deployment/roadmap-service` 16 times in 7 days, over 9 pods, at the memory limit of `3Gi`. The working set still grows (#8480, #8213, #7899), and the fixes of the growth are not yet in the running image. Each kill restarts the Service and loses the round in progress.

## What Changes

- The memory limit of container `service` goes from `3Gi` to `6Gi`.
- The memory request goes from `768Mi` to `1536Mi`, so the scheduler counts a share of the working set. The request is not needed to avoid a kill; it is the same change as the limit.
- The comment above `resources` in `k8s/devops/roadmap-service/deployment.yaml` names the cause and says that a cut of the limit waits for a quiet period with no OOM kill, and not in the same change.
- `docs/CLUSTER.md` gives the new numbers.
- The delta of `roadmap-service-deployment` MODIFIES the requirement "The Service container has memory for the observed growth", which names the old numbers.

## Capabilities

### Modified Capabilities

- `roadmap-service-deployment`: the memory request is `1536Mi` and the memory limit is `6Gi`.

## Impact

- Files: `k8s/devops/roadmap-service/deployment.yaml`, `docs/CLUSTER.md`.
- No code, no new dependency, no new setting. The alert `RoadmapServiceMemoryNearLimit` divides by `kube_pod_container_resource_limits`, so it follows the new limit.
- The sum of the memory limits of the pods on the node rises by 3Gi. A limit does not block scheduling, but the Service pod and its neighbours can compete when all peak together.

## Feasibility

- The premise holds: `git grep -nE '\b3Gi\b|\b768Mi\b'` finds the old numbers in `k8s/devops/roadmap-service/deployment.yaml`, `docs/CLUSTER.md` and this spec, and no test holds them (`git grep` over `tests/` finds none).
- The running Argo CD Application deploys the manifest from git, so the change goes through git and no command touches the cluster.
- Check: `uv run devops openspec check`.

## Existing Tool Considered

Kubernetes resource requests and limits cover the need, and the repository already uses them. A vertical pod autoscaler would add a controller and a second source of the number for a stopgap, so it is not used. The change builds no code.
