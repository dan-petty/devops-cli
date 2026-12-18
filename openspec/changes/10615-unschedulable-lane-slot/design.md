# Design

## Decisions
- Read the pod condition through `ClusterJobs.job_pods`. It is one list call for each managed Workflow in a round, and an API error means no judgement.
- End the Workflow through `_stall`, so the annotation, the report class and the continuation rules stay as they are. The span reason is `unschedulable`.
- The limit is the constant `CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS` (600), not a setting: it is a scheduling wait, not a tuning knob.

## Rejected alternatives
- A new watch on pod events: the issue asks for the existing read.
- A second report class: the stall class already leads to a new attempt.
