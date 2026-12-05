# Proposal: #8159

## Why
The `watch` row judges only the latest run of each check name in the GraphQL rollup (`_latest_contexts`) and on the REST read (`read_check_runs`), while `devops pr evidence` passes `keep_passed` so a newer skipped run of `Fail-to-Pass Check` does not hide an earlier passing run of the same check. As a result, a skipped workflow run after a passed run makes `watch` judge the check as skipped rather than passed.

## What Changes
- Pass the names of check runs that hold a passed bucket (computed via `_resolve_bucket`) as `keep_passed` in `_latest_contexts` (`src/devops_cli/roadmap/watch_row.py`), and pass each CheckRun's `status` and `conclusion` to `latest_run_of_each_check`.
- Pass `keep_passed=(CONST_FAIL_TO_PASS_CHECK_NAME,)` to `read_check_runs` in `_process_rest_pulls` (`src/devops_cli/roadmap/watch_row.py`).
- Add unit tests in `tests/roadmap/test_roadmap_watch_row.py` covering GraphQL and REST skipped-after-passed, failure-after-passed, and skipped-only cases.

## Capabilities
- `roadmap-watch-row`: Keep passed check runs when a newer run of the same check is skipped in both GraphQL and REST check selection.

## Impact
- `src/devops_cli/roadmap/watch_row.py`
- `tests/roadmap/test_roadmap_watch_row.py`

## Feasibility
Confirmed in `src/devops_cli/roadmap/watch_row.py`: `_latest_contexts` calls `latest_run_of_each_check(runs)` with default `keep_passed=()` and omits `status`/`conclusion` from `runs`, and `_process_rest_pulls` calls `read_check_runs(owner, name, pull_status.head_sha)` with no `keep_passed`, while `src/devops_cli/github/pr_evidence.py` already passes `keep_passed=(CONST_FAIL_TO_PASS_CHECK_NAME,)` to `read_check_runs`.

## Existing Tool Considered
No open external library covers internal check-run selection for this repository; `latest_run_of_each_check` and `read_check_runs` in `src/devops_cli/github/check_verdict.py` already implement `keep_passed`. Build cost is minimal (small edit in `watch_row.py` and targeted tests).
