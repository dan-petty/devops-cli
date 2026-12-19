# Proposal: #10639

## Why
In 7 days `devops_cli_service_implement_jobs_total{result="failed"}` was 49 of 129. A stop that the runner wrote (Job Complete) and an evicted pod both counted as `failed`, and a pod that the scheduler never placed ended as a `timeout`. So the failure rate mixed the stops of the agent, the cluster and the code.

## What Changes
- `result` of the Job counter: `stopped` for a stop that the runner wrote before it exited 0, `evicted` for a pod that the kubelet evicted, `failed` for other Jobs that left a class. The failures counter still counts each class once.
- New failure class `unschedulable` for a Workflow that the Service ended for an unschedulable pod (#10615). The Service marks the Workflow, and the report reads the mark.
- The catalog query `implement_jobs_failed` sums `failed|stopped|evicted`, so its total does not change.

## Capabilities
Modified: `roadmap-implement-job` (record).

## Impact
A dashboard that divides `succeeded` by all results stays valid. A query on `result="failed"` alone now shows the Jobs that failed, with no stops and evictions.

## Feasibility
Confirmed in `implement_submit.py` (`_outcome` returned `failed` for every class) and `implement_deadline.py` (the stall for an unschedulable pod gave exit status 143, class `timeout`). Not built: the class `base_red` with a pause of the lane, and the admission check of the memory request. The source has no check of the base before the agent runs and no notion of a red main, so each needs a design that the issue does not give.

## Existing Tool Considered
The Kubernetes pod condition `PodScheduled=False` (reason `Unschedulable`) that #10615 already reads. No new tool.
