# Add model_calls to the stage line and restore two job rules

## Why

Closes #8205. The stage Job of three containers writes a result line with no `model_calls`: `_Publish.run` drops `outcome.requests`, `StageAttempt.counts` writes no such count, and the publish container runs no attempt context. The recording rules `devops_cli:job_model_calls_per_success:ratio*` then give the stage job no model calls. #8633 also generated `docs/roadmap/job-success.md` from `JOB_RESULTS`, and the new rows dropped the stage first-pass rule and the class rule of `fix_checks` that the code still follows.

## What Changes

- `StageAttempt` gains `model_calls: int | None = None`, and `counts()` writes it after `plan_calls` when it is not None. `_Publish.run` sets it from `outcome.requests` and keeps `plan_calls=1`. An attempt with no such count (a kept plan, an outcome file that `publish` refuses, a failed end that the Service recovers) leaves `model_calls` out.
- The `stage` row of `JOB_RESULTS` names `model_calls` and gives the two stage rules. The `fix_checks` row gives the class rule: `provider`, `limit_reached`, `conflict`, `ci_infra`, no class for an unknown key, `timeout`, no class for `error`, and the class of the pod end for `none`.
- `docs/roadmap/job-success.md` is regenerated.
- The capability `roadmap-service-logs` gains the requirement.

## Capabilities

- `roadmap-service-logs`: `model_calls` on the stage line.

## Impact

The stage line gains one count for each staged attempt, and the model-call ratio of the recording rules covers the stage job. No behavior of a job changes: no gate, no cap and no retry.

## Feasibility

On `origin/main` the test `test_an_agent_run_with_many_requests_is_one_plan_call_and_a_first_pass` finds no `model_calls` key with `requests=154`, and passes with `model_calls=154` after the change. `StageOutcome.requests` is set by the `coder` and the `kilo` engine. `git show bcd173a94^:docs/roadmap/job-success.md` holds the dropped text.

## Existing Tool Considered

None covers it: the field is one count of the line that the job writes. The change adds one dataclass field and moves text into the contract, about 15 lines, 6k tokens and 1 hour.
