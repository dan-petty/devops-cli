# Tasks

## 1. Behavior: the readiness verdict carries the review records

- [x] 1.1 Write failing tests in `tests/github/test_merge_readiness.py`: the verdict holds the summary that the reader returned, the reader runs once, and the field is `None` after a read error and after a payload with no head commit.
  - Verification: `$ uv run pytest -n 4 tests/github/test_merge_readiness.py -k review_records`
- [x] 1.2 Add `MergeReadiness.review_records` and set it in `_judge_defects` from its one read.
  - Verification: `$ uv run pytest -n 4 tests/github/test_merge_readiness.py -k "review_records or defect"`

## 2. Behavior: the criterion `review_lenses` and the lenses line

- [ ] 2.1 Write failing tests in `tests/github/test_merge_check_lenses.py` for `evaluate_merge_check`: two distinct clean lenses pass, two clean records of one lens fail and name the lens, no clean record fails with `0 clean lenses`, a record of an older commit does not count, a `defects` record does not count, a missing summary fails closed with `read_error` and `lenses: unknown`, and `only_read_errors` is true when only this criterion fails.
  - Verification: `$ uv run pytest -n 4 tests/github/test_merge_check_lenses.py`
- [ ] 2.2 Add the criterion `review_lenses` and `MergeCheckReport.lenses_line` to `src/devops_cli/github/merge_check.py`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_merge_check_lenses.py`

## 3. Behavior: `devops pr merge-check` prints the lenses line

- [ ] 3.1 Update and add failing tests in `tests/commands/test_pr_merge_check.py` on the GitHub fakes: each criterion line plus the line `lenses: devsecops=1 qa=1` for two clean records, the record of an older commit not counted, one `GET` of the issue comments, and the exit codes.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_merge_check.py`
- [ ] 3.2 Print `report.lenses_line` after the criterion lines in `src/devops_cli/commands/pr.py`, and name the criterion and the line in the help text.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_merge_check.py tests/commands/test_pr_dry_run.py`

## 4. Documents

- [ ] 4.1 Regenerate `docs/commands/pr.md` and `docs/CLI_REFERENCE.md`, and check the documents.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Post-merge checks

- Pending an agent: run `uv run devops pr merge-check <number>` on one open pull request that has two clean review records from two lenses, and post one comment on #9906 with its `PASS review_lenses` line and its `lenses:` line.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
