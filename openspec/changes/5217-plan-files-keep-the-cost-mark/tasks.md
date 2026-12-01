# Tasks

## 1. Write the cost mark and the line estimates into the change folder

Kind: behavior. Reads: `src/devops_cli/roadmap/plan_read.py`, `tests/roadmap/stage/test_roadmap_stage_content.py`, `tests/roadmap/stage/test_roadmap_stage_plan.py`, `tests/roadmap/implement/test_roadmap_implement_amend.py`. Changes: `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `tests/roadmap/stage/test_roadmap_stage_plan.py`, `tests/roadmap/stage/test_roadmap_stage_content.py`, `tests/roadmap/stage/__snapshots__/test_roadmap_stage_plan.ambr`.
Adds: `stage_builds_own`, `stage_group_new_lines`

- [x] 1.1 Write `test_a_true_builds_own_ends_the_existing_tool_section` and `test_a_group_writes_the_line_estimate_of_each_created_path` in `tests/roadmap/stage/test_roadmap_stage_plan.py`, and `test_content_problems_accepts_the_cost_mark_plan` in `tests/roadmap/stage/test_roadmap_stage_content.py`. The second test calls `group_text` for a group that creates a path and for a group that creates none, and it calls `render_change` for a proposal with `builds_own` true and for one with false. Each of the two writer tests fails on the base: the writer writes no `New lines:` line under the files line of a group that creates a path, and no builds-own sentence at the end of `## Existing Tool Considered`. The third test builds the plan's own `StageProposal` and asserts that `content_problems` returns no problem for it
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_plan.py tests/roadmap/stage/test_roadmap_stage_content.py` fails on the base
- [x] 1.2 Add `stage_builds_own` and `stage_group_new_lines` to `src/devops_cli/lang/en/messages.py`, beside `stage_group_files`. In `src/devops_cli/roadmap/stage/stage_change.py`, end the `## Existing Tool Considered` section of the proposal with the builds-own sentence when `builds_own` is true, and write one `New lines:` line under the files line of each group whose `creates` is not empty, with each created path in a code span and its `creates_lines` value. Keep the `(new)` mark on the files line. Update `tests/roadmap/stage/__snapshots__/test_roadmap_stage_plan.ambr`. Then run `uv run devops roadmap eval stage --replay` and state the score of the golden set before and after the change in the pull request body
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_plan.py tests/roadmap/stage/test_roadmap_stage_content.py` passes

## 2. Read the cost mark and the line estimates back

Kind: behavior. Reads: `src/devops_cli/roadmap/plan_read.py`, `src/devops_cli/roadmap/plan_check.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `tests/roadmap/test_roadmap_plan_read.py`, `tests/roadmap/test_roadmap_plan_check.py`, `tests/roadmap/stage/test_roadmap_stage_plan.py`, `tests/invariants/test_change_folders.py`, `tests/roadmap/stage/test_roadmap_stage_drift.py`, `tests/roadmap/stage/test_roadmap_stage_failure_class.py`, `tests/roadmap/stage/test_roadmap_stage_held.py`, `tests/roadmap/stage/test_roadmap_stage_plan_check.py`, `tests/roadmap/stage/test_roadmap_stage_renames.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py`, `tests/roadmap/stage/test_roadmap_stage_task_verification.py`, `tests/roadmap/stage/test_roadmap_stage_trace_repair.py`, `tests/roadmap/stage/test_roadmap_stage_verify.py`, `tests/roadmap/steps/test_roadmap_fix_plan.py`, `tests/roadmap/test_roadmap_plan_branches.py`, `tests/roadmap/test_roadmap_plan_read_weakened.py`, `tests/roadmap/test_roadmap_plan_rewrite.py`, `tests/roadmap/test_roadmap_pull_form.py`. Changes: `src/devops_cli/roadmap/plan_read.py`, `src/devops_cli/roadmap/plan_check.py`, `tests/roadmap/test_roadmap_plan_read.py`, `tests/roadmap/test_roadmap_plan_check.py`.
Adds: `_builds_own`, `_creates_lines`

