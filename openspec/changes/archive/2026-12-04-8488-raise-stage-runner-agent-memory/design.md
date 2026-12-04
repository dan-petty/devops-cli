# Design

## Decisions
- The stage `agent` has a request of 12Gi and a limit of 16Gi, the two ends of the range of the owner. The request keeps the pod off a node with less allocatable memory, so the limit above the request is safe on every node that takes the pod.
- The row of `RUNNER_SIZES` keeps the limit equal to the request (#7422) at 16Gi, the top of the 12 to 16 GiB of the owner, so a Job of the Service cannot take memory from another pod. The implement pods that the kernel killed at the old row of 11Gi (11,264 MiB) peaked at 11,217 MiB (99.6 %) over 7 days, and that peak is 68.5 % of 16Gi. The peak of 8.80 GB (68.3 % of 12Gi) came from a run that did not die, so it is the wrong baseline.
- The template of the runner CronJob has 12Gi and 16Gi for a Job that `devops k8s run-job` makes with the template size.
- The policy and the Service change in one pull request, as the policy asks.

## Rejected alternatives
- A stage limit equal to its request: it reserves 16Gi for each of six Jobs and leaves less room on the nodes.
- A runner row of 12Gi: a run that already hit the old limit of 11Gi leaves only about 9 % of room under 12Gi, and the pods that the kernel killed show that a run needs more than 11Gi. The owner rule doubles the allocation on an OOM until none shows for a reasonable period, so the row has 16Gi and a tune down waits for a quiet period.
