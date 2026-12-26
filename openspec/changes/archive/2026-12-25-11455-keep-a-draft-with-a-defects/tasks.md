# Tasks

## 1. Behavior: review record defects rule and draft readiness

Kind: behavior. Reads: `src/devops_cli/github/review_records.py`, `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/roadmap/implement/implement_pull.py`, `tests/github/test_review_records.py`, `tests/roadmap/test_roadmap_draft_readiness.py`. Changes: `src/devops_cli/github/review_records.py`, `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/roadmap/implement/implement_pull.py`, `src/devops_cli/lang/en/messages.py`, `tests/github/test_review_records.py`, `tests/roadmap/test_roadmap_draft_readiness.py`.

- [x] 1.1 Write the failing tests of the shared rule and of `draft_readiness` in `tests/github/test_review_records.py` and `tests/roadmap/test_roadmap_draft_readiness.py`. Test `open_defect_lenses` with a current-head `defects` record, a stale or older-head record, a later `clean` record of the same lens, a clean record of another lens, equal last-write times for `defects` and `clean`, and no records. In `tests/roadmap/test_roadmap_draft_readiness.py` build an implement `Draft` with `review_records` from `ReviewRecordsSummary` or from `read_pr_review_records` on `GitHubApiFake` and assert: `draft_readiness` refuses with the lens name for a `defects` record on the head, answers ready for an older-head record, answers ready after a later `clean` record of the same lens, and answers ready with no record. Add a `read_draft` test on `GitHubApiFake` that answers the comments route with a `review_record_comment` of `defects` and asserts `draft.review_records` holds it. Update the fake tests of `read_draft` that assert their requests (`test_read_draft_reads_the_files_from_the_compare_of_the_base_branch_and_head`, `test_an_implement_draft_whose_compare_holds_the_file_limit_is_refused_naming_it`) to answer `GET /repos/<repo>/issues/<number>/comments?per_page=100` with `[]` and to expect that request.
  Verification: `$ uv run pytest -n 4 tests/github/test_review_records.py tests/roadmap/test_roadmap_draft_readiness.py` (the new helper and readiness assertions fail before task 1.2)
