# Tasks: #8977

## 1. The paged read of the Loki client (behavior)

- [x] 1.1 Write the failing test module `tests/k8s/test_loki_window_pages.py`. Serve the pages with `web.serve`, read the parameters of each request from `web.sent`, and assert: a full first page and a short second page give 2 requests whose second `end` is the oldest timestamp of the first page plus 1 ns, and each entry is returned one time; a second page that holds one more entry with the oldest timestamp of the first page gives that entry; a second page that holds only entries already returned stops the read after 2 requests; each request holds `limit` 5000 and `direction` `BACKWARD`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_loki_window_pages.py`
- [x] 1.2 Add `CONST_LOKI_PAGE_LIMIT: Final[int] = 5000` to `src/devops_cli/config/constants.py` beside `CONST_GITHUB_DEFAULT_PAGE_SIZE`, and add `read_loki_window` and `_to_ns` to `src/devops_cli/k8s/logql.py` with the signature and the page rule of `design.md`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_loki_window_pages.py`

## 2. The window of the usage-error read and its plan (behavior)

- [x] 2.1 Write the failing tests in `tests/telemetry/test_usage_error_report.py`: the fixed ISO window gives `start` `1795132800000000000`, `end` `1795824000000000001` and no `since` parameter; `--since 7d` with `--until 2026-11-20T00:00:00Z` gives `start` `1794528000000000000`; a first page of 5,000 entries and a second page of 1 entry give 2 requests, a second `end` equal to the oldest timestamp of the first page plus 1 ns, and a `total_records` that counts each entry one time; `--limit 6000` gives a `limit` of 5000 in each request; the dry run of `--since 7d --until 2026-11-20T00:00:00Z` holds `2026-11-13T00:00:00` and `2026-11-20T00:00:00` and no `since=7d`. Extend the fake of `test_loki_source_queries_once_filters_locally_and_dry_run_sends_zero` to assert the parameters of the request.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_usage_error_report.py`
- [x] 2.2 Change `src/devops_cli/telemetry/usage_error_report.py`: `parse_usage_window` returns `(since_dt, until_dt)`; `_stream_loki_entries(*, loki_url, since_dt, until_dt)` reads through `read_loki_window` with `end_inclusive=True`; `build_usage_error_report` loses `loki_limit`; delete `DEFAULT_USAGE_ERRORS_LOKI_LIMIT`, its `__all__` entry and the `math` import.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_usage_error_report.py`
- [x] 2.3 Change `src/devops_cli/telemetry/telemetry_plans.py` and `src/devops_cli/commands/telemetry.py`: `plan_telemetry_usage_errors` takes `start` and `end` and prints them with the page size in place of `since`; the command passes `since_dt` and `until_dt` and drops `max(limit, DEFAULT_USAGE_ERRORS_LOKI_LIMIT)` from the plan and from the report call.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_usage_error_report.py tests/commands/test_telemetry_cmd.py`
- [x] 2.4 Pass `parse_usage_window(DEFAULT_USAGE_ERRORS_SINCE, now=now)` to the plan call at `src/devops_cli/roadmap/steps/usage_errors.py:230`, pass `parse_usage_window(DEFAULT_USAGE_ERRORS_SINCE)` at `:182`, and delete the unused import `DEFAULT_USAGE_ERRORS_LIMIT`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_usage_errors.py tests/roadmap/steps/test_roadmap_step_usage_errors.py`

## 3. The result-line reader through the helper (behavior)

- [x] 3.1 Write the failing test in `tests/roadmap/test_version_compare.py`. The fake Loki returns only the entries with `start` not later than the timestamp and the timestamp below `end`; it serves a full first page and a second page that holds one more entry with the oldest timestamp of the first page. `read_result_lines` returns that entry.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_version_compare.py`
- [x] 3.2 Replace the page loop of `read_result_lines` with `read_loki_window`, delete `_to_ns` and the `execute_loki_query` import of `src/devops_cli/roadmap/version_compare.py`, and use `CONST_LOKI_PAGE_LIMIT` in place of `_LOKI_PAGE_LIMIT`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_version_compare.py`
- [x] 3.3 Confirm that neither reader calls the Loki client directly.
  - Verification: `! git grep -n "execute_loki_query" src/devops_cli/roadmap/version_compare.py src/devops_cli/telemetry/usage_error_report.py`
- [x] 3.4 Run the two test modules of the change together.
  - Verification: `$ uv run pytest tests/telemetry/test_usage_error_report.py tests/roadmap/test_version_compare.py -q`

## 4. The change folder (documents)

- [x] 4.1 Validate the change folder against the specs of the repository.
  - Verification: `$ uv run devops openspec validate 8977-read-the-whole-since-until-window --strict`

## Workflow follow-up

- Pending an agent: after the merge, run `DEVOPS_CLI_LOKI_URL=http://192.0.2.10:3100 uv run devops telemetry usage-errors --source loki --since 7d --until 2026-11-20T00:00:00Z --dry-run` on `main` and post the plan line in one comment on #8977; the plan holds `start=2026-11-13T00:00:00Z`, `end=2026-11-20T00:00:00Z` and `limit=5000`, and holds no `since=7d`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
