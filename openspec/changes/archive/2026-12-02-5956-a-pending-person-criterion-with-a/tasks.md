# Tasks

## 1. Read a pending-person bullet with one criteria reader

Kind: behavior. Reads: `src/devops_cli/roadmap/plan_read.py`, `tests/roadmap/test_roadmap_plan_read.py`, `tests/invariants/test_change_folders.py`, `tests/roadmap/stage/test_roadmap_stage_failure_class.py`, `tests/roadmap/stage/test_roadmap_stage_plan_check.py`, `tests/roadmap/stage/test_roadmap_stage_renames.py`, `tests/roadmap/stage/test_roadmap_stage_task_verification.py`, `tests/roadmap/stage/test_roadmap_stage_trace_repair.py`, `tests/roadmap/stage/test_roadmap_stage_verify.py`, `tests/roadmap/steps/test_roadmap_fix_plan.py`, `tests/roadmap/test_roadmap_plan_branches.py`, `tests/roadmap/test_roadmap_plan_read_weakened.py`, `tests/roadmap/test_roadmap_plan_rewrite.py`. Changes: `src/devops_cli/roadmap/plan_read.py`, `tests/roadmap/test_roadmap_plan_read.py`.
Adds: `read_criteria`

- [x] 1.1 In `tests/roadmap/test_roadmap_plan_read.py`, write `test_read_criteria_reads_a_pending_person_bullet_that_holds_a_comma` first. It fails on the base: `_criteria` splits the text after `Pending person:` at the first `, `, so the criterion `A person runs the steps, and records the output` reads as `A person runs the steps`. After the change, `read_criteria` of a `## Criteria` section whose pending-person bullet holds the one JSON object `{"criterion": "A person runs the steps, and records the output", "reason": "It needs the live cluster."}` gives one entry with that criterion and that reason, and the plain bullet `- Pending person: A person runs the steps., It needs the live cluster.` gives the criterion `A person runs the steps.` and the reason `It needs the live cluster.`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_read.py` fails on the base
- [x] 1.2 Rename `_criteria` in `src/devops_cli/roadmap/plan_read.py` to `read_criteria` and make it public. In the pending-person branch, parse the text after `_PENDING_PREFIX` with `json.loads`; accept a dict whose `criterion` and `reason` are strings; when the text is no such object, keep the split at the first `.,` when present, else at the first `, `. Call `read_criteria` from `read_change`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_read.py` passes

## 2. Write the pending-person criterion as one JSON object

Kind: behavior. Reads: `src/devops_cli/roadmap/plan_read.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_plan_read.py`, `tests/roadmap/stage/test_roadmap_stage_plan.py`, `tests/roadmap/implement/test_roadmap_implement_amend.py`. Changes: `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `tests/roadmap/test_roadmap_plan_read.py`, `tests/roadmap/stage/test_roadmap_stage_plan.py`.

- [x] 2.1 In `tests/roadmap/test_roadmap_plan_read.py`, write `test_a_pending_person_criterion_with_a_comma_reads_back` first. It fails on the base: `criteria_section` writes the line from the template `Pending person: {criterion}, {reason}`, so `read_change` gives the criterion `A person runs the steps` and the reason `and records the output, It needs the live cluster.`, and `read_back_problems` reports a `criteria` problem. After the change, `render_change` writes `tasks.md` with the criterion `A person runs the steps, and records the output` and the reason `It needs the live cluster.` as one JSON object, `read_change` gives both, and `read_back_problems` gives no problem for the criteria. The same test covers the criterion `A person checks the node, e.g., the drain check`. Update `test_tasks_md_lists_each_criterion_with_its_group_before_the_follow_up` in `tests/roadmap/stage/test_roadmap_stage_plan.py` to the JSON form, and add `test_the_plan_of_this_change_passes_the_content_check` in that module: it builds the plan's own `StageProposal` and asserts that `content_problems` gives no problem for it
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_read.py tests/roadmap/stage/test_roadmap_stage_plan.py` fails on the base
- [x] 2.2 Change `criteria_section` in `src/devops_cli/roadmap/stage/stage_change.py` to render a pending-person line as `Pending person:` and `json.dumps({"criterion": ..., "reason": ...})` of the two folded texts, and change the value of `stage_criteria_pending` in `src/devops_cli/lang/en/messages.py` to `Pending person: {entry}`. Then run `uv run devops roadmap eval stage --replay` and state the score before and after the change: the writer change must move no score
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_read.py tests/roadmap/stage/test_roadmap_stage_plan.py` passes

## 3. Read the criteria of the split with the plan reader

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_run.py`, `src/devops_cli/roadmap/plan_read.py`, `tests/roadmap/implement/test_roadmap_implement_resplit.py`, `tests/commands/test_roadmap_implement_phases.py`, `tests/commands/test_roadmap_step_fix_checks.py`, `tests/commands/test_roadmap_step_fix_conflict.py`, `tests/roadmap/implement/test_roadmap_implement_body_retry.py`, `tests/roadmap/implement/test_roadmap_implement_job.py`, `tests/roadmap/implement/test_roadmap_implement_job_recorded_tests.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/roadmap/implement/test_roadmap_implement_title_sync.py`, `tests/roadmap/implement/test_roadmap_implement_typed_result.py`, `tests/roadmap/implement/test_roadmap_implement_write_stops.py`, `tests/roadmap/test_roadmap_faults.py`, `tests/roadmap/test_roadmap_run_job_rows.py`. Changes: `src/devops_cli/roadmap/implement/implement_run.py`, `tests/roadmap/implement/test_roadmap_implement_resplit.py`.

- [x] 3.1 In `tests/roadmap/implement/test_roadmap_implement_resplit.py`, write `test_the_split_reads_the_criteria_with_read_criteria` first. It fails on the base: `_parse_tasks_criteria` splits the pending-person text at the first `,`, so the criterion `A person runs the steps, and records the output` reads as `A person runs the steps`. After the change, the split request carries one criterion whose criterion and reason equal the entry that `read_criteria` gives for the same `tasks.md`, and a `PlanReadError` of `read_criteria` stops the item with the class `plan_defect`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_resplit.py` fails on the base
- [x] 3.2 Delete `_parse_tasks_criteria` from `src/devops_cli/roadmap/implement/implement_run.py`, import `read_criteria` from `src/devops_cli/roadmap/plan_read.py`, and call it in `_handle_over_window` in place of the split of the criteria. Catch `PlanReadError` there and raise the stop with `FailureClass.PLAN_DEFECT` and `FailureAction.WAIT`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_resplit.py` passes

## Criteria

- Group 2: A round-trip test of a `pending-person` entry whose criterion holds a comma and no final full stop gives the same entry.
- Group 2: A round-trip test of a criterion that holds `e.g.,` gives the same entry.
- Group 3: The implement step reads the criteria of `tasks.md` with the reader of `plan_read`.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
