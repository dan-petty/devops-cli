# Tasks

## 1. Read the workflow files of a plan from the Changes part of a group line

Kind: behavior. Reads: `src/devops_cli/roadmap/phases/publish.py`, `src/devops_cli/roadmap/plan_read.py`, `src/devops_cli/roadmap/step_files.py`, `src/devops_cli/roadmap/implement/implement.py`, `tests/roadmap/phases/test_roadmap_phase_publish.py`, `tests/roadmap/implement/test_roadmap_implement_selection.py`, `tests/support/roadmap_implement.py`. Changes: `src/devops_cli/roadmap/phases/publish.py`, `tests/roadmap/phases/test_roadmap_phase_publish.py`, `tests/roadmap/implement/test_roadmap_implement_selection.py`.

- [x] 1.1 Write the tests first, in the two files, and run them: they fail on the base tree.
  In `tests/roadmap/phases/test_roadmap_phase_publish.py`:
  - `test_a_plan_that_names_a_workflow_file_only_in_reads_gives_none`: a plan with two numbered groups, each with a `Reads: ... Changes: ...` line that names the constant `WORKFLOW` of the file in the `Reads:` part only, a task sentence that names it and a `Verification:` line that names it; assert `workflow_paths` gives `()`.
  - `test_a_group_that_changes_workflow_files_names_them_sorted`: one group whose `Changes:` part names `WORKFLOW` plain and a second workflow path with the `(new)` mark, and whose `Reads:` part names a third workflow path; assert the tuple holds the two changed paths, sorted, and not the read path.
  - `test_a_group_without_a_line_keeps_its_code_spans`: one numbered group with no `Reads: ... Changes: ...` line, whose task sentence names `WORKFLOW`; assert `(WORKFLOW,)`.
  - `test_a_plan_with_no_group_keeps_its_code_spans_and_a_code_block_names_none`: a `tasks.md` with no numbered group, one code span that is `WORKFLOW`, and a fenced code block that holds another workflow path; assert `(WORKFLOW,)`.
  - `test_publish_refuses_a_workflow_file_that_the_plan_names_only_in_reads`: build the fake GitHub client as `test_the_plan_names_the_workflow_files_that_publish_may_write` does, with a merged `tasks.md` whose every group names `WORKFLOW` in the `Reads:` part only, read `plan_workflows`, apply a patch that changes `WORKFLOW` with `publish_patch` and `_target(stage_repo, branch, workflows=...)`, and assert `PublishRefusedError` holds the reason that `WORKFLOW` is a workflow file that the plan does not name.
  In `tests/roadmap/implement/test_roadmap_implement_selection.py`:
  - `test_an_open_plan_that_names_a_workflow_file_only_in_reads_takes_the_branch`: like `test_an_open_plan_that_names_a_workflow_file_waits_for_its_merge`, with a `tasks.md` whose group line names the example workflow path in the `Reads:` part only and a task sentence that names it; assert the item is selected with no reason.
  - Move the workflow path of `WORKFLOW_TASKS` into the `Changes:` part of the line of group 1 instead of the task sentence, so the two tests that use it name the file by the new rule.
  Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_publish.py tests/roadmap/implement/test_roadmap_implement_selection.py -k workflow`
- [x] 1.2 In `src/devops_cli/roadmap/phases/publish.py`, rewrite `workflow_paths` to walk `parse_task_groups(tasks)`: for each numbered group take `group_files(group.text).changes` when the line is there and catch `PlanReadError` (`src/devops_cli/roadmap/plan_read.py`) to take `document_code_spans(group.text)` when it is not; when the plan has no numbered group, take `document_code_spans(tasks)`. Keep the `posixpath.normpath` of each candidate and the filter on `CONST_GITHUB_WORKFLOWS_DIR`, and keep the sorted tuple of each path once. Import `PlanReadError` and `group_files` from `devops_cli.roadmap.plan_read` and `parse_task_groups` from `devops_cli.roadmap.step_files`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_publish.py tests/roadmap/implement/test_roadmap_implement_selection.py -k workflow`
- [x] 1.3 Name the rule in the docstrings of `workflow_paths` and `plan_workflows` of `src/devops_cli/roadmap/phases/publish.py`: the workflow files of a plan are the workflow paths of the `Changes:` part of the line of each numbered group, and of the code spans of a group without the line or of a plan with no group; a code block names no file; the hold and the right of `publish` read the one function. Keep the docstring of `plan_workflows` on the merged plan and on `()` for a plan that GitHub gives not.
  Verification: `$ uv run pytest -n 4 tests/roadmap`
- [x] 1.4 Run the checks that the whole package and the change need.
  Verification: `$ uv run pytest -n 4 tests/roadmap`
  Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 2. Ask for the line in the rule of a plan

Kind: data. Reads: `openspec/config.yaml`. Changes: `openspec/config.yaml`.

- [x] 2.1 Add one rule to `rules.tasks` of `openspec/config.yaml`: a group that has a task which names a workflow file, a path under the workflows folder, writes the line `Reads: ... Changes: ...` under the heading of the group, with `Changes:` naming the files that the group changes and `Reads:` naming the files that it only reads. It says also that the roadmap hold and the `workflows` permission of `publish` read a workflow file from `Changes:` only, and that each code span of a group without the line counts.
  Verification: `$ uv run openspec instructions tasks --change 12402-hold-only-a-plan-that-changes`
  Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 3. State the rule where the documents say when a plan names a workflow file

Kind: documents. Reads: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/implement.md`, `openspec/specs/roadmap-phases/spec.md`, `openspec/specs/roadmap-fix-checks/spec.md`. Changes: `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/implement.md`, `openspec/changes/12402-hold-only-a-plan-that-changes/specs/roadmap-phases/spec.md`, `openspec/changes/12402-hold-only-a-plan-that-changes/specs/roadmap-fix-checks/spec.md`.

- [x] 3.1 In `docs/ROADMAP_WORKFLOW.md`, state the rule once in the note on the table that explains G1, and once in the bullet of the staged rule that names `plan_names_workflow`: a plan names a workflow file when a numbered group of its `tasks.md` names the path in the `Changes:` part of its `Reads: ... Changes: ...` line, and, for a group with no such line and for a plan with no group, when a code span of that text is a path under the workflows folder. Keep the sentences in ASD-STE100 style and keep the code spans to paths that exist.
  Verification: `$ uv run devops docs check`
- [x] 3.2 In `docs/roadmap/implement.md`, add the same rule to the paragraph of the job that leaves an item out, after the sentence that the `tasks.md` on the plan branch of a Staged item names a workflow file, and change step 3 of the job to say that `publish` refuses a workflow file that the merged `tasks.md` does not name by that rule.
  Verification: `$ uv run devops docs check`
  Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 3.3 Modify the scenario "A workflow file that the plan names" of the requirement "Publish applies one patch as one commit of the bot" of `openspec/specs/roadmap-phases/spec.md` and the scenario "The workflow files of the plan" of the requirement "The repair runs as the phases prepare, agent and publish" of `openspec/specs/roadmap-fix-checks/spec.md`, so both read the workflow files of the merged plan by the new rule: the `Changes:` part of the line of each numbered group, and the code spans of a group without the line or of a plan with no group.
  Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_publish.py tests/roadmap/implement/test_roadmap_implement_selection.py -k workflow` on `origin/main` and post the pytest summary line of the run in one comment on the item, with the line `<!-- devops-roadmap-agent-result -->`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
