# Design

## Decisions
- **A ladder, not a function of the plan.** The table `RUNNER_SIZES` keeps its form: a tuple of rows, the largest first. `runner_size(row)` maps a job type to a row with a small dict, and a job type with no entry gets the first row. No new mechanism: each unit builder already passes a `RunnerSize`.
- **The first row stays for the implement Job.** Its 7-day highest working set is 15,438 MiB over 97 pods, with no kernel kill at 16Gi. The row keeps its sample of the pods that the kernel killed at 11Gi (#8488). The newer peak is 94 % of 16Gi, above the 80 % room of T1. That is a separate finding, because the implement Job does not shrink.
- **Memory is the peak plus 50 %, rounded up** to a whole GiB, or to 512 MiB under 1 GiB: docs-audit 3,748 MiB gives 6Gi, fix-checks 6,166 MiB gives 10Gi, and fix-conflict 327 MiB gives 512Mi. A test holds the rule. Each row meets T1 (peak at most 80 % of the memory).
- **CPU follows the data where it can.** The fix-checks Job runs the checks, so it keeps 4 CPUs (highest 1-minute rate 3.92, and 1 CPU fails the pre-push check, #8005). The docs-audit Job peaked at 1.62 CPUs, so it has 3. The fix-conflict Job peaked at 0.03 CPUs, and the worker count must equal the CPU limit, so the smallest row has 1 CPU.
- **One policy expression.** The size rule lists the 4 rows as a CEL list of pairs. Any row is admitted for any runner job type, as before: the policy pins the ladder, and the code picks the row.
- **The test evaluates the rule.** `cel-python` compiles the real expression from the manifest and evaluates it on the Job that the builder makes for each job type and on a grid of 5 CPU and 10 memory values. A server-side dry run on the API server checks that the policy compiles there.

## Rejected alternatives
- **Size by the plan or by the repository.** The Service does not read the plan for the size (#8213). A job type is a stable key; the plan is not.
- **Admit any size below 16Gi.** The policy then pins no row, and a bug in the code could send a size that the measurement does not support.
- **Check the policy text by pattern in the tests.** A pattern test passes when the expression is wrong. An evaluation fails.
- **Change the stage Job.** Its 7-day highest working set is 13.5 GiB over 128 pods, so the 12Gi request and 16Gi limit need no change by the rule of the owner.
