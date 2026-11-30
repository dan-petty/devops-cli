# Tasks

## 1. Rename the issue folder index to folders_by_issue

Kind: other. Reads: `src/devops_cli/roadmap/planned.py`, `tests/roadmap/test_roadmap_planned.py`, `tests/core/test_roadmap_implement_planned_run.py`, `tests/roadmap/implement/test_roadmap_implement_project_steps.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/roadmap/stage/test_roadmap_stage_job_entry.py`, `tests/roadmap/stage/test_roadmap_stage_planned.py`, `tests/roadmap/stage/test_roadmap_stage_queue.py`, `tests/roadmap/stage/test_roadmap_stage_retry.py`, `tests/roadmap/stage/test_roadmap_stage_retry_after.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py`, `tests/roadmap/stage/test_roadmap_stage_title.py`, `tests/roadmap/stores/test_roadmap_item_tracker.py`, `tests/roadmap/stores/test_roadmap_store_tool_issues.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_roadmap_other_rows_item_left.py`, `tests/roadmap/test_roadmap_rows_issue_answer.py`, `tests/roadmap/test_roadmap_status_sync.py`, `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_trust.py`, `tests/telemetry/test_roadmap_stage_steps.py`. Changes: `src/devops_cli/roadmap/planned.py`.

- [x] 1.1 Rename `_folders` to `folders_by_issue` in `src/devops_cli/roadmap/planned.py`. Update its two uses in `planned_changes_at`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_planned.py` passes

## 2. Add the delivered-issue cue scanner

Kind: behavior. Reads: `src/devops_cli/roadmap/planned.py`, `src/devops_cli/docs/inventory.py`, `src/devops_cli/docs/adr_records.py`, `src/devops_cli/roadmap/adr.py`, `src/devops_cli/config/constants.py`, `tests/docs/test_docs_path_collector.py`, `tests/docs/test_docs.py`. Changes: `src/devops_cli/docs/stale_issue.py` (new), `tests/docs/test_docs_stale_issue.py` (new).
Adds: `STALE_ISSUE_PENDING_CUES`, `check_stale_issue_cues`

- [ ] 2.1 `test_change_folder_and_pending_cue_fails` in `tests/docs/test_docs_stale_issue.py` fails first: `check_stale_issue_cues` returns `docs/TESTING.md:1` when the canned added path is `openspec/changes/2162-mutation-runs-decide-which-of-the/proposal.md` and the small tree holds `docs/TESTING.md` with `Not yet (#2162)`. `test_archived_change_folder_counts` gives the canned path `openspec/changes/archive/2026-10-23-1847-openspec-change-folders/proposal.md` and the line `tracked in #1847`. `test_record_and_superseded_adr_are_skipped` gives the record `openspec/changes/archive/2026-10-23-1847-openspec-change-folders/tasks.md` and `docs/adr/0002-roadmap-jobs-act-as-a-machine-account.md` with the status `superseded`, and expects no finding
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` fails on the base
- [ ] 2.2 Write `tests/docs/test_docs_stale_issue.py` first, with a small tree under `tmp_path`, as `tests/docs/test_docs_path_collector.py` does. Add `src/devops_cli/docs/stale_issue.py`. `STALE_ISSUE_PENDING_CUES` holds the 7 cues of the issue as case-insensitive whole-word patterns, and the three cues that name the issue hold its number as a placeholder. `check_stale_issue_cues(root_dir, added_paths)` reads the issue numbers with `folders_by_issue` and the two folder patterns of `src/devops_cli/config/constants.py`, scans `hand_written_documents`, the generated class of `documents_of_class` and the ADRs in force from `read_record_texts` with `adr_of` and `in_force`, and returns one `<path>:<line>` finding for each line that holds a delivered number and a cue. An empty set of delivered numbers returns no finding and reads no document
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` passes

## 3. Add the git diff collector for added change folders

Kind: behavior. Reads: `src/devops_cli/docs/stale_issue.py`, `src/devops_cli/core/process.py`, `src/devops_cli/exceptions/git.py`, `tests/support/fakes/process.py`, `tests/docs/test_docs.py`. Changes: `src/devops_cli/docs/stale_issue.py`, `tests/docs/test_docs_stale_issue.py`.
Adds: `added_change_folder_paths`

- [ ] 3.1 `test_no_request_to_github` in `tests/docs/test_docs_stale_issue.py` fails first: `added_change_folder_paths` is missing. The test gives `added_change_folder_paths` a `process_fake` and asserts one git diff call. Add `test_git_diff_failure_raises_git_operation_error` to prove the error path
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` fails on the base
- [ ] 3.2 Add `added_change_folder_paths(root)` to `src/devops_cli/docs/stale_issue.py`. It runs one `git diff --name-only --diff-filter=AR origin/main...HEAD -- openspec/changes` through `run_subprocess` with `local_read=True`. It raises `GitOperationError` with the reason of git when the command fails. Add the tests to `tests/docs/test_docs_stale_issue.py`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` passes

## 4. Prove the cue list on the census cue lines

Kind: other. Reads: `docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md`, `docs/adr/0011-releases-come-from-trunk-towncrier-uv-and-semver-tags-instead-of-a-bespoke-cut.md`, `src/devops_cli/docs/stale_issue.py`. Changes: `tests/docs/test_docs_stale_issue.py`.

- [ ] 4.1 Add `test_cue_list_reports_the_census_lines_and_no_prose` to `tests/docs/test_docs_stale_issue.py`. Take the cue lines of `docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md` and `docs/adr/0011-releases-come-from-trunk-towncrier-uv-and-semver-tags-instead-of-a-bespoke-cut.md` as literals: `once #1562 is reverted` and `until #1721 and #1723 scoped them`. The small tree holds one document with those lines, with the census token `Not yet (#2174)`, with prose lines that hold `open`, `until` or `Not yet` and no delivered number, and with the line `Not yet (#9999)`. The test gives `check_stale_issue_cues` the delivered numbers 1562, 1721, 1723 and 2174, and asserts the exact list of findings, so a cue that matches prose or another number fails the step
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` passes

## 5. Run the cue check in the docs row

Kind: behavior. Reads: `src/devops_cli/docs/generator.py`, `src/devops_cli/docs/stale_issue.py`, `src/devops_cli/commands/docs.py`, `tests/docs/test_docs.py`, `tests/docs/test_docs_path_collector.py`, `tests/docs/test_docs_knowledge_base_argv.py`, `tests/docs/test_docs_source_argv_collector.py`, `tests/ai/agents/test_pydantic_ai_exceptions.py`, `tests/ai/mcp/test_mcp_tool_registry.py`, `tests/ai/test_project_digest.py`, `tests/commands/test_all_commands_help_dryrun.py`, `tests/commands/test_cli_format_adoption.py`, `tests/docs/test_docs_adr_records.py`, `tests/docs/test_docs_inventory.py`, `tests/docs/test_docs_synced_blocks.py`, `tests/docs/test_exceptions.py`. Changes: `src/devops_cli/docs/generator.py`, `tests/docs/test_docs_stale_issue.py`, `tests/docs/test_docs.py`, `tests/docs/test_docs_knowledge_base_argv.py`, `tests/docs/test_docs_source_argv_collector.py`.

- [ ] 5.1 `test_check_docs_reports_the_stale_issue_cue` in `tests/docs/test_docs_stale_issue.py` fails first: `check_docs` in `src/devops_cli/docs/generator.py` returns an error that holds `docs/TESTING.md:1` when the process fake answers the git diff with `openspec/changes/2162-mutation-runs-decide-which-of-the/proposal.md` and the small tree holds `Not yet (#2162)`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` fails on the base
- [ ] 5.2 Call `added_change_folder_paths` and `check_stale_issue_cues` inside the `should_check_paths` branch of `check_docs` in `src/devops_cli/docs/generator.py`, and extend `errors` with the findings. Pass `check_paths=False` in the three tests that turn the path checks on but check only argv or introspection: `tests/docs/test_docs_knowledge_base_argv.py`, `tests/docs/test_docs_source_argv_collector.py` and `tests/docs/test_docs.py`, because each would otherwise run the rule's git diff and two of them assert the exact error list. Leave `tests/docs/test_docs_path_collector.py` as it is, because its process fake answers the diff with no added path
  - Verification: `$ uv run devops ci test tests/docs/test_docs_stale_issue.py` passes

## 6. Document the pending cue rule

Kind: other. Reads: `CONTRIBUTING.md`, `docs/TESTING.md`, `src/devops_cli/docs/stale_issue.py`. Changes: `CONTRIBUTING.md`, `docs/TESTING.md`.

- [ ] 6.1 Add one bullet to the pull request life cycle list of `CONTRIBUTING.md`: a pull request drops the pending cue of each issue that it delivers, and `devops docs check` fails on the line that keeps it. Add the delivered-issue cue check to the sentence of `docs/TESTING.md` that lists the rows of `devops ci`. Write no delivered issue number next to a pending cue in either document
  - Verification: `$ uv run devops ci --check --only docs` passes
- [ ] 6.2 Edit `CONTRIBUTING.md` and `docs/TESTING.md`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 2: A fixture branch that adds `openspec/changes/<n>-slug` and a document line "Not yet (#<n>)" fails with file:line.
- Group 2: The same line with another issue number passes.
- Group 3: The rule sends 0 GitHub requests.
- Group 4: The cue list gives 0 false positives on `main`.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
