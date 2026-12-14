# Design

## Decisions
- **A ladder, not a function of the plan.** The table `RUNNER_SIZES` keeps its form: a tuple of rows, the largest first. `runner_size(row)` maps a job type to a row with a small dict, and a job type with no entry gets the first row. No new mechanism: each unit builder already passes a `RunnerSize`.
- **The first row stays for the implement Job.** Its 7-day highest working set is 15,438 MiB over 97 pods, with no kernel kill at 16Gi. That is 94 % of 16Gi, above the 80 % room of T1, so T1 is not met for this row. The row stays because no kernel kill happened and 16Gi is the top of the range of #8488. The row keeps `peak_bytes` of its old sample of 11,217 MiB, because the test of T1 has no exception to give and must not be loosened. The comment above the row names the exception. Issue #9828 covers a size above 16Gi.
- **The fix-checks Job keeps the first row.** Its 7-day peak is 6,166 MiB over 9 pods, which would give 10Gi. A read of 30 days shows 1 pod of 38 at 14,572 MiB, which 10Gi would kill, and the Job would run again at the same size. The owner rule keeps 16Gi where the measured peak needs it.
- **Memory is the peak plus 50 %, rounded up** to a whole GiB, or to 512 MiB under 1 GiB: docs-audit 3,748 MiB gives 6Gi, and fix-conflict 327 MiB gives 512Mi. A test holds the rule. Each measured row (docs-audit and fix-conflict) meets T1 (peak at most 80 % of the memory).
- **CPU follows the data where it can.** The fix-checks Job runs the checks, so it keeps 4 CPUs (highest 1-minute rate 3.92, and 1 CPU fails the pre-push check, #8005). The docs-audit Job peaked at 1.62 CPUs, so it has 3. The fix-conflict Job peaked at 0.03 CPUs, and the worker count must equal the CPU limit, so the smallest row has 1 CPU.
- **One policy expression.** The size rule lists the 3 rows as a CEL list of pairs. Any row is admitted for any runner job type, as before: the policy pins the ladder, and the code picks the row.
- **The test evaluates the rule.** `cel-python` compiles the real expression from the manifest and evaluates it on the Job that the builder makes for each job type and on a grid of 5 CPU and 10 memory values, which includes 4 CPU with 10Gi. A server-side dry run on the API server checks that the policy compiles there.

## Rejected alternatives
- **Size by the plan or by the repository.** The Service does not read the plan for the size (#8213). A job type is a stable key; the plan is not.
- **Admit any size below 16Gi.** The policy then pins no row, and a bug in the code could send a size that the measurement does not support.
- **Check the policy text by pattern in the tests.** A pattern test passes when the expression is wrong. An evaluation fails.
- **Change the stage Job.** The stage Job is not sized by this change: the 13.5 GiB peak is 84 % of the 16Gi limit, and the limit is above the request. Issue #9828 covers it.
- **Split the change in two pull requests.** The first would add the rows to the policy, and the second would send them. It would avoid the refused creates while the tag bump is late. It makes two pull requests on the same files, and the alert `RoadmapServiceJobCreateRefused` shows the window.

## Rollout
The Service image follows Image Updater, and the policy follows the release tag of the Application in the homelab repository. So the new Service can arrive before the new policy. The old policy pins 4 CPU with 16Gi, so it refuses the docs-audit and fix-conflict Jobs of the new Service until the tag moves. Merge the homelab tag bump right after the release, or expect the refused-create alert for these two rows until it syncs. An old Service against the new policy is safe, because the ladder keeps 4 CPU with 16Gi.