- [ ] 2.1 Add `test_builds_own_reads_back` and `test_created_line_estimates_read_back` to `tests/roadmap/test_roadmap_plan_read.py`, and update `test_the_fields_that_no_file_holds`, `test_each_golden_plan_reads_back`, `test_a_rendered_change_reads_back` and the plan-head test there. Update each expected figure in `tests/roadmap/test_roadmap_plan_check.py`, whose cases call `measure_groups`. The helper `_same_group` in `tests/roadmap/test_roadmap_plan_read.py:def _same_group` goes away with its three uses, and each assertion compares with the group that the test rendered, because the reader now gives the written estimate. `test_no_fact_is_lost` fails on the base for a proposal whose `builds_own` is true, because `file_facts` gives the fixed value false at `src/devops_cli/roadmap/plan_read.py:712:"builds_own": False,`; this group removes that fixed value, so `test_each_golden_plan_reads_back` gives plan 3247 the value true. The new tests call `render_change`, `read_change` and `file_facts`, and they fail on the base, which gives `builds_own` false and one line for each created path
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_read.py tests/roadmap/test_roadmap_plan_check.py` fails on the base
- [ ] 2.2 In `src/devops_cli/roadmap/plan_read.py`, add `_builds_own` to set `builds_own` true and to cut the builds-own sentence from `existing_tool` when it is the last line of the section, and `_creates_lines` to read the `New lines:` line of a group into `creates_lines`, with the value 1 for a created path that has no entry. Change `_group_facts` to keep each written estimate, in the order of the changed paths. Remove the fixed `"builds_own": False,` entry from `file_facts` at `src/devops_cli/roadmap/plan_read.py:712`, so `file_facts` keeps the builds-own value of the proposal beside each written line estimate. Remove `builds_own` and `creates_lines` from `FIELDS_NOT_IN_FILES`. Correct the docstring in `src/devops_cli/roadmap/plan_check.py` that says that the plan holds no estimate of the lines of a created file
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_plan_read.py tests/roadmap/test_roadmap_plan_check.py` passes

## 3. Describe the estimate of a created file on the plan-check page

Kind: other. Reads: `docs/roadmap/plan-check.md`, `src/devops_cli/roadmap/plan_read.py`. Changes: `docs/roadmap/plan-check.md`.

- [ ] 3.1 Replace the sentence of `docs/roadmap/plan-check.md` that says that the plan holds no estimate of the lines of a created file. State that the reader takes the estimate from the `New lines:` line of a group, so the figure of the command equals the figure of the stage job for the same group. State that the reader takes `builds_own` from the last line of `## Existing Tool Considered`
  - Verification: `$ uv run devops ci docs` passes
- [ ] 3.2 Edit `docs/roadmap/plan-check.md`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 2: `uv run pytest tests/roadmap/test_roadmap_plan_read.py::test_builds_own_reads_back` and `::test_created_line_estimates_read_back` pass.
- Group 2: `uv run pytest tests/roadmap/test_roadmap_plan_read.py::test_the_fields_that_no_file_holds` holds `FIELDS_NOT_IN_FILES` to `summary`, `pull_request_body` and `weakened_checks`, and `::test_no_fact_is_lost` passes.
- Group 2: `uv run pytest tests/roadmap/test_roadmap_plan_read.py::test_each_golden_plan_reads_back` gives `builds_own` true for plan 3247.
- Group 2: `uv run devops ci test tests/roadmap/implement/test_roadmap_implement_amend.py tests/roadmap/stage tests/roadmap/test_roadmap_plan_check.py` passes, with the snapshots updated.
- Group 2: `uv run devops ci fail-to-pass --base origin/main` shows that `test_builds_own_reads_back`, `test_created_line_estimates_read_back` and `test_the_fields_that_no_file_holds` fail on the base and pass on the head. The PR cites the run.
- Pending person: Validation table in a PR comment, as in #5205: the read on origin/main and on the branch of each open plan PR head and each plan PR closed in the last 14 days, with `builds_own` and the sum of the line estimates. No head that origin/main reads is refused on the branch. The fixtures in `tests/fixtures/roadmap/plan_heads/` read with the same values as on the base., The table needs live GitHub data on the head of other plan pull requests and a person to write the comment; the offline reader test over the stored heads is part of group 2.
- Group 3: `uv run devops docs check` passes.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
