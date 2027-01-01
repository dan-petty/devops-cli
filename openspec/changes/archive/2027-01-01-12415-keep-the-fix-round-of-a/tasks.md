# Tasks

## 1. The fix round of a plan draft gets its own task

Kind: behavior. One pull request: the failing tests, the task message and the kind that `prepare`
records.

- [x] 1.1 Add to `tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py` the test
  `test_the_task_of_a_plan_draft_implements_nothing`. Build an `AgentInput` of
  `src/devops_cli/roadmap/steps/fix_checks_phases.py` with `repo=STAGE_REPO`, a temporary
  `checkout`, `base="0" * 40`, `item=1`, `check="roadmap review"`, `log=""`,
  `comments="review text"` and `kind=DraftKind.STAGE_PLAN`, and assert that `_task(inputs, "main")`
  states that the pull request holds only a plan, that the agent implements nothing, ticks no task
  and archives nothing, and that it ends with the comments. Assert also that the same input with
  `kind=DraftKind.IMPLEMENT` gives the text `MESSAGES.roadmap.agent_task_review` formatted with
  `check`, `number=1`, `repo=STAGE_REPO`, `default="main"`, `log=""` and the comments. The test fails
  on `main`: `AgentInput` has no `kind` and `_task` gives both drafts the review task.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py::test_the_task_of_a_plan_draft_implements_nothing`
- [x] 1.2 Add to the same file the test `test_prepare_records_the_kind_of_a_plan_draft`. Use the
  `draft` fixture and clear `ImplementRecordKey.PR` of the item, so that `kind_of` gives
  `DraftKind.STAGE_PLAN`. Run `prepare_phase` on a temporary `RunFolders`, read
  `work/input.json` with `AgentInput.model_validate_json` and assert that `kind` is
  `DraftKind.STAGE_PLAN`. The test fails on `main`: `prepare` records no kind.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py::test_prepare_records_the_kind_of_a_plan_draft`
- [x] 1.3 Add the message `agent_task_plan` to `src/devops_cli/lang/en/messages.py` next to
  `agent_task_review`: the pull request of issue `{number}` of `{repo}` holds only a plan, the agent
  changes only `proposal.md`, `design.md`, `tasks.md` and the spec deltas of the change folder under
  `openspec/changes/`, it implements nothing, ticks no task and archives nothing, the default branch
  is `origin/{default}`, and the log of the failed check `{check}` or the text of the reviews
  follows as data. Give `AgentInput` the field `kind: DraftKind`, and make `_task` return
  `agent_task_plan` when `inputs.kind is DraftKind.STAGE_PLAN`, and the two current texts for the
  other kinds. In `prepare_round`, write `kind` with
  `kind_of(facts.item, facts.pull, facts.status.title)`, the call that `_target` makes at
  `fix_checks_phases.py:555`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`
  - Verification: `$ uv run devops docs generate --check`

- [x] 1.4 In `src/devops_cli/ai/tasks/roadmap_implement.md`, name a plan pull request as a third kind
  of task in step 3. Say that the agent repairs only the files of the change folder, implements
  nothing, ticks no task and archives nothing. Say in step 5 that the tick and archive rule is for
  a change that the agent implements. Correct `docs/roadmap/implement.md` to match the prompt.
- [x] 1.5 Add the requirement `The implement prompt keeps a plan pull request inside the plan` with
  its scenario to `openspec/changes/12415-keep-the-fix-round-of-a/specs/roadmap-implement-runner/spec.md`.

## 2. The publish of a plan draft keeps to the change folder

Kind: behavior. One pull request: the shared plan-path rule, the refusal and the plumbing of the
change folder.

- [x] 2.1 Write `tests/roadmap/test_roadmap_plan_files.py` with the test
  `test_the_plan_path_rule_names_its_refused_path`. Give `src/devops_cli/roadmap/plan_files.py` the
  folder `openspec/changes/12415-keep-the-fix-round-of-a` and the path
  `src/devops_cli/roadmap/phases/publish.py`, and assert that the reason is
  `MESSAGES.roadmap.stage_publish_path_refused` with that path and that folder. Assert an empty
  reason for each plan file of the folder: `.openspec.yaml`, `proposal.md`, `design.md`, `tasks.md`
  and `specs/roadmap-fix-checks/spec.md`. Assert that the empty folder refuses each of these paths,
  so that a plan draft whose clone holds no change folder of its item refuses every change. Assert
  also that `plan_change_folder` of a temporary directory that holds
  `openspec/changes/12415-keep-the-fix-round-of-a/proposal.md` gives
  `openspec/changes/12415-keep-the-fix-round-of-a`, and gives the empty text for a directory that
  holds no change folder of the item. The test fails on `main`: the module is not there.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_plan_files.py::test_the_plan_path_rule_names_its_refused_path`
