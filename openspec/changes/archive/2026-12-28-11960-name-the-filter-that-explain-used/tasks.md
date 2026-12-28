# Tasks

## 1. Print the filter entries and their origin in the report

Kind: behavior. Reads: `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/commands/roadmap_items.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_roadmap_explain_command.py`. Changes: `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_roadmap_explain_command.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/commands/roadmap_items.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 1.1 Write the failing tests first. In `tests/roadmap/test_roadmap_explain.py` add a test that calls `_explain(job_world, number)` with the settings `roadmap.stage.filter` `status=ready` and `roadmap.implement.filter` `status=ready, status=planned` and asserts that `render_explanation(explained).splitlines()` holds `Filters (process settings): stage status=ready; implement status=planned, status=ready.`, and that the effort line is still the second-to-last line. Add a test that `StageFilter.entries()` gives `("status=ready", "type=bug")` for `parse_filters(("status=ready", "type=bug"))` and `("status=planned", "status=ready")` for `parse_filters(("status=ready", "status=planned"))`. Add a test that a closed issue and a number that is no item give the entries and the origin of the filters that the command took. Add a test of `explain_item(..., filters_from_option=True)` that gives the origin `--filter`. In `tests/roadmap/test_roadmap_explain_command.py` add a test that runs `_explain(cli, job_world, number, "--filter", "status=ready", "--filter", "type=bug")` for a Ready item seeded with the label `type/chore` and the priority `P2-Medium`, and asserts that the output holds the line `Filters (--filter): stage status=ready, type=bug; implement status=ready, type=bug.` and the line `Stage job: no. The filter takes type bug. The item has type chore.`. On the base, the tests of the line fail because the report prints no filter.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py tests/roadmap/test_roadmap_explain_command.py` (fails before 1.2, passes after)
- [x] 1.2 Add `StageFilter.entries()` to `src/devops_cli/roadmap/stage/stage.py` as design D2 gives it. Add `explain_filters_line`, `explain_filter_origin_process` and `explain_filter_origin_option` to `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py` as design D1 gives them. Add `stage_filter`, `implement_filter` and `filters_from_option` to `Explanation` in `src/devops_cli/roadmap/explain.py` with the defaults of design D3, fill them in `explain_item` from `stage_filters.entries()`, `implement_filters.entries()` and the new keyword parameter `filters_from_option: bool = False`, and print the line in `render_explanation` right after the `Due jobs` line as design D1 and D4 give it. Pass `filters_from_option=bool(filters)` from `explain_cmd` in `src/devops_cli/commands/roadmap_items.py`. Change no filter, parser, limit or verdict.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py tests/roadmap/test_roadmap_explain_command.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/test_roadmap_stage_retry.py tests/roadmap/refine/test_roadmap_refine_wait_until.py`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/explain.py src/devops_cli/roadmap/stage/stage.py src/devops_cli/commands/roadmap_items.py src/devops_cli/lang/en/messages.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/explain.py src/devops_cli/roadmap/stage/stage.py src/devops_cli/commands/roadmap_items.py`

## 2. State the origin of the filter in the command help

Kind: documents. Reads: `src/devops_cli/lang/en/help.py`, `docs/CLI_REFERENCE.md`. Changes: `src/devops_cli/lang/en/help.py`, `docs/CLI_REFERENCE.md`.

- [x] 2.1 Change the sentences of `HELP.roadmap.explain` and `HELP.roadmap.explain_filter` in `src/devops_cli/lang/en/help.py` to the texts of design D5, so the help no longer says that the command uses the filter of the Service and names `--filter` and the `Filters` line. Write the sentences in ASD-STE100. Run `uv run devops docs generate` and commit the new `docs/CLI_REFERENCE.md`.
  - Verification: `$ ! git grep -n "the filter and the limit that the Service uses" src/devops_cli/lang/en/help.py docs/CLI_REFERENCE.md`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. State the origin of the filter in the workflow document

Kind: documents. Reads: `docs/ROADMAP_WORKFLOW.md`, `src/devops_cli/roadmap/explain.py`. Changes: `docs/ROADMAP_WORKFLOW.md`.

- [x] 3.1 Add the sentences of design D6 to the bullet of `devops roadmap explain` in `docs/ROADMAP_WORKFLOW.md`: the command uses the filter settings of the process that runs it, the `Filters` line names the entries and their origin, and `--filter` checks an item against the filter of the Service. Write the prose in ASD-STE100 and keep the inline code spans to a real command and a real file.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n "uses the filter of the Service" docs/ROADMAP_WORKFLOW.md`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/11960-name-the-filter-that-explain-used/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the checks of the repository over the tree.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py tests/roadmap/test_roadmap_explain_command.py`
  - Verification: `$ uv run devops docs check && uv run pre-commit run openspec-validate --all-files`
- [x] 4.2 Run the lint target of the repository.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11960-name-the-filter-that-explain-used` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run devops roadmap explain 5332 --repo dan-petty/devops-cli` and post its `Filters` line and its `Stage job` line in one comment on #11960. The `Filters` line should name `status=ready` with the origin `process settings`, and the report should no longer give a stage verdict with no filter named.
- Pending an agent: after the merge, run `uv run pre-commit run rumdl-check --all-files && uv run devops docs check` on the merged tree and post the exit status in the same comment on #11960.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
