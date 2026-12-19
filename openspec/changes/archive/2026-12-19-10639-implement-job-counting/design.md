# Design

## Decisions
- The result is derived from data that the report already holds: the failure class, the state of the Job and the reason of the pod. No new record key.
- The Service marks an unschedulable Workflow with the annotation `roadmap.devops-cli/unschedulable` when it ends it. The pod can be gone at report time, so the mark is the only sure source.
- `unschedulable` is an infrastructure class and its default action is `retry`.

## Rejected alternatives
- Read the pod status at report time: the pod of a terminated Workflow can be gone.
- Make `stopped` a label of the failures counter: the counter already has `class`, and the Job counter is the one that held the double count.
