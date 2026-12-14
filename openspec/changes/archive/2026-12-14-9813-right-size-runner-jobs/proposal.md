# Proposal: #9813

## Why
Every runner Job of the Service requests 4 CPU and 16Gi, with the limit equal to the request. That is the row of the implement Job, which needs it. The docs-audit, fix-checks and fix-conflict Jobs use far less. At 3 gate fan-outs, 5 job pods requested 76 GiB and used 2.2 GiB, so the branch gate queued behind memory that no Job used (#9756). Over 7 days, the container `agent` of the docs-audit Job peaked at 3.66 GiB over 119 pods, the fix-checks Job at 6.02 GiB over 9 pods, and the fix-conflict Job at 0.32 GiB over 7 pods. The owner decided on 2026-12-14 to size each job type by its measurement: request equals the peak plus 50 %, limit equals request, and 16 GiB only where the peak needs it. This replaces the decision of #8488 for the job types that have a measurement.

## What Changes
- `RUNNER_SIZES` becomes a ladder of 4 rows: 4 CPU with 16Gi, 4 CPU with 10Gi, 3 CPU with 6Gi and 1 CPU with 512Mi. Each row names its measured sample and its peak.
- A new function `runner_size(row)` gives the row of a job type. The fix-checks, docs-audit and fix-conflict Jobs have their own rows. The implement, infra-plan and infra-apply Jobs keep the first row, because no measurement shows that they need less.
- The admission policy `roadmap-service-jobs` admits the rows of the ladder and no other size.
- The stage Job (12Gi request, 16Gi limit), the planner run Job and the other CronJobs stay as they are.
- The tests evaluate the CEL rule of the policy with `cel-python` for each row and for sizes that are not on the ladder.
- The documents that state the single row are corrected.

## Capabilities
- roadmap-implement-job/runner-job: the row of a runner Job is the row of its job type, and the policy admits each row of the ladder and no other size.
- roadmap-fix-checks: the fix-checks Job has the row of 4 CPU with 10Gi.
- roadmap-watch-row: the fix-conflict Job has the row of 1 CPU with 512Mi.

## Impact
- The docs-audit, fix-checks and fix-conflict Jobs request 6Gi, 10Gi and 512Mi instead of 16Gi each. Each docs-audit pod requests 10 GiB less, each fix-checks pod 6 GiB less, and each fix-conflict pod 15.5 GiB less.
- Pods of these Jobs can go to a node that is too small for 16Gi. The limit equals the request, so no pod takes memory from another pod of its node.
- A new dev dependency, `cel-python` 0.5.0 (Apache-2.0), with 2 packages that it needs. It runs in the tests only.
- A Job that exceeds its new row is killed by the kernel and ends as a failed Job. The 50 % margin over the highest peak of 7 days is the room for that risk.

## Feasibility
Confirmed on 2026-12-14 against the cluster metrics: the container `agent` of 360 pods of namespace `devops`, 7 days, per-pod peak working set and the highest 1-minute CPU rate. The docs-audit, fix-checks and fix-conflict Jobs have 119, 9 and 7 pods. The infra-plan and infra-apply Jobs have no pod in 7 days, so they keep the first row. A server-side dry run of the changed policy passes on the live API server. The data is in the issue.

## Existing Tool Considered
`cel-python` evaluates the CEL rule in the tests, so no home-made parser of the expression is needed. Costs of a home-made evaluator: about 300 lines and a new bug class, against a dev dependency of one package and its 2 helpers. The sizes themselves come from the cluster metrics (cAdvisor), and the Vertical Pod Autoscaler was not used because it resizes a running pod and the Jobs run once.
