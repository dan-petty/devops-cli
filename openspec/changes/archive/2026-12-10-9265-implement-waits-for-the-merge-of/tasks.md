# Tasks

## 1. A refused workflow file is a plan defect (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/failure.py`. Changes: `src/devops_cli/roadmap/failure.py`, `tests/roadmap/test_roadmap_failure.py`.

- [x] 1.1 Write the failing test: the stop text of #7654 gives `plan_defect`, an action that is not `retry`, and a class that is not in `INFRA_CLASSES`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py -q`
- [x] 1.2 Add the refusal text to `_PLAN`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py -q`

## 2. Implement waits for the merge of a workflow plan (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/phases/publish.py`. Changes: `src/devops_cli/roadmap/phases/publish.py`, `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/roadmap/steps/fix_conflict_phases.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/implement/test_roadmap_implement_selection.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`, `tests/roadmap/phases/test_roadmap_phase_publish.py`.

- [x] 2.1 Write the failing tests: an open plan that names `.github/workflows/example.yml` is left out with the merge-first reason, a merged plan lets `publish` write the file with `workflows: write`, and a plan that is only on its branch gives `()`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_selection.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/phases/test_roadmap_phase_publish.py -q`
- [x] 2.2 `workflow_paths` and `plan_workflows` replace `merged_workflows`, and `_plan_reason` gives the merge-first reason.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement tests/roadmap/phases tests/roadmap/steps tests/github/test_github_app_identity.py -q`

## 3. A workflow plan takes the G1 path inside the effort pass (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/due.py`, `src/devops_cli/roadmap/watch_row.py`. Changes: `src/devops_cli/roadmap/due.py`, `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/test_due_jobs.py`, `tests/roadmap/test_roadmap_watch_row.py`.

- [x] 3.1 Write the failing tests: `due_jobs` names no `implement` for a Staged effort item whose plan names a workflow file, and the watch row marks its green plan draft ready.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_due_jobs.py tests/roadmap/test_roadmap_watch_row.py -q`
- [x] 3.2 Add `DueSubject.plan_names_workflow`, the G1 route of `_staged_jobs`, and the read of the watch row.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_due_jobs.py tests/roadmap/test_roadmap_watch_row.py -q`

## 4. Documents

- [x] 4.1 `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/implement.md` say that a plan that names a workflow file waits for G1 inside the effort pass too, and that implement leaves it out until the merge.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent after the release: when the release with the fix runs in the Service and the runner image for 7 d, run live checks 1 and 2 of #9265 for each repository of `service.repos`, with `<since>` set to the time of the rollout. Expect 0 for check 1. For check 2, expect 0, or a comment with ``Failure class: `plan_defect` `` whose plan was on the default branch. Post the results in one comment on #9265.
- Pending an agent after the release: for the next Staged item whose plan names a workflow file, confirm that no implement Job starts on its draft plan pull request and that the watch row marks the plan ready. Post the item and the time of the ready mark in one comment on #9265.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
