# Tasks

## 1. Finding-issue writer keeps the job blocks

Kind: behavior. Reads: `src/devops_cli/roadmap/finding_issues.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/github/onboard/service_onboard.py`, `tests/roadmap/test_finding_issues.py`, `tests/roadmap/test_roadmap_body_hash.py`. Changes: `tests/roadmap/test_roadmap_body_hash.py`, `tests/roadmap/test_finding_issues.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/roadmap/finding_issues.py`.

- [x] 1.1 Write the failing tests first. In `tests/roadmap/test_roadmap_body_hash.py`, add tests for the new `replace_marked_text` helper: a body with a marker pair and job blocks after it keeps the job blocks when the marked text changes; a body with job blocks and no pair keeps the blocks from the first job block marker; a body with no pair and no job block is replaced in full. In `tests/roadmap/test_finding_issues.py`, update `test_changed_findings_edit_open_issue_body_once`, `test_clean_runs_increment_miss_then_close_with_commit_comment` and `test_not_planned_issue_stays_closed_and_updates_only_on_hash_change` to request the `roadmap_store` fixture, seed the issue with `seed_issue` and use the returned number in `_issue_hit`, and assert the store write instead of the client `PATCH` body. Add tests: (a) a changed finding on an issue that holds a record block with a verdict, a refine section and an alternatives block leaves all three in place and records one `write_issue_body`; (b) the new finding body puts the finding text and the hidden finding marker between the finding start and end markers, with the job blocks after the end marker; (c) a clean run whose search hit has no alternatives block and whose current issue body has one changes only `misses=0` to `misses=1` and keeps the block; (d) the fake GitHub client records no `update_issue_body` call for a finding edit. On this base, the helper tests and the changed assertions fail because the helper and constants do not exist and the writer still calls `update_issue_body`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_body_hash.py tests/roadmap/test_finding_issues.py` (fails before 1.2, passes after)
- [x] 1.2 Implement decisions D1, D2 and D3. Add the four text markers to `src/devops_cli/config/constants.py`. Add `replace_marked_text` to `src/devops_cli/roadmap/body_hash.py` with the marker-pair replacement and the first-job-block fallback. Wrap `render_finding_body` in the finding markers and close an open block before the end marker. Extend `PlannedBodyEdit` with `key_hash` and `own_text`; make `_plan_present_groups` render the marked finding text and apply `replace_marked_text` to `hit.body`, and make `_plan_missing_groups` keep its planned miss body. In `reconcile_finding_issues`, resolve `body_store = store or get_roadmap_store(repo)` only when `plan.edits` is non-empty; read `read_issue_body(edit.number)`, build the new body from the live body (`replace_marked_text` for `findings_changed`, `_rewrite_marker_misses` for `clean_run_miss`), and call `body_store.write_issue_body`. Remove the `gh_client.update_issue_body` call. Do not change `plan_finding_issues`, `dry_run_finding_issues`, the search request or the close path.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_body_hash.py tests/roadmap/test_finding_issues.py`
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py src/devops_cli/roadmap/body_hash.py src/devops_cli/roadmap/finding_issues.py tests/roadmap/test_roadmap_body_hash.py tests/roadmap/test_finding_issues.py`
  - Verification: `$ uv run mypy src/devops_cli/config/constants.py src/devops_cli/roadmap/body_hash.py src/devops_cli/roadmap/finding_issues.py`

## 2. Grade-check writer keeps the job blocks

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/grade_check.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `tests/roadmap/steps/test_roadmap_step_grade_check.py`. Changes: `tests/roadmap/steps/test_roadmap_step_grade_check.py`, `src/devops_cli/roadmap/steps/grade_check.py`.

- [x] 2.1 Write the failing tests first in `tests/roadmap/steps/test_roadmap_step_grade_check.py`. Update `test_grade_check_lifecycle_create_idempotent_edit_close_and_triggers` to request the `roadmap_store` fixture, seed the open issue with `seed_issue` and use its returned number in the search hit and PATCH route, and assert the store receives the edit instead of a client body `PATCH`. Add a test that an open grade-check issue holding a record block, a refine section and an alternatives block keeps all three after a confirmed edit, records one `write_issue_body`, and gets the grade text between the grade-check start and end markers with the job blocks after the end marker; assert the fake GitHub client records no `update_issue_body` call for the edit. On this base, the new assertions fail because the writer still calls `update_issue_body` and the marker constants do not exist.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_grade_check.py` (fails before 2.2, passes after)
- [x] 2.2 Implement decisions D1 and D4. Wrap `_render_body` in the grade-check text markers, with `close_open_block` before the end marker. Extend `PlannedGradeEdit` with `own_text`; make `_plan_existing_issue` render the marked grade text and apply `replace_marked_text` to `hit.body`. Add optional `store: RoadmapStore | None = None` to `_apply_grade_actions` and `run_grade_check`; when there are edits, resolve `body_store = store or get_roadmap_store(repo)`, read `read_issue_body(e.number)`, apply `replace_marked_text` with the grade-check markers and `e.own_text`, and call `body_store.write_issue_body`. Remove the `gh_client.update_issue_body` call. Pass `store` to `_file_via_intake` and leave the comment and close calls unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_grade_check.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/steps/grade_check.py tests/roadmap/steps/test_roadmap_step_grade_check.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/steps/grade_check.py`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/11975-keep-the-job-blocks-when-a/proposal.md`. Changes: none.

- [x] 3.1 Run the targeted tests and static checks together.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_body_hash.py tests/roadmap/test_finding_issues.py tests/roadmap/steps/test_roadmap_step_grade_check.py`
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py src/devops_cli/roadmap/body_hash.py src/devops_cli/roadmap/finding_issues.py src/devops_cli/roadmap/steps/grade_check.py tests/roadmap/test_roadmap_body_hash.py tests/roadmap/test_finding_issues.py tests/roadmap/steps/test_roadmap_step_grade_check.py`
  - Verification: `$ uv run mypy src/devops_cli/config/constants.py src/devops_cli/roadmap/body_hash.py src/devops_cli/roadmap/finding_issues.py src/devops_cli/roadmap/steps/grade_check.py`
- [x] 3.2 Prove the change folder and the documents are valid. Both commands pass on this base too.
  - Verification (regression guard): `$ uv run devops openspec validate 11975-keep-the-job-blocks-when-a --strict && uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11975-keep-the-job-blocks-when-a` after every task is ticked and the checks pass.
- Pending an agent: after the merge of the release that holds this change, run `uv run pytest -n 4 tests/roadmap/test_finding_issues.py tests/roadmap/steps/test_roadmap_step_grade_check.py` and post in one comment on #11975 that every test passes with the passed count.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
