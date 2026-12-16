# Tasks

## 1. The infra-plan publish writes its result line

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_step_infra_plan.py`, `src/devops_cli/roadmap/steps/infra_plan.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/commands/roadmap_step_docs_audit.py`, `tests/commands/test_roadmap_step_infra_plan.py`, `tests/support/roadmap_job_result.py`. Changes: `tests/commands/test_roadmap_step_infra_plan.py`, `tests/roadmap/test_job_result.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/commands/roadmap_step_infra_plan.py`.

- [x] 1.1 Write the failing tests in `tests/commands/test_roadmap_step_infra_plan.py`, reading the line with `stderr_result_fields(result.stderr)` (`tests/support/roadmap_job_result.py:35-49`): the `publish` phase of a run folder whose `out/infra-plan.json` holds a plan with the status `failed` exits 1 and writes one line `roadmap job result: job=infra_plan` with `result=failed`, `success=false`, `class=infra_plan_publish` and `playbook` of the option; the `publish` phase that posts the comment writes one line with `result=planned`, `success=true` and `class=none`; the `publish` phase that refuses a plan of another repository writes `result=failed` with `class=ci_infra`; `prepare`, `agent` and a phase of a repository below the access level write no line. Point the empty-output assertion of `test_the_three_phases_on_one_run_folder_give_the_comment_of_one_run` (`tests/commands/test_roadmap_step_infra_plan.py:173-183`) at the stdout of the three phases, because `published.output` now holds the JSON line of stderr.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_roadmap_step_infra_plan.py`

