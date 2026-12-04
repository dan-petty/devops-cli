# Design

## Decisions
- The stage `agent` has a request of 12Gi and a limit of 16Gi, the two ends of the range of the owner. The request keeps the pod off a node with less allocatable memory, so the limit above the request is safe on every node that takes the pod.
- The row of `RUNNER_SIZES` keeps the limit equal to the request (#7422) at 12Gi, so a Job of the Service cannot take memory from another pod. The measured peak of 8.80 GB is 68.3 % of 12Gi.
- The template of the runner CronJob has 12Gi and 16Gi for a Job that `devops k8s run-job` makes with the template size.
- The policy and the Service change in one pull request, as the policy asks.

## Rejected alternatives
- A stage limit equal to its request: it reserves 16Gi for each of six Jobs and leaves less room on the nodes.
- A runner row of 16Gi: no measured run needs it.
