# Tasks

## 1. Keep the passed run of a named check in the latest-run filter

Kind: behavior. Reads: `src/devops_cli/github/check_verdict.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/watch_row.py`, `tests/github/test_pr_check_verdict.py`, `tests/support/github_repository.py`, `tests/commands/test_pr_dry_run.py`, `tests/github/test_merge_readiness.py`, `tests/github/test_pr_evidence.py`, `tests/release/test_release_merge_guards.py`, `tests/roadmap/implement/test_roadmap_implement_selection.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/steps/test_roadmap_step_review.py`, `tests/roadmap/steps/test_roadmap_step_watch.py`, `tests/roadmap/test_roadmap_draft_readiness.py`, `tests/roadmap/test_roadmap_plan_check.py`. Changes: `src/devops_cli/github/check_verdict.py`, `tests/github/test_pr_check_verdict.py`.

- [ ] 1.1 Add `test_a_named_check_keeps_its_passed_run_over_a_newer_skipped_run` to `tests/github/test_pr_check_verdict.py`, and give `_run` the keyword `name` with the default `Fail-to-Pass Check`. The test routes a passed `Fail-to-Pass Check` run at `_EARLY`, a newer skipped run of it at `_LATE`, a passed `Lint` run at `_EARLY` and a newer skipped `Lint` run at `_LATE`. It calls `read_check_runs("owner", "repo", "sha5383", keep_passed=("Fail-to-Pass Check",))` and asserts `[(item.name, item.bucket) for item in verdict.items] == [("Fail-to-Pass Check", CheckBucket.PASS), ("Lint", CheckBucket.SKIPPING)]`. It delivers the scenarios `A named check keeps its passed run over a newer skipped run` and `A newer skipped run of an unnamed check stays`
  - Verification: `$ uv run devops ci test tests/github/test_pr_check_verdict.py` fails on the base
- [ ] 1.2 In `src/devops_cli/github/check_verdict.py`, import `Collection` from `collections.abc`. Give `latest_run_of_each_check` the keyword-only parameter `keep_passed: Collection[str] = ()`. Build the set of checks of a named run whose bucket is `CheckBucket.PASS`, and drop each run of a named check whose bucket is `CheckBucket.SKIPPING` when that check is in the set; map a raw run to its bucket with the existing `_check_run_dict_to_item`. Apply the latest-time rule to the runs that stay. Give `_fetch_check_runs_from_rest` and `read_check_runs` the same keyword-only parameter with the default `()` and pass it to the filter
  - Verification: `$ uv run devops ci test tests/github/test_pr_check_verdict.py` passes

## 2. Name the fail-to-pass check when the evidence reads the head

Kind: behavior. Reads: `src/devops_cli/github/pr_evidence.py`, `src/devops_cli/github/check_verdict.py`, `src/devops_cli/config/constants.py`, `tests/github/test_pr_evidence.py`, `tests/commands/test_pr_evidence.py`. Changes: `src/devops_cli/github/pr_evidence.py`, `tests/github/test_pr_evidence.py`.

- [ ] 2.1 Add three tests to `tests/github/test_pr_evidence.py`, and give `_check_run` the keyword `started_at` with the default `None`. `test_a_fix_keeps_the_fail_to_pass_line_after_a_body_edit_skips_the_check` builds `_Pull` with the title `fix(pr): repair a thing`, routes a passed `Fail-to-Pass Check` run that started at `2026-11-13T04:32:51Z` and a newer skipped run of it that started at `2026-11-13T06:41:35Z`, calls `publish_pr_evidence` and asserts the line `Fail-to-pass run: https://example.com/run/1` and no line `Skipped check: Fail-to-Pass Check`. `test_a_newer_failed_run_hides_the_passed_run` routes a newer failed run instead and asserts no `Fail-to-pass run` line and the row `| Fail-to-Pass Check | failure |`. `test_an_unnamed_check_keeps_its_newer_skipped_run` routes a passed and a newer skipped `Lint` run and asserts the row `| Lint | skipped |` and the line `Skipped check: Lint`. They deliver the scenarios `A body edit skips the fail-to-pass check after a passed replay` and `A newer failed run hides the passed run`
  - Verification: `$ uv run devops ci test tests/github/test_pr_evidence.py` fails on the base
- [ ] 2.2 In `src/devops_cli/github/pr_evidence.py`, pass `keep_passed=(CONST_FAIL_TO_PASS_CHECK_NAME,)` to the `read_check_runs` call of `publish_pr_evidence`. Leave `build_pr_evidence_comment` unchanged: it already adds the line from a passed item of the constant
  - Verification: `$ uv run devops ci test tests/github/test_pr_evidence.py` passes

## Criteria

- Group 2: A test gives one head with a successful `Fail-to-Pass Check` and a newer skipped run of it. The comment holds the line `Fail-to-pass run` with the link of the successful run.
- Group 1: The rule of #5383 for each other check stays.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
