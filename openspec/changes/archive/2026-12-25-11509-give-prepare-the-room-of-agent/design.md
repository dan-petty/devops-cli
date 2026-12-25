# Design: #11509

## The request of `prepare`

The storage class of the claim `run` is node-local and binds with the first consumer. After `prepare` starts, the claim has the node of this pod, and the scheduler can put `agent` on that node only. So the request of `prepare` decides if `agent` finds room.

`prepare` now requests what the pod of `agent` requests: 4 CPU and 9 Gi of the container, plus 50m CPU and 64 Mi of the sidecar `gateway-proxy`. The three pods run one after the other. So the higher request holds no more memory of the node than `agent` holds a few minutes later. Each limit equals its request, as in the other rows.

A test compares the sums of the two pods. A later change of the size or of the sidecar in one place only fails this test.

A race stays: another pod can take the room between the end of `prepare` and the start of `agent`. Then `agent` waits, and the limit of 10 minutes applies as before.

## The size of `agent`

| Job | Pods in 7 days | Highest working set | Plus 50 % | Before | After |
| --- | --- | --- | --- | --- | --- |
| implement | 63 | 5.14 GiB | 7.7 GiB | 23 Gi | 9 Gi |
| fix-checks | 73 | 5.75 GiB | 8.6 GiB | 23 Gi | 9 Gi |

The median use of an implement pod is 2 GiB. With 9 Gi, one stage pod, one implement pod and one fix-checks pod need 30.8 Gi together, and before they needed 58.8 Gi.

The query for the table is `max by (pod) (max_over_time(container_memory_working_set_bytes{namespace="devops",container=~"agent|main",pod=~"devops-cli-(fix-checks|implement)-.*"}[7d]))`.

## Rejected Alternatives

| Alternative | Why not |
| --- | --- |
| Lower the size and keep the small request of `prepare` | `prepare` can still take a node with less than 9 Gi free, and the same failure occurs. |
| Raise the request of `prepare` and keep 23 Gi | `prepare` then waits for 23 Gi, and only two nodes can hold that. The Service stops a Workflow after 10 minutes of waiting, also when the waiting pod is `prepare`. |
| A node label or a node affinity for the largest node | It puts a fact of one cluster in the manifest, and all builds stop when this node is down. |
| A claim that is not tied to a node | The clone and its venv have many small files, and each phase would read them over the network. |
| A second run with more memory after an `oom` | A test Workflow with a `podSpecPatch` was refused, because the controller runs only templates that a `workflowTemplateRef` names. The proof is not possible without a change of that guard. |
| A limit above the request | #7422 rejected it: the scheduler places a pod by its request, so the pod can take memory from the other pods of the node. |
| A lane for the fix-checks Job | A fix waits behind a build for hours. The smaller size gives both a place. |

## Risks

- **A run of the whole test suite does not fit.** Such a run reached 13 to 16.8 GiB on about every third day until 2026-12-18, and 14,572 MiB in one fix-checks pod. Since 2026-12-18 no pod was above 5.75 GiB. The prompt of the job forbids this run (#8339), and the checks of the pull request do it. If an agent does it, the kernel kills a process of the container or the container. A killed container ends the run with the class `oom`, and the item goes to Blocked with that text. One such run costs one item. The old size cost 5 of 11 builds in 4 hours.
- **The measurement gets old.** The rule is a peak of 7 days. When the class `oom` shows again, the size goes up by the same rule.

## Specification

Two requirements of `roadmap-implement-job/runner-job` go away. "The size table cites its measurements" describes the table `RUNNER_SIZES`, which #10536 deleted. "The admission policy admits each row of the ladder and no other size" repeats "CronJob templates and admission policy stay aligned" of `runner-job-sizes`, and its last scenario gives a peak of 30 days as the reason for a size. The owner rule uses 7 days.
