# Tasks

## 1. Add the verification class and its action

Kind: behavior. Reads: `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/stop_clear.py`, `tests/roadmap/test_roadmap_failure.py`, `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_faults.py`, `docs/ROADMAP_WORKFLOW.md`. Changes: `src/devops_cli/roadmap/failure.py`, `tests/roadmap/test_roadmap_failure.py`, `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_faults.py`, `docs/ROADMAP_WORKFLOW.md`.
Adds: `VERIFICATION`

- [ ] 1.1 In `tests/roadmap/test_roadmap_failure.py`, update the class list test to expect `verification`, update the default action test to expect `verification` with `wait` (it also asserts `form_check` is `retry`), and add the new class to `TYPED_BY_SITE`, because the classifier never returns it. In `tests/roadmap/test_roadmap_stop_clear.py`, write `test_a_new_digest_does_not_clear_a_stop_for_a_verification_failure`, which blocks an item with the value `verification`, runs the clear with a new digest, and asserts no clear and the status Blocked, as the test for `tests_lost` does. In `tests/roadmap/test_roadmap_faults.py`, add the new class to the set that `test_every_failure_class_has_a_fault_case` removes
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_failure.py tests/roadmap/test_roadmap_stop_clear.py tests/roadmap/test_roadmap_faults.py` fails on the base
- [ ] 1.2 In `src/devops_cli/roadmap/failure.py`, add `VERIFICATION = "verification"` to `FailureClass`, map it to `FailureAction.WAIT` in `ACTION_BY_CLASS`, and extend the rule of the module docstring that says anything else is `ci_infra`: a spent verification command with exit status 1, no program class and no named cause is `verification`, and the step passes that class itself. Do not change `classify_failure`. In `tests/roadmap/test_roadmap_faults.py`, say in the docstring of the set that the step test drives the class. In `docs/ROADMAP_WORKFLOW.md`, add the row for `verification` with the action `wait` to the class table
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_failure.py tests/roadmap/test_roadmap_stop_clear.py tests/roadmap/test_roadmap_faults.py` passes
- [ ] 1.3 Edit `docs/ROADMAP_WORKFLOW.md` to add the class `verification` with the action `wait` to the table of the failure classes and to state what the class means
  - Verification: `$ uv run devops ci docs` passes

## 2. Add the helper that picks the verification class

Kind: behavior. Reads: `src/devops_cli/roadmap/verification_command.py`, `src/devops_cli/roadmap/failure.py`, `tests/roadmap/implement/test_roadmap_implement_verification_class.py`, `tests/invariants/test_change_folders.py`, `tests/roadmap/implement/test_roadmap_implement_negative_search.py`, `tests/roadmap/implement/test_roadmap_implement_step.py`, `tests/roadmap/implement/test_roadmap_implement_verification_reason.py`, `tests/roadmap/stage/test_roadmap_stage_task_verification.py`, `tests/roadmap/test_roadmap_plan_rewrite.py`, `tests/roadmap/test_roadmap_step_files.py`. Changes: `src/devops_cli/roadmap/verification_command.py`, `tests/roadmap/implement/test_roadmap_implement_verification_class.py`.
Adds: `verification_failure_class`

- [ ] 2.1 In `tests/roadmap/implement/test_roadmap_implement_verification_class.py`, write failing tests: `verification_failure_class` gives the class `verification` for `uv run devops docs check` with exit status 1 and no cause; gives `FailureClass.OOM` for the same argv with exit status 137; gives the class `verification` for a `! git grep` argv; keeps `FailureClass.TEST`, `FailureClass.TYPES` and `FailureClass.LINT` for the six known commands even when the text names a cause; and `ACTION_BY_CLASS` for the new class is not `FailureAction.RETRY`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_verification_class.py` fails on the base
- [ ] 2.2 In `src/devops_cli/roadmap/verification_command.py`, add `verification_failure_class(argv, evidence)`. It returns `verification_class(argv)` when that is not None. Else it returns `classify_failure(evidence)` when that class is not `FailureClass.CI_INFRA`. Else it returns the class `verification` of group 1. Import `classify_failure` and `FailureEvidence` from `devops_cli.roadmap.failure`. Keep `verification_class` as it is and update its docstring to point to the new helper
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_verification_class.py` passes

## 3. Give a spent verification stop the new class

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_step.py`, `tests/roadmap/implement/test_roadmap_implement_step_failure_class.py`. Changes: `src/devops_cli/roadmap/implement/implement_step.py`, `tests/roadmap/implement/test_roadmap_implement_step_failure_class.py`.

- [ ] 3.1 In `tests/roadmap/implement/test_roadmap_implement_step_failure_class.py`, write failing tests on the step: a group whose verification command is `uv run devops docs check` and exits 1 with no cause in its output stops with the class `verification`, and `ACTION_BY_CLASS` for it is not `FailureAction.RETRY`; the same command that exits 1 with the output line `MemoryError` stops with `FailureClass.OOM`; the same command that exits 137, or exits 2 with no output, gives an outcome whose `failure_class` is None, and `classify_failure(FailureEvidence(text=outcome.reason))`, which the stop of the job reads for such an outcome, gives `FailureClass.OOM` for 137 and `FailureClass.CI_INFRA` for 2; a negative search `! git grep secret -- src/` that finds a match stops with the class `verification`; and `uv run pytest` still stops with `FailureClass.TEST`. Use the process seam of `run_subprocess`, with no network
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_step_failure_class.py tests/roadmap/test_roadmap_faults.py` fails on the base
- [ ] 3.2 In `src/devops_cli/roadmap/implement/implement_step.py`, import `verification_failure_class` and drop `verification_class` from the import when it is unused. In `_early_failure`, in the branch that holds `stops[0].status == 1 and not stops[0].negative`, set `klass=verification_failure_class(stops[0].argv, FailureEvidence(text=early, exit_status=stops[0].status))` in the `_Failure` that keeps `verification=True`. Before the final `return _Failure(early)`, add one case: when `stops` holds a stop that is a negative search with exit status 0 (a match), return `_Failure(early, klass=FailureClass.VERIFICATION)`. Every other stop, such as an exit status 2 or a format failure, keeps `_Failure(early)` and so its present class. Keep the out-of-scope test branch and the repair turn rules as they are
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_step_failure_class.py tests/roadmap/test_roadmap_faults.py` passes

## Criteria

- Group 3: A test: a step that stops for a verification command with no program class, exit status 1 and no cause in its text gets a class whose action is not `retry`.
- Group 1: A test: the rule `digest` does not clear that stop on a new runner image.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
