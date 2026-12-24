# Proposal: #11248

This change delivers #11248.

## Why
The row `implement` of a repository fails while the pod of an implement Workflow waits for a node for more than 10 minutes. The Service then writes the annotation `roadmap.devops-cli/unschedulable`, which the admission policy does not name, so the API refuses the whole patch. The same patch ends the Workflow. So a correction of the policy alone ends each Workflow that only waits for the memory of another job. In the 7 days to 2026-12-24, 17 of 31 implement Workflows waited for more than 10 minutes.

## What Changes
- The policy names the 4 annotations that the code writes. A test compares the policy with the constants.
- The implement Workflows get a semaphore key of their own, `implement`, with the value 1. The key `agent` stays for the stage Workflows and goes from 2 to 1. Argo queues the next Workflow of a lane before it makes a pod.
- The `agent` container of the stage pod gets 12 Gi of memory in place of 21 Gi. A stage pod then fits beside an implement pod while the largest node has 35.6 GiB free for the two.
- The 10 minutes of an unschedulable pod do not count while a live stage, fix-checks, infra-apply or other implement pod is on the node of the Workflow. This holds up to the stall time.
- A refused patch of one Workflow is a warning that names its item. The round goes on with the other items.

## Capabilities
- `roadmap-service-workflows`: the annotations of an `UPDATE`, the verbs of the Role and the keys of the lanes.
- `roadmap-stage/job`: the memory of the stage agent.
- `roadmap-implement-job/runner-job`: the semaphore of the implement Workflow.
- `roadmap-implement-job/deadline`: the refused patch, the queue in front of the pod, and the wait for the memory of another roadmap job.

## Impact
The cluster runs one implement Workflow and one stage Workflow at one time, for all repositories together. The count of model units stays 2. A second implement Workflow waits in the queue of Argo, and its deadline starts when it gets the slot. The end after 10 minutes stays for a pod that its node can never hold.

A fix-checks Job holds no semaphore, because it is no Workflow. It asks for 23 Gi, so an implement pod can still wait for it. In the 7 measured days, 2 of the 17 long waits had this cause. A stage pod on the same node can also make an implement pod wait. Such a wait does not end the Workflow and uses no continuation of the item.

## Feasibility
All values are from Prometheus on 2026-12-24.

- Only the largest node, with 58.1 GiB, holds an implement pod of 23.06 GiB. An implement pod and a stage pod need 35.6 GiB together with the new size, and 44.6 GiB with the old size. Two implement pods need 46.1 GiB.
- That node had 28.2 GiB to 34.7 GiB free for these pods from 2026-12-19 04:00 UTC to 2026-12-23 16:00 UTC, in samples of 2 hours. From 2026-12-23 18:00 UTC to 2026-12-24 08:00 UTC it had 36.6 GiB to 42.1 GiB. It had less than 35.6 GiB for 66 % of the 7 days, so the two pods do not always fit.
- Two other nodes had 17.5 GiB and 18 GiB free. They can hold a stage pod with the new size of 12.56 GiB, and could not with the old size of 21.56 GiB.
- The stage agent reached 3.82 GiB at most over 95 pods in 7 days, and 7.85 GiB over 231 pods since 2026-12-11. The peaks from 7.31 GiB to 15.86 GiB before that day came from test runs with one worker for each of the 48 CPUs of the node. #9223 set `PYTEST_XDIST_AUTO_NUM_WORKERS` on 2026-12-10 and removed that cause.
- Two stage pods ran together for 11 of 2,026 minutes in 7 days, so a stage lane of 1 costs almost no time.

## Existing Tool Considered
Argo Workflows has the semaphore `synchronization.semaphores` with a ConfigMap key, which the templates use now. This change sets its values and adds no code for the queue. A semaphore does not cover a fix-checks Job, and the scheduler has no setting that tells a pod that waits from a pod that can never start. So the watch of the Service reads the nodes of the pods for that case.
