# Proposal: #10615

## Why
An implement pod that the scheduler cannot place holds a slot of the lane `agent` until the stall time. On 2026-12-18 such a pod was Pending for 58 minutes and the ready items starved behind the 2 slots (#10259).

## What Changes
The round of the `implement` row ends a Workflow with `spec.shutdown: Terminate` when a pod of it has had the condition `PodScheduled=False` with the reason `Unschedulable` for more than 600 seconds. The existing stall path marks the Workflow, so the report counts the run like a stall and a new attempt follows.

## Capabilities
Modified: `roadmap-implement-job` (deadline).

## Impact
A Workflow that waits for a node ends after 10 minutes and one round, not after the stall time. A Pending pod that the scheduler placed is not affected.

## Feasibility
The Workflow nodes carry no pod condition, so `ClusterJobs.job_pods` (the existing pod read) now returns `unschedulable_since` from the pod condition. Tests: `tests/roadmap/implement/test_roadmap_implement_deadline.py`.

## Existing Tool Considered
Argo and Kubernetes have no timeout for a pod that stays unschedulable. The change reuses the stop path of #3105 and adds about 25 lines.