- [x] 1.2 Implement the rule and the draft data. In `src/devops_cli/github/review_records.py` add `record_last_write(record)` (moved from `src/devops_cli/github/merge_readiness.py:758-764`) and `open_defect_lenses(summary, head)` as [design.md](design.md#one-per-lens-open-defect-helper-in-review_records) gives, and export both in `__all__`. In `merge_readiness.py` import `record_last_write` and use it in `_judge_defects` in place of `_record_last_write`. In `src/devops_cli/roadmap/implement/implement_pull.py` add `review_records: ReviewRecordsSummary | None = None` to `Draft`, call `read_pr_review_records(repo, number, client=client, head=pull.head_sha)` in `read_draft` and pass the summary to each `Draft` return, and add `_judge_review_records` to `draft_readiness` after `_judge_checks` and before `extra_checks` with the `Answer.REFUSE` reason of [design.md](design.md#draft-carries-the-records-read_draft-fills-them). Add `draft_review_defects` to `src/devops_cli/lang/en/messages.py` beside `draft_unticked_tasks`, then run `uv run devops docs generate`.
  Verification: `$ uv run pytest -n 4 tests/github/test_review_records.py tests/roadmap/test_roadmap_draft_readiness.py`
  Verification: `$ uv run ruff check src/devops_cli/github/review_records.py src/devops_cli/github/merge_readiness.py src/devops_cli/roadmap/implement/implement_pull.py src/devops_cli/lang/en/messages.py tests/github/test_review_records.py tests/roadmap/test_roadmap_draft_readiness.py && uv run mypy src/devops_cli/github/review_records.py src/devops_cli/github/merge_readiness.py src/devops_cli/roadmap/implement/implement_pull.py`
  Verification: `$ uv run devops docs check`

## 2. Behavior: watch row holds the ready step

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/test_roadmap_watch_row.py`. Changes: `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/test_roadmap_watch_row.py`.

- [x] 2.1 Write the failing watch-row tests. Add a test on `GitHubApiFake` that answers the comments route with `review_record_comment(..., head=<head>, verdict=ReviewVerdict.DEFECTS, lens=Persona.CHALLENGER)`, reads `ReviewRecordsSummary` with `read_pr_review_records`, builds a green bot draft `WatchState` with `labels=("verdict/mergeable",)` and `review_records=summary`, and asserts `DueStep.READY` is not in `due_steps(state)`; assert a state with an empty summary still returns `(DueStep.READY,)`. In `tests/roadmap/test_roadmap_watch_row.py` add a `watch_round` test on `GitHubApiFake` for a green bot draft with `verdict/mergeable` and a `defects` record for `HEAD_PASS`: assert `result.marked_ready == ()` and no `gh pr ready` call. Test a record that appears after the read of the row: no comment, and a ready mark of the same head after a later `clean` record. Test that a held head is judged again after a `clean` record, and that a pull request that is ready gets no comments read. Update `_route_draft` and each inline route in that file that reaches the ready path so the comments route answers `[]`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py` (the new defect tests fail before task 2.2)
- [x] 2.2 Implement the watch-row hold. In `src/devops_cli/roadmap/steps/watch.py` add `review_records` to `WatchState` and return `()` at the start of `_ready_steps` when `open_defect_lenses(state.review_records, state.head_sha)` is not empty. In `src/devops_cli/roadmap/watch_row.py` import `read_pr_review_records`, compute `steps = due_steps(state)` in `_evaluate_pull`, and when `DueStep.READY` is in `steps`, read the records for `pr_number` and `head_sha`, replace the state with the summary and recompute `due_steps`; on `(DevOpsCLIError, OSError)` log a warning and remove `DueStep.READY` from `steps`. Use the replaced `state` and `steps` for the rest of the round, as [design.md](design.md#watch-row-reads-records-for-a-ready-candidate) gives.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_watch_draft_staged_rule.py`
  Verification: `$ uv run ruff check src/devops_cli/roadmap/steps/watch.py src/devops_cli/roadmap/watch_row.py tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py && uv run mypy src/devops_cli/roadmap/steps/watch.py src/devops_cli/roadmap/watch_row.py`

- [x] 2.3 Take a record only from an account with write access or from the bot of the Service App, and give no record for a line that cannot be parsed, as [design.md](design.md#only-a-trusted-account-gives-a-record) gives. Add the tests to `tests/github/test_review_records.py` and `tests/commands/test_pr_merge_check.py`.
  Verification: `$ uv run pytest -n 4 tests/github/test_review_records.py tests/commands/test_pr_merge_check.py tests/commands/test_pr_review_record.py tests/commands/test_pr.py`

## 3. Behavior: review step holds the ready mark

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/review.py`, `tests/roadmap/steps/test_roadmap_step_review.py`. Changes: `src/devops_cli/roadmap/steps/review.py`, `tests/roadmap/steps/test_roadmap_step_review.py`.

- [x] 3.1 Write the failing review-step test in `tests/roadmap/steps/test_roadmap_step_review.py` with the `World` helper and `GitHubApiFake`: seed a bot draft delivery that holds `verdict/mergeable`, route `GET /repos/<repo>/issues/<number>/comments?per_page=100` to one `review_record_comment` with `head=HEAD`, `verdict=ReviewVerdict.DEFECTS`, `lens=Persona.CHALLENGER`, and a reviewer author, and run `world.run(pull)` with `FakeJudge(_reply(ReplyVerdict.MERGEABLE))`. Assert `report.result is ReviewResult.JUDGED`, `report.verdict is Verdict.MERGEABLE`, `world.ready == []`, and the pull request stays a draft. Keep the existing mergeable-draft test with no record as the ready case.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py` (the new test fails before task 3.2)
- [x] 3.2 In `write_verdict` (`src/devops_cli/roadmap/steps/review.py:816-861`) import `draft_readiness` from `devops_cli.roadmap.steps.ready` and `Answer` from `devops_cli.roadmap.implement.implement_pull`, ask `draft_readiness(draft)` after `read_ready_draft`, and call `mark_ready` and record `stage.ready` only when the answer is `Answer.READY`. Otherwise log the reason, leave the draft, and set the report action to `leave the draft: <reason>` as [design.md](design.md#review-step-asks-draft_readiness-before-the-mark) gives.
  Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py`
  Verification: `$ uv run ruff check src/devops_cli/roadmap/steps/review.py tests/roadmap/steps/test_roadmap_step_review.py && uv run mypy src/devops_cli/roadmap/steps/review.py`

## 4. Documents

Kind: other. Reads: `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`. Changes: `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`.

- [x] 4.1 Update the sentences that list the reasons `draft_readiness` refuses a draft and the watch-row ready rule in `docs/roadmap/implement.md:45-48` and `docs/ROADMAP_WORKFLOW.md:403`. State that a current-head `defects` review record of an account with write access holds the ready mark, that an older head does not hold it, and that a later `clean` record of the same lens removes the hold. Write the sentences in ASD-STE100.
  Verification: `$ uv run pre-commit run rumdl-check --files docs/roadmap/implement.md docs/ROADMAP_WORKFLOW.md`
  Verification: `$ uv run devops docs check`

## 5. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [x] 5.1 Run the affected test suites and repository checks over the changed tree.
  Verification: `$ uv run pytest -n 4 tests/github/test_review_records.py tests/roadmap/test_roadmap_draft_readiness.py tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/steps/test_roadmap_step_fix_checks.py tests/roadmap/steps/test_roadmap_step_ready.py tests/commands/test_pr.py`
- [x] 5.2 Run the repository lint gate and the strict OpenSpec validation.
  Verification: `$ make lint`
  Verification: `$ openspec validate 11455-keep-a-draft-with-a-defects --strict`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11455-keep-a-draft-with-a-defects`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_draft_readiness.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/steps/test_roadmap_step_review.py` on the merged tree and post in one comment on #11455 the result and the count of passed tests; the tests shall pass.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
