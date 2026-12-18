# Design

## Context

See proposal.md for the problem and the evidence.

`publish_infra_plan` posts the marked comment and then returns `1` when the plan status is `FAILED` (`src/devops_cli/roadmap/steps/infra_plan.py:224-237`). `run_infra_plan` does the same (`src/devops_cli/roadmap/steps/infra_plan.py:240-268`). The command maps a zero return to `result=planned` and any non-zero return to `result=failed` with `FailureClass.INFRA_PLAN_PUBLISH` (`src/devops_cli/commands/roadmap_step_infra_plan.py:90-104`). The result line takes its class from a `FailureClass` member (`src/devops_cli/roadmap/job_result.py:574-615`), and `ACTION_BY_CLASS` has one action for each member (`src/devops_cli/roadmap/failure.py:155-182`).

## Goals / Non-Goals

- Goal: the exit code records whether the comment was posted, and the result line records the plan outcome.
- Goal: the class `infra_plan` names a posted plan with status `failed`, and `infra_plan_publish` stays for a publish failure with no typed error.
- Non-goal: change the exit code of `devops infra plan`, which still exits 1 for a failed plan (`openspec/specs/infra-plan/spec.md`, "A failed run is a failed plan").
- Non-goal: change the alert rules or the Job TTL.

## Decisions

- **Return the plan result from the step.** `publish_infra_plan` returns `InfraPlanResult` (`PLANNED` or `FAILED`) after it posts the comment, and `run_infra_plan` returns `InfraPlanResult | None`, with `None` when it posts no comment. `_run` returns that value instead of an exit code. `_run_with_result_line` writes `result=failed` with `class=infra_plan` and exits 0 for `FAILED`, writes `result=planned` with `class=none` for `PLANNED`, and writes no line for `None`. A raised exception still writes `result=failed` with the typed error class, or `infra_plan_publish` when it has no typed class, and exits non-zero.
- **Add `FailureClass.INFRA_PLAN = "infra_plan"` with `FailureAction.WAIT`.** `log_job_result` accepts only a `FailureClass` member, and `ACTION_BY_CLASS` requires one action for each member. The class is not an infrastructure cut, so it stays out of `INFRA_CLASSES` and writes `infra=false`. `TYPED_BY_SITE` in `tests/roadmap/test_roadmap_failure.py:375-395` lists each class that a site sets, so it gains `INFRA_PLAN`.
- **Keep `infra_plan_publish` for an untyped publish failure.** The existing `_run_with_result_line` exception path already gives that class when `failure_class_of` has no class (`src/devops_cli/commands/roadmap_step_infra_plan.py:96-99`). It stays the class of a failure to post the comment.
- **Update the documents.** Add the `infra_plan` row and correct the `infra_plan_publish` row in the failure class table of `docs/ROADMAP_WORKFLOW.md:286`. Update the infra-plan sentence of `docs/roadmap/job-success.md:80` to say that the line carries a class on a failed plan also when the publish exits 0.

## Rejected alternatives

- Keep `publish_infra_plan` and `run_infra_plan` returning an exit code and read `out/infra-plan.json` again in the command to find the plan status. That reads and validates the output twice in the publish phase, and the one-run form has no `out/infra-plan.json` file to read (`src/devops_cli/roadmap/steps/infra_plan.py:224-237`, `:240-268`).
- Write `class=infra_plan` as a raw string without a `FailureClass` member. `log_job_result` types the argument as `FailureClass | None` (`src/devops_cli/roadmap/job_result.py:574-580`), and `ACTION_BY_CLASS` must hold one action for each class (`src/devops_cli/roadmap/failure.py:155-182`).
- Keep exit 1 for a failed plan and suppress `KubeJobFailed` with an alert rule. The Job still ends Failed and its `ttlSecondsAfterFinished` still holds it for 24 hours, which is the reported problem.

## Risks / Trade-offs

- A failed plan no longer fires a Job failure alert. The result line still records `result=failed`, `success=false` and `class=infra_plan`, so the job grade and Loki queries count it. A publish failure still exits non-zero and fires the Job alert.
- A caller of `run_infra_plan` that reads its return value as an exit code changes to read `InfraPlanResult | None`. The command and its tests are the only callers (`src/devops_cli/commands/roadmap_step_infra_plan.py:129`, `tests/roadmap/steps/test_roadmap_step_infra_plan.py:144-186`).

## Open Questions

None.
