# Design

## Decisions
- **Own row for each measured job type.** The rule of the module is the peak of 7 days plus 50 %, rounded up to a whole GiB, or to 512 MiB under 1 GiB. The review peak 293 MiB gives 440 MiB, so 512Mi. The infra-plan peak 414 MiB gives 621 MiB, so 1Gi.
- **The review Job shares the row of the fix-conflict Job.** Both have 1 CPU and 512Mi. The ladder lists a size once, because the policy lists each size once and the tests name a row by its size. The sample text of the row cites both measurements, and `peak_bytes` is the higher one (327 MiB, 64 % of 512Mi).
- **1 CPU.** The highest 5-minute CPU rate was 0.04 for review and 0.36 for infra-plan. The worker count must equal the CPU limit, so 1 CPU is the smallest row. Neither Job runs the checks of the repository (#8005).
- **One policy expression.** The CEL list of pairs gets the pair `["1", "1Gi"]`. The tests evaluate the real expression for each row and for a grid of sizes.
- **infra-apply keeps the first row.** It had no pod in 7 days, so no measurement shows that it needs less.

## Rejected alternatives
- **Change the preemption or the priority in the homelab.** A patch cannot change the size, because the Service sets it in code and the policy admits only the ladder rows. A lower request fixes the cause.
- **Set `backoffLimit` above 0.** A second run of a preempted Job hides the cause and repeats the large request.

## Rollout
The Service image follows Image Updater, and the policy follows the release tag of the Application in the homelab repository. The new Service can arrive before the new policy. The old policy already admits 1 CPU with 512Mi, so the review Job passes. It refuses the new infra-plan Job (1 CPU with 1Gi) until the tag moves, and the alert `RoadmapServiceJobCreateRefused` shows the window. Merge the homelab tag bump right after the release. Measure the infra-plan Job again for 7 days after the release (acceptance of #10535).