- [x] 1.2 Add the contract rows. In `src/devops_cli/roadmap/job_result.py`: `RoadmapJob.INFRA_PLAN = "infra_plan"` after `INFRA_APPLY`; `class InfraPlanResult(StrEnum)` with `PLANNED = "planned"` and `FAILED = "failed"`; `RoadmapJob.INFRA_PLAN: frozenset({InfraPlanResult.PLANNED.value})` in `SUCCESS_RESULTS`; and a `JobResultContract` row after the row of `RoadmapJob.INFRA_APPLY` (`:814-821`) with the source of a run and of the `publish` phase of its runner Job (#9286), the results `planned` and `failed`, and the name `playbook`. In `src/devops_cli/roadmap/failure.py`: `FailureClass.INFRA_PLAN_PUBLISH = "infra_plan_publish"` after `SPEND_LIMIT`, with `FailureAction.WAIT` in `ACTION_BY_CLASS` and no entry in `INFRA_CLASSES` or `CLASS_BY_EXCEPTION`. Add `RoadmapJob.INFRA_PLAN: {result.value for result in InfraPlanResult}` to the dict of `tests/roadmap/test_job_result.py:131-147`.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_job_result.py tests/roadmap/test_roadmap_failure.py tests/roadmap/test_roadmap_attempt_context.py`

- [x] 1.3 Wrap the command in `src/devops_cli/commands/roadmap_step_infra_plan.py`, as `src/devops_cli/commands/roadmap_step_docs_audit.py:88-142` does: add `_run_with_result_line`, which calls `_run` inside `job_lines_to_stderr()` and writes one line from its code (`planned` for 0, `failed` with `FailureClass.INFRA_PLAN_PUBLISH` for a non-zero code), and writes `failed` with `_failure_class(exc)` when an exception stops the run; `_failure_class` gives `failure_class_of(exc)` for a `DevOpsCLIError` and `FailureClass.INFRA_PLAN_PUBLISH` for another exception. `_run` returns the code of the one-run form and of `publish`, and `None` for `prepare`, `agent` and a repository that `phase_access_allows` refuses; `_run_phase` returns `int | None` the same way. Move the `--work` check (`:75-77`) to `infra_plan_cmd`, after the dry-run branch. Keep the `print_error` of a phase and the error of the one-run form at the CLI boundary. `item` is the pull number from `--pull`.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_roadmap_step_infra_plan.py tests/roadmap/steps/test_roadmap_step_infra_plan.py tests/roadmap/test_job_result.py`

- [x] 1.4 Name the cause of the recorded Job in the pull request body. The `publish` phase of the `infra-plan` Job of dan-petty/homelab pull 1547 most likely ended on the `return 1` (not proven until the next Job is read) of a plan with the status `failed` (`src/devops_cli/roadmap/steps/infra_plan.py:237`): the only other path that exits non-zero prints its error to stdout (`src/devops_cli/commands/roadmap_step_infra_plan.py:62`), and the issue reports an empty publish log. Give the class that this path now writes, `infra_plan_publish`, name the proof of the path, and say that the next `infra-plan` Job of a homelab pull request that touches the `site.yaml` roles ends Succeeded or logs that class.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_roadmap_step_infra_plan.py`

## 2. The lists of jobs in the tests of the reports

Kind: other. Reads: `src/devops_cli/roadmap/job_grade_report.py`, `tests/commands/test_roadmap_eval_grades.py`, `tests/roadmap/test_job_grade_report.py`. Changes: `tests/commands/test_roadmap_eval_grades.py`, `tests/roadmap/test_job_grade_report.py`, `tests/roadmap/__snapshots__/test_job_grade_report.ambr`.

- [x] 2.1 Add the row of the new job after `infra_apply` in the two lists: `("infra_plan", None, "too few")` in `test_json_gives_one_object_for_each_workflow_and_repository` (`tests/commands/test_roadmap_eval_grades.py:64-82`) and `("infra_plan", None)` in `test_each_workflow_and_repository_gets_one_row` (`tests/roadmap/test_job_grade_report.py:87-104`). Regenerate the snapshot of `test_the_table_shows_each_workflow` in `tests/roadmap/__snapshots__/test_job_grade_report.ambr` with `uv run pytest -n 2 tests/roadmap/test_job_grade_report.py --snapshot-update`.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_roadmap_eval_grades.py tests/roadmap/test_job_grade_report.py`

## 3. Documents

Kind: other. Reads: `docs/roadmap/job-success.md`, `docs/ROADMAP_WORKFLOW.md`, `src/devops_cli/docs/generator.py`. Changes: `docs/roadmap/job-success.md`, `docs/ROADMAP_WORKFLOW.md`.

- [x] 3.1 Regenerate the `JOB_RESULTS` block of `docs/roadmap/job-success.md` with `uv run devops docs generate`, and add the row of `infra_plan_publish` with the action `wait` to the table of the section "The failure classes" of `docs/ROADMAP_WORKFLOW.md` (`:236-261`), with the meaning that the `publish` phase of `infra-plan` exited non-zero with no typed error.
  - Verification: `$ uv run devops docs check`

- [x] 3.2 Write in the paragraph of `docs/roadmap/job-success.md:79` that the infra-plan Job writes its `infra_plan` line from `publish`, and that a `publish` phase that exits non-zero names a class.
  - Verification: `$ uv run pytest -n 2 tests/docs/test_docs_job_result_bounds.py`

## 4. The cause of the recorded Job

Kind: behavior. Reads: `Dockerfile`, `smoke.Dockerfile`, `k8s/devops/cronjob-runner.yaml`. Changes: `Dockerfile`, `smoke.Dockerfile`.

- [x] 4.1 Add the failing check to the `runner-smoke` stage, then give the runner image a passwd entry for user 10001. The plan comment of dan-petty/homelab pull 1564 names the cause on each host: `No user exists for uid 10001`. A runner Job runs as that user since #9385, and the image had an entry for user 1000 only.
  - Verification: `$ podman build -f smoke.Dockerfile --target runner-smoke --build-arg RUNNER_IMAGE=<runner image> .`

## Workflow follow-up

- Pending an agent: after the release, find the next `infra-plan` Job of dan-petty/homelab with `kubectl -n devops get pods -l app.kubernetes.io/name=devops-cli-job --sort-by=.metadata.creationTimestamp -o name | grep -F infra-plan-homelab | tail -n 1`, read its publish log with `kubectl -n devops logs <pod> -c publish` (or, when the pod is gone, the Loki query `{namespace="devops"} |= "roadmap job result: job=infra_plan"` for that pod), and post one comment on the item giving the pod, the state of the Job, and its `roadmap job result: job=infra_plan` line: either Succeeded, or `success=false` with its class.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
