# Proposal: #11536

## Why

The roadmap Service runs one implement Workflow at a time in the whole cluster, because the key `implement` of ConfigMap `roadmap-limits` is `"1"`. Each delivery needs about 1 hour. On 2026-12-25, 20 bug items waited for this lane, and an implement Workflow of another repository waited more than 1 hour for the slot.

The reason for the limit was the size of the pod. Two pods of 23.1 Gi did not fit on the nodes. #11509 made the pod 9.1 Gi, so this reason is gone.

## What Changes

- The key `implement` of ConfigMap `roadmap-limits` goes from `"1"` to `"2"`. `roadmap.implement.max_parallel_jobs` stays 1, so the 2 Workflows are of 2 repositories.
- The wait of the first pod of an implement Workflow for the memory of another roadmap job counts as progress, as the wait of a later pod does. Before, the Service ended the Workflow after 10 minutes with the class `unschedulable`, and the item lost one continuation.
- The documents and comments that name one implement slot name two.

## Capabilities

### Modified Capabilities

- `roadmap-service-workflows`: the value of the key `implement`.
- `roadmap-implement-job/deadline`: the wait of the first pod.
- `roadmap-implement-job/runner-job`: 2 repositories run at the same time, each with one Workflow.

## Impact

- Manifest: `k8s/devops/configmap-roadmap-limits.yaml`.
- Code: one condition in `src/devops_cli/roadmap/implement/implement_deadline.py`.
- No setting, command, metric, message or prompt changes.
- `roadmap.model_jobs` counts both Workflows. The cluster sets it to 6, so the stage and fix-checks Jobs keep a place.

## Feasibility

**Premise verdict:** holds, with one gap in the rule for unschedulable pods.

- `kubectl -n devops get configmap roadmap-limits -o jsonpath='{.data.implement}'` prints `1`.
- `test_a_wait_for_the_memory_of_another_roadmap_job_keeps_the_workflow` passes on the base for a pod that waits on the node of its volume.
- `test_the_first_pod_waits_for_the_memory_of_the_other_implement_workflow` fails on the base: the first pod has no node, so the rule found no other job beside it.

## Existing Tool Considered

Argo Workflows has the tool: the semaphore of a ConfigMap key. The change raises its value and adds no code for the limit. The check of the alternatives of 2026-12-25 found no other tool.
