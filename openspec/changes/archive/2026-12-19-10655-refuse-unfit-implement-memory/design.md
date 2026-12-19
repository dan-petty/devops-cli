# Design

## Decisions
- The request is the largest pod of the template: the larger of the sum of its containers and its largest init container.
- The fit test compares it with the largest allocatable memory of a schedulable node. A refused create releases the claim, and the next sweep tries again.

## Rejected alternatives
- Subtract the requests of other pods: the scheduler overcommits, and a busy node can free memory later. It needs a cluster-wide read of pods.
- Read the template from the cluster: it needs a grant on `workflowtemplates`.
