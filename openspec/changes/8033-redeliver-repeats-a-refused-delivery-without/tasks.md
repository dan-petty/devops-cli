# Tasks

## 1. Cap the redelivery attempts of one guid and age it from its first failed entry

Kind: behavior. Reads: `src/devops_cli/config/defaults.py`, `src/devops_cli/github/hook_redelivery.py`, `tests/github/test_hook_redelivery.py`. Changes: `src/devops_cli/config/defaults.py`, `src/devops_cli/github/hook_redelivery.py`, `tests/github/test_hook_redelivery.py`.
Adds: `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS_PER_GUID`

- [x] 1.1 Write the failing tests `tests/github/test_hook_redelivery.py::test_a_guid_at_the_attempt_cap_with_a_newer_failed_entry_gets_no_attempt`, `tests/github/test_hook_redelivery.py::test_a_restart_after_the_row_reached_the_cap_sends_no_attempt_for_the_guid`, `tests/github/test_hook_redelivery.py::test_a_newer_failed_entry_of_a_guid_with_three_attempts_keeps_the_count` and `tests/github/test_hook_redelivery.py::test_a_newer_failed_entry_of_an_old_guid_keeps_the_first_failed_time`
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` fails on the base
- [x] 1.2 Add `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS_PER_GUID = 5` to `src/devops_cli/config/defaults.py`. Add the fields `attempts` and `first_failed_at` to `PendingDelivery` in `src/devops_cli/github/hook_redelivery.py`. Prune a pending entry by its first failed time, or by its delivery time when it holds none. Keep both fields when `_merge_pending` replaces the entry of a guid with a newer failed delivery, and drop the guid when its first failed time is older than the 3-day cutoff. Skip an entry at the cap in `_attempt_order`, and count one attempt after each POST in `_request_attempts`. Write the four new tests in `tests/github/test_hook_redelivery.py`
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` passes

## 2. Clear a page cursor that GitHub refuses

Kind: behavior. Reads: `src/devops_cli/github/hook_redelivery.py`, `tests/github/test_hook_redelivery.py`. Changes: `src/devops_cli/github/hook_redelivery.py`, `tests/github/test_hook_redelivery.py`.
Adds: `_read_backlog_or_reset_cursor`

- [x] 2.1 Write the failing test `tests/github/test_hook_redelivery.py::test_a_list_request_with_a_refused_page_cursor_clears_it_and_reads_the_list_again` for a stored page cursor that GitHub answers with 404
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` fails on the base
- [x] 2.2 Add `_read_backlog_or_reset_cursor` to `src/devops_cli/github/hook_redelivery.py`. It reads the delivery list from the stored page cursor. When GitHub answers 404 for that request, it clears `page_cursor` and `scan_newest`, saves the ledger, and reads the list again from the delivery cursor. It raises the error of a 404 that comes with no stored page cursor. Call it from `redeliver_failed_deliveries`, which keeps its gauge 0 and its return 0 for a 404. Write the new test in `tests/github/test_hook_redelivery.py`
  - Verification: `$ uv run devops ci test tests/github/test_hook_redelivery.py` passes

## 3. Tell the new redelivery rules in the service patterns

Kind: other. Reads: `docs/SERVICE_PATTERNS.md`, `src/devops_cli/github/hook_redelivery.py`. Changes: `docs/SERVICE_PATTERNS.md`.

- [x] 3.1 Edit row `IN6` of `docs/SERVICE_PATTERNS.md`. Say that the row sends at most 5 attempts for one guid across its newer failed deliveries, that it counts the 3-day age of a guid from its first failed entry, and that it clears a page cursor that GitHub answers with 404 and reads the list again in the same round
  - Verification: `$ uv run devops ci docs` passes
- [x] 3.2 Edit `docs/SERVICE_PATTERNS.md`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: The row sends a bounded number of redelivery requests for one GUID, across the newer failed entries of that GUID.
- Group 2: A stored page cursor that GitHub refuses does not stop later rounds.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
