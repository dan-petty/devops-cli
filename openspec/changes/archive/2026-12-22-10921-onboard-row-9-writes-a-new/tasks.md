# Tasks

## 1. Row 9 hashes a rendered file with the object format of the repository

Kind: behavior. Reads: `src/devops_cli/github/onboard/template_pr.py`, `src/devops_cli/github/client.py`, `tests/support/github_repository.py`, `tests/github/onboard/test_onboard_rows.py`, `docs/repos/onboard.md`. Changes: `tests/support/github_repository.py`, `tests/github/onboard/test_onboard_rows.py`, `src/devops_cli/github/onboard/template_pr.py`.

- [x] 1.1 In `tests/support/github_repository.py`, add `object_format: str = "sha1"` to `RepositoryState` (`github_repository.py:316`), make `git_blob_sha(text, object_format="sha1")` (`github_repository.py:282-285`) hash with `hashlib.sha256` for `sha256`, and make `_read_tree` (`github_repository.py:931-951`) build each blob entry with `self.object_format`. Add these tests to `tests/github/onboard/test_onboard_rows.py`, with names that hold `sha256`:
  - a SHA-256 repository whose open template pull request holds the rendered files and whose checks passed: a second `--confirm --only 9,10,11` sends no write, the head of `ci/repository-template` does not move, row 10 reads the passed checks, and row 11 marks the pull request ready and starts its merge;
  - a SHA-256 repository whose default branch holds a template file equal to the render: row 9 reports no kept file and writes nothing for that file;
  - a SHA-256 repository whose open template pull request lacks one rendered file: row 9 writes one tree that holds that file only, and a second confirmed run writes no commit;
  - a second `--confirm --only 9` whose answers change their source from `default` to `repository` while the rendered file bytes stay equal: the run sends no write and row 9 reports no template change.
  On the base, the first and third tests fail: `_blob_sha` hashes SHA-1 (`src/devops_cli/github/onboard/template_pr.py:74-77`) and the comparison at `template_pr.py:98` reads the 64-character SHA-256 entry as other text.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k sha256` (fails before 1.2 and passes after)
- [x] 1.2 In `src/devops_cli/github/onboard/template_pr.py:74-107`, change `_blob_sha(text, object_format="sha1")` to hash with `hashlib.sha1` for `sha1` and `hashlib.sha256` for `sha256`, add `_object_format(sha)` that gives `sha256` when the object ID has 64 characters and `sha1` otherwise, and compare `held[path] != _blob_sha(text, _object_format(held[path]))` at `template_pr.py:98`. Update the docstrings of `_blob_sha` and `_file_states` to name the object format of the repository and the folder-or-link case.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k sha256`
  - Verification: `$ uv run mypy src/devops_cli/github/onboard/template_pr.py`

## 2. Row 9 waits for the check runs of the current head with the clock seam

Kind: behavior. Reads: `src/devops_cli/github/onboard/template_pr.py`, `src/devops_cli/core/polling.py`, `src/devops_cli/github/check_verdict.py`, `tests/support/github_repository.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/support/fakes/clock.py`. Changes: `tests/github/onboard/test_onboard_rows.py`, `tests/support/github_repository.py`, `src/devops_cli/github/onboard/template_pr.py`.

- [x] 2.1 In `tests/github/onboard/test_onboard_rows.py`, change the tests of the watch to the poll:
  - `test_row_9_watches_then_reads_every_check_without_required_flag` (`test_onboard_rows.py:2487-2502`): assert at least 2 `gh pr checks --json` calls, and no `--watch` and no `--required` in any call;
  - `test_row_9_waits_on_no_checks_or_watch_timeout` (`test_onboard_rows.py:2520-2538`): drop the `watch-timeout-124` mode; take the `clock` fixture and assert with `check_runs` empty that row 9 is `waiting` and that `clock.monotonic()` reached 900 before the row ended;
  - add a test with the `clock` fixture, with a name that holds `checks`, where the check runs are pending, `clock.after_each_sleep` makes them complete `success` on the first poll, and row 9 is `applied`, row 10 receives the passed check, and row 11 is not `skipped`;
  - add the `clock` fixture to `test_checks_that_do_not_end_leave_the_template_row_waiting` (`test_onboard_rows.py:840-851`) and assert at least 2 `gh pr checks --json` calls.
  On the base, the assertions fail: row 9 starts one `gh pr checks --watch` child (`src/devops_cli/github/onboard/template_pr.py:269-293`) and returns after one read of the checks.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k checks` (fails before 2.2 and passes after)
- [x] 2.2 In `src/devops_cli/github/onboard/template_pr.py:269-293`, replace the `gh pr checks --watch` call in `_watch_and_read_checks` with `poll` from `src/devops_cli/core/polling.py:60-93`: `read=lambda: read_pr_checks(number, repo)`, `done=lambda summary: summary.exit_code != 8`, `interval=_CHECKS_WATCH_INTERVAL_SECONDS`, `timeout=_CHECKS_WAIT_SECONDS`, `on_timeout=lambda last: last`. A `wait` of false keeps one `read_pr_checks` read with no poll. Return `CheckVerdictSummary`, not `None`. Delete `_EXIT_TIMEOUT` (`template_pr.py:67`), the `summary is None` branch of `_checks_row` (`template_pr.py:398-406`), and the `--watch` process answer `_pr_checks_watch` in `tests/support/github_repository.py:1179-1187` with its `processes.answer` registration. Update the docstrings of `_watch_and_read_checks` and `_checks_row` and the imports of `template_pr.py` (`from devops_cli.core import polling` or the module import that reads the clock seam).
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py`
  - Verification: `$ uv run mypy src/devops_cli/github/onboard/template_pr.py`
  - Verification: `$ ! git grep -n -e '"--watch"' -e '_EXIT_TIMEOUT' -e '_pr_checks_watch' -e 'timed out waiting for checks' -- src/devops_cli/github/onboard/template_pr.py tests/support/github_repository.py tests/github/onboard/`

## 3. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [x] 3.1 Run the row 9 tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10921-onboard-row-9-writes-a-new --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10921-onboard-row-9-writes-a-new` after every task is ticked and the checks pass.
- Pending an agent: after the release, run `uv run devops repos onboard <owner>/<name> --confirm --only 9,10,11` twice on a repository with the SHA-256 object format whose open template pull request holds the rendered files and passed its checks, and post in one comment on #10921 the head of the branch `ci/repository-template` before and after with the states of rows 9, 10 and 11: the head does not move, row 9 reports the passed checks, and rows 10 and 11 are not `skipped`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
