# Design: #11536

## Decisions

**One Workflow for each repository.** `roadmap.implement.max_parallel_jobs` stays 1. The queue was across repositories, and two Workflows of one repository can make a merge conflict. A cluster can still set 2 for items with disjoint plans. No change to the code of this limit is necessary.

**The first pod.** The claim `run` binds to the node of the first pod. A later pod can run on that node only, so the rule looks for a live stage, fix-checks, infra-apply or implement pod on that node (#11248). The first pod has no node, so the rule found nothing and ended the Workflow after 10 minutes. This was rare with one implement slot: `prepare` asked for 512 Mi until #11509. Now `prepare` asks for 9.1 Gi, and the other implement pod can hold that room for an hour. So a large roadmap pod on any node counts for a first pod. The limit `roadmap.implement.deadline_stall_seconds` stays, so a pod that can never start ends too.

## The room of the nodes

The requests of a stage pod (12.6 Gi), 2 implement pods (9.1 Gi each) and a fix-checks pod (9 Gi) are 39.8 Gi and 14.4 CPU together. A replay used the requests of all other pods, with one sample each 10 minutes over the 7 days to 2026-12-26 (1,009 samples):

| Pods | A placement exists | Each start order finds room |
| --- | --- | --- |
| 1 implement, stage, fix-checks | 100 % | 100 % |
| 2 implement | 100 % | 100 % |
| 2 implement, stage | 100 % | 100 % |
| 2 implement, stage, fix-checks | 100 % | 97.6 % |

The last column puts each pod on the node with the most free memory. In the other 2.4 %, one of the 4 pods waits for the end of another one. If that pod is an implement pod, the rule above keeps its Workflow.

## Shared limits

- **GitHub requests.** In 24 hours, the implement pods made at most 270 requests in one hour. The highest use of the `core` window was 2,593 of 5,300. Each pod counts its requests in the shared windows and waits when a window is full (#11446).
- **Model gateway.** In 48 hours, the implement pods made at most 18 requests in one minute. The shared key admits 120.
- **State of a repository.** The claim, the lock, the name and the labels of a Workflow, the hold after 3 failed Jobs and the count of failures all name the repository. The alerts and the dashboards group by repository and do not count the running Workflows.

## Rejected alternatives

| Alternative | Why not |
| --- | --- |
| Two Workflows of one repository with disjoint plans | It adds the risk of a merge conflict, and the queue was across repositories. |
| Keep the limit of 10 minutes for the first pod | With no free node, each try ends after 10 minutes and uses one of the continuations of the item. The item then goes to Blocked, although it did no work. |
| A lane for the fix-checks Job | A fix would wait behind a build for hours (#11509). |

## Risk

- A first pod that waits holds one of the 2 slots. The wait ends after `roadmap.implement.deadline_stall_seconds` and one more round, about 2 h 30 min with the value of the cluster (8400 s). Before this change, a Workflow that waited for the other implement pod waited in the queue.
- A first pod that no node can take, because of a wrong node label, a taint or its CPU request, now waits as long while another large roadmap pod runs. Before, it ended after 10 minutes. With no such pod it still does. A memory request above each node gets no Workflow (#10655).
