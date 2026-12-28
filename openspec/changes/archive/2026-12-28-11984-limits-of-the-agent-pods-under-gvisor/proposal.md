# Proposal: #11984

## Why

The agent pods of `roadmap-stage` and `roadmap-implement` have no CPU limit and no memory limit in effect since they run under RuntimeClass `gvisor` (#11325). gVisor runs all containers of a pod in one sandbox, so only the limit of the pod holds. The kubelet sets that limit only when each container has one, and the container `supervisor`, which Argo adds, has none. A model writes the commands of these pods, and one command can use all free memory of its node. The nodes have no swap.

## What Changes

- The `podSpecPatch` that sets the class also gives `supervisor` a CPU limit, a memory limit and requests, in `roadmap-stage` and in the template `agent` of `roadmap-implement`.
- `prepare` of `roadmap-implement` requests the new sum of the pod `agent`: 4060m CPU and 9488Mi.
- The new kube-linter check `gvisor-pod-limits` fails when a container of an Argo pod under the class has no CPU limit or no memory limit. It admits one fixed form of the whole `podSpecPatch`.
- `docs/CLUSTER.md` says how the limits work under gVisor and what follows an out-of-memory kill.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-templates`: each container of an Argo pod under gVisor has limits.

## Impact

- A stage pod gets 4 CPU and 14.3 Gi in total, and an `agent` pod of an implement Workflow gets 5 CPU and 9.3 Gi. Today they have no limit.
- An out-of-memory kill ends the pod as a whole, `supervisor` included. The Service reads the class `oom` from the pod, as for a pod under runc.
- Each of the two pods requests 10m CPU and 192Mi more. A stage, an implement and a fix-checks pod together need 31.03 Gi in place of 30.66 Gi. Namespace `devops` has no ResourceQuota, and its LimitRange sets only `ephemeral-storage`.

## Feasibility

**Premise verdict:** holds. Measured on 2026-12-28 in test pods with one container of 1 CPU and 1 GiB, beside `supervisor`:

| Pod | CPU used | Memory held | End | Limit of the pod |
|---|---|---|---|---|
| `supervisor` without a limit | 3.93 cores | 2.5 GiB | no kill | none |
| each container with a limit | 1.41 cores | 1 GiB | `OOMKilled` | 1.25 CPU, 1168 MiB |

## Existing Tool Considered

The `podSpecPatch` of Argo and the limits of Kubernetes cover the change. kube-linter covers the check with its template `cel-expression`, which the checks `agent-pod-sandbox` and `gvisor-argo-volume` use already. No new tool is necessary.