- [x] 2.2 Add to `tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py` the test
  `test_a_plan_draft_round_refuses_a_change_outside_the_plan`. Use the `draft` fixture, clear
  `ImplementRecordKey.PR` of the item, and run the three phases with the repair of `_commit_fix`,
  which writes `src/devops_cli/shout.py`. Assert that the report is `stopped`, that its reason holds
  `src/devops_cli/shout.py`, and that `origin` holds the same head of the branch as before the
  round. The test fails on `main`: the round pushes the code.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py::test_a_plan_draft_round_refuses_a_change_outside_the_plan`
- [x] 2.3 Add to the same file the test `test_a_plan_draft_round_pushes_a_change_of_the_plan`. Use
  the `draft` fixture with the change folder `openspec/changes/1-sample/proposal.md` of the staged
  branch, clear `ImplementRecordKey.PR`, and let the agent of the repair add one line to that
  `proposal.md`. Assert that the report is `repaired` and that `origin` holds one new commit of the
  bot on the branch. The test fails on `main`: `prepare` records no change folder and `publish`
  holds no plan rule, so the push is the same.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py::test_a_plan_draft_round_pushes_a_change_of_the_plan`
- [x] 2.4 Write `src/devops_cli/roadmap/plan_files.py` with the fields `PLAN_FILES` and `SPEC_FILE`,
  moved from `src/devops_cli/roadmap/stage/stage_job_phases.py:1173-1179`, the functions
  `is_plan_file`, `plan_path_refused` and `plan_change_folder` of the design, and the module text.
  Call `plan_path_refused` from `_plan_texts` of `stage_job_phases.py` in place of its own test, and
  delete `_PLAN_FILES` and `_SPEC_FILE` there. Let `_find_change_dir` of `phases/rebase.py` call
  `plan_change_folder` for its active folder. Add `plan_folder: str | None = None` to
  `PublishTarget`, `JudgedRound` and `FixState` of
  `src/devops_cli/roadmap/steps/fix_checks_phases.py`. Set it in `prepare_round` to
  `plan_change_folder(checkout.path, facts.item_num)` when the draft is a plan, which is the empty
  text when the clone holds no change folder of the item, and to `None` for a delivery draft; pass
  it from `_judged_from_state` to `JudgedRound`; give it to `_target` from `_push`, which sets it on
  `PublishTarget` when the draft is a plan. Add to `_refusals` of
  `src/devops_cli/roadmap/phases/publish.py` the refusal of `plan_path_refused(change.path,
  target.plan_folder)` for each change whose reason is not empty, when `target.plan_folder` is not
  `None`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/roadmap/test_roadmap_plan_files.py tests/roadmap/phases/test_roadmap_phase_publish.py`
- [x] 2.5 Confirm that the stage `publish` refuses and accepts the same paths with the moved rule,
  and that the delivery publish of the implement job changes nothing.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_publish.py tests/roadmap/stage/test_roadmap_stage_publish_checks.py tests/roadmap/phases/test_roadmap_phase_publish_branch.py`

## 3. The document names the boundary of a plan draft

Kind: documents. No test.

- [x] 3.1 In `docs/ROADMAP_WORKFLOW.md`, in the paragraph that says that a draft plan that fails a
  check is repaired by `fix-checks`, state that a fix round of a plan draft changes only the files of
  its change folder, and that `publish` refuses a patch with a file outside the plan.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
