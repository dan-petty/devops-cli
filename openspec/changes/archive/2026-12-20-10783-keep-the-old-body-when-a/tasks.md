# Tasks

## 1. Keep the old body in a marked section

Kind: behavior. Reads: `src/devops_cli/roadmap/task_publish.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `tests/roadmap/test_roadmap_task_publish.py`, `tests/roadmap/test_roadmap_body_hash.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/roadmap/task_publish.py`, `tests/roadmap/test_roadmap_task_publish.py`, `tests/roadmap/test_roadmap_body_hash.py`.

- [x] 1.1 Replace `test_update_issue_writes_the_body_of_another_issue` (`tests/roadmap/test_roadmap_task_publish.py:143-150`) with tests of the new behavior: an issue with body `"Old."` and an action with body `"New."` keeps `"Old."` before the start marker and holds `"New."` between the markers; the same action applied two times gives one marker pair and the same body; an action with different text replaces only the text between the markers and keeps `"Old."` and the text outside the markers; an issue with no body holds only the marked section. Import the two marker constants from `devops_cli.config.constants` and assert with `store.read_issue_body(other)`. On the base the tests fail because the body is `"New."`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_task_publish.py` (the new tests fail before 1.3 and pass after)
- [x] 1.2 Add a test in `tests/roadmap/test_roadmap_body_hash.py` that the task update start and end markers bound a block through `job_block_bounds(body, CONST_ROADMAP_TASK_UPDATE_START_MARKER, CONST_ROADMAP_TASK_UPDATE_END_MARKER)`, and that a marker quoted in a fenced code block is not a bound (`block_marker_spans` returns no span for it). On the base the import of the marker constants fails until 1.3.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_body_hash.py`
- [x] 1.3 Add `CONST_ROADMAP_TASK_UPDATE_START_MARKER` (`<!-- devops-roadmap-task-update:start -->`) and `CONST_ROADMAP_TASK_UPDATE_END_MARKER` (`<!-- devops-roadmap-task-update:end -->`) in `src/devops_cli/config/constants.py` beside `CONST_ROADMAP_TASK_COMMENT_MARKER` (`:4848`). Add the pair to `_JOB_BLOCKS` in `src/devops_cli/roadmap/body_hash.py:62-65` and import the two constants there. In `src/devops_cli/roadmap/task_publish.py`, add `_with_update_section(body, text)` that calls `close_blocks_before_markers`, uses `job_block_bounds` with the task update markers to replace an existing section in place, and appends `close_open_block(body.rstrip())`, a blank line and the block when no pair exists; the block is the start marker, the action text on its own line and the end marker. In `_run_action` (`:130-132`), replace `store.write_issue_body(action.number, redact_text(action.body))` with `store.write_issue_body(action.number, _with_update_section(target.body, redact_text(action.body)))`. Keep the skip for a missing issue or a pull request.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_task_publish.py tests/roadmap/test_roadmap_body_hash.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/task_publish.py src/devops_cli/roadmap/body_hash.py`
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py src/devops_cli/roadmap/body_hash.py src/devops_cli/roadmap/task_publish.py tests/roadmap/test_roadmap_task_publish.py tests/roadmap/test_roadmap_body_hash.py`

## 2. State the new behavior of update_issue in the document and the prompt

Kind: documents. Reads: `docs/roadmap/task.md`, `src/devops_cli/ai/tasks/roadmap_task.md`. Changes: `docs/roadmap/task.md`, `src/devops_cli/ai/tasks/roadmap_task.md`.

- [x] 2.1 In `docs/roadmap/task.md:11`, replace "An `update_issue` writes the body of an open issue of the repository; a number that is no issue is skipped with a warning." with "An `update_issue` writes its text in a marked section at the end of an open issue of the repository and keeps the old body. A rerun replaces the text between the markers in place and adds no second section; a number that is no issue is skipped with a warning." Write the prose in ASD-STE100 and keep the rest of the line.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 In `src/devops_cli/ai/tasks/roadmap_task.md:15`, replace "the new body of another item." with "the text for a marked section that the publish step adds to another item." Keep the other prompt lines unchanged.
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: none. Changes: none.

- [x] 3.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_task_publish.py tests/roadmap/test_roadmap_body_hash.py tests/roadmap/test_roadmap_task_agent.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10783-keep-the-old-body-when-a --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10783-keep-the-old-body-when-a` after every task is ticked and the checks pass.
- Pending an agent: post in one comment on #10783 the result of `uv run pytest -n 4 tests/roadmap/test_roadmap_task_publish.py tests/roadmap/test_roadmap_body_hash.py` after the merge, stating that the tests pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
