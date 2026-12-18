# Proposal: #10535

## Why
The review and infra-plan Jobs get the first row of `RUNNER_SIZES`: 4 CPU and 23Gi. Over 7 days the `agent` container of the review Job used at most 293 MiB (82 pods) and the infra-plan Job at most 414 MiB (100 pods). The large request has a cost. A node with no free CPU request cannot start a pod of the GitHub Actions runner, so the scheduler preempts a Job pod. A runner Job has `backoffLimit: 0`, so one preemption ends it as `BackoffLimitExceeded`. 22 of 27 failed Jobs have a `Preempted` event (dan-petty/homelab#1753).

## What Changes
- Add the row 1 CPU with 1Gi for the infra-plan Job.
- Give the review Job the row 1 CPU with 512Mi, which the fix-conflict Job already has.
- Add the row 1 CPU with 1Gi to the size rule of the admission policy `roadmap-service-jobs`.
- Fix `docs/CLUSTER.md` and the tests.

## Capabilities
- Modified: `roadmap-implement-job/runner-job` (the row of each job type).

## Impact
The two Jobs ask for 1 CPU and at most 1Gi. The scheduler finds room for them on more nodes, and a runner pod of the scale set no longer needs to preempt them.

## Feasibility
The measurement is in the issue (Loki and cadvisor series of 7 days). `peak_bytes` of each row is under 80 % of its memory, and the memory is the peak plus 50 % rounded up, as the owner rule says. A test holds both rules.

## Existing Tool Considered
None. The size table and the policy exist, and the change adds rows to them. A cluster tool would not know the peak of a job type.
