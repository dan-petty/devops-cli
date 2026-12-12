# Tasks

## 1. Copier error detail

- [ ] 1.1 Add failing tests in `tests/github/onboard/test_onboard_baseline.py` for `_render` with 3 cases. Case 1 gives a failed run in the plumbum form: a `Command line: | git remote update --prune` line, a `Stderr: | error: ...` line and a last `| * [new ref] ...` line. Keep the error line and the git command line together not longer than `CONST_MAX_ERROR_DETAIL_LENGTH`. Assert that the error message holds the full error line and the full git command, holds no `| ` indent and no ref line. Case 2 gives the same form with an error line shorter than `CONST_MAX_ERROR_DETAIL_LENGTH` and a git command line that makes the joined text longer. Assert that the detail after the `(exit N): ` prefix of the message is exactly `CONST_MAX_ERROR_DETAIL_LENGTH` characters long, holds the error line and lacks the end of the command line (the constant bounds the detail only, not the fixed prefix). Case 3 has no error, fatal or command line and asserts the last line.
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_baseline.py -q`
- [ ] 1.2 Add the `output` attribute to `BaselineUnreadableError`, add the pure line selector beside `_render`, use it in `_render` to build the cut masked detail and the full masked `output`, and change the comment on the last-line rule to agree with the code.
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_baseline.py -q`

## 2. Copier output log

- [ ] 2.1 Add a failing test in `tests/github/onboard/test_onboard_baseline.py` that runs `onboard_repository` with a failed render, captures the log records with `caplog`, and asserts exactly one WARNING record from `devops_cli.github.onboard.run` with the full masked output.
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_baseline.py -q`
- [ ] 2.2 Add `import logging` and the module logger to `src/devops_cli/github/onboard/run.py`, log `exc.output` once at WARNING with `exc_info=True` in `read_baseline`, and keep `_render` free of logging.
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_baseline.py -q`

## 3. Explain reason and messages

- [ ] 3.1 Add failing tests in `tests/roadmap/test_roadmap_explain.py` for an open issue with a Priority label whose body starts with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, and for an open issue with a Priority label whose author is in `roadmap.skip_authors`. Assert each job verdict, the title on the onboarding issue, and the onboarding close text. Change the missing-issue case at `tests/roadmap/test_roadmap_explain.py:347` (issue 999) from `item_left_not_item` to `item_left_missing`.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_explain.py -q`
- [ ] 3.2 Add `no_item_reason` beside `roadmap_issues` in `src/devops_cli/roadmap/stores/store.py`, add the four messages to `src/devops_cli/lang/en/messages.py`, remove `item_left_not_item`, and use the reason function in `explain_item` with the issue title.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_explain.py -q`
  - Verification: `$ ! git grep -n "item_left_not_item" src/devops_cli`
- [ ] 3.3 Update the docstrings of `RoadmapStore.item`, `GitHubStore.item` and `Explanation` to name the onboarding reason and the skipped-author reason.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_explain.py -q`

## 4. Stage selection reason

- [ ] 4.1 Add a failing test in `tests/roadmap/stage/test_roadmap_stage_selection.py` that selects an onboarding issue by number and asserts the onboarding reason, and a test for an issue whose author is in `roadmap.skip_authors`. Change the assertion at `tests/roadmap/stage/test_roadmap_stage_selection.py:692` (missing issue 99) from `item_left_not_item` to `item_left_missing`.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_selection.py -q`
- [ ] 4.2 Use `no_item_reason` with `store.issue(number)` in `_named_item` of `src/devops_cli/roadmap/stage/stage.py`.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_selection.py -q`

## 5. Implement selection and re-read reasons

- [ ] 5.1 Add a failing test in `tests/roadmap/implement/test_roadmap_implement_selection.py` that plans an onboarding issue by number and asserts the onboarding reason, a test for an issue whose author is in `roadmap.skip_authors`, and a re-read test in `tests/roadmap/implement/test_roadmap_implement_phases.py`. Change the assertion at `tests/roadmap/implement/test_roadmap_implement_selection.py:764` (missing issue 99) from `item_left_not_item` to `item_left_missing`.
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_selection.py tests/roadmap/implement/test_roadmap_implement_phases.py -q`
- [ ] 5.2 Use `no_item_reason` with `store.issue(...)` in `_named` of `src/devops_cli/roadmap/implement/implement.py`, in `RunReport.fresh` of `src/devops_cli/roadmap/implement/implement_report.py`, and in `_fresh` of `src/devops_cli/roadmap/implement/implement_phases.py`.
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_selection.py tests/roadmap/implement/test_roadmap_implement_phases.py -q`

## 6. Documentation

- [ ] 6.1 Regenerate the command documentation after the message change and commit any changed page.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 7. Integration checks

- [ ] 7.1 Run the four focused test files and the repository lint target.
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_baseline.py tests/roadmap/test_roadmap_explain.py tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py -q`
  - Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest tests/github/onboard/test_onboard_baseline.py tests/roadmap/test_roadmap_explain.py tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py -q` on the merged default branch and post one comment on the item with the pass count and the exit status.
- Archive the change after the project's review requirements are satisfied.
- Verify the archived result.
