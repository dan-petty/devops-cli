# Proposal: #9813

## Why
Every runner Job of the Service requests 4 CPU and 16Gi, with the limit equal to the request. That is the row of the implement Job, which needs it. The docs-audit and fix-conflict Jobs use far less. At 3 gate fan-outs, 5 job pods requested 76 GiB and used 2.2 GiB, so the branch gate queued behind memory that no Job used (#9756). Over 7 days, the container `agent` of the docs-audit Job peaked at 3.66 GiB over 119 pods, and the fix-conflict Job at 0.32 GiB over 7 pods. The owner decided on 2026-12-14 to size each job type by its measurement: request equals the peak plus 50 %, limit equals request, and 16 GiB only where the peak needs it. This replaces the decision of #8488 for the job types that have a measurement.

## What Changes
- `RUNNER_SIZES` becomes a ladder of 3 rows: 4 CPU with 16Gi, 3 CPU with 6Gi and 1 CPU with 512Mi. Each row names its measured sample and its peak.
- A new function `runner_size(row)` gives the row of a job type. The docs-audit and fix-conflict Jobs have their own rows. The implement, fix-checks, infra-plan and infra-apply Jobs keep the first row.
- The fix-checks Job peaked at 6.02 GiB over 9 pods in 7 days, but 1 of 38 pods reached 14,572 MiB over 30 days. A limit of 10Gi would kill that pod, so the fix-checks Job keeps 16Gi until a longer sample exists.
- The admission policy `roadmap-service-jobs` admits the 3 rows and no other size.
- The stage Job (12Gi request, 16Gi limit), the planner run Job and the other CronJobs stay as they are.
- The tests evaluate the CEL rule of the policy with `cel-python` for each row and for sizes that are not on the ladder.
- The documents that state the single row are corrected, and the plan of #9523 now names the ladder.

## Capabilities
- roadmap-implement-job/runner-job: the row of a runner Job is the row of its job type, and the policy admits each row of the ladder and no other size.

## Impact
- Each docs-audit pod requests 10 GiB less, and each fix-conflict pod 15.5 GiB less.
- Pods of these Jobs can go to a node that is too small for 16Gi. For the 6Gi row the limit equals the request, so no pod takes memory from another pod of its node. For the 512Mi row this is weaker: `prepare` and `publish` have a 2Gi limit above the request of the pod. The 7-pod sample of fix-conflict is thin, and the row leaves 185 MiB over the peak.
- A new dev dependency, `cel-python` 0.5.0 (Apache-2.0), with the 2 packages that it needs. It runs in the tests only.
- A Job that exceeds its new row is killed by the kernel and ends as a failed Job. The 50 % margin over the highest peak of 7 days is the room for that risk.
- Rollout order: the Service image follows Image Updater, and the policy follows the release tag of the Application in the homelab repository. A new Service can send the 3 CPU row or the 1 CPU row to the old policy, which pins 4 CPU with 16Gi. The API server then refuses the docs-audit and fix-conflict Jobs, and the alert `RoadmapServiceJobCreateRefused` fires. An old Service against the new policy is safe, because the ladder keeps 4 CPU with 16Gi.

## Feasibility
Confirmed on 2026-12-14 against the cluster metrics: the container `agent` of 360 pods of namespace `devops`, 7 days, per-pod peak working set and the highest 1-minute CPU rate. The docs-audit, fix-checks and fix-conflict Jobs have 119, 9 and 7 pods. The infra-plan and infra-apply Jobs have no pod in 7 days, so they keep the first row. A 30-day read of the fix-checks Job shows one pod at 14,572 MiB. A server-side dry run of the changed policy passes on the live API server. The data is in the issue.

## Existing Tool Considered
`cel-python` evaluates the CEL rule in the tests, so no home-made parser of the expression is needed. Costs of a home-made evaluator: about 300 lines and a new bug class, against a dev dependency of one package and its 2 helpers. The sizes come from the cluster metrics (cAdvisor). The Vertical Pod Autoscaler was not used, because it resizes a running pod and each Job runs once.

The change deletes this internal code: the constant `_ROW` in `fix_checks_row.py`, and the uses of `RUNNER_SIZES[0]` in `fix_checks_row.py`, `docs_audit.py`, `infra_plan.py`, `infra_apply.py` and `implement_submit.py`. Each use now calls `runner_size`. The single pinned row in the admission policy becomes a list of rows.

A split into two pull requests (the policy first, then the code) would avoid the refused creates. It was not taken: it makes two pull requests on the same files, and the alert already shows the window until the tag bump syncs.
