# Proposal

## Why

Issue #12328: `tests/server/test_service_research_expiry.py::test_an_unavailable_qdrant_is_logged_at_error_and_stops_no_other_work` fails at times. The helper `_Run._sleep` stops the run when the round counters `expiries` or `probes` reach `runs` (`tests/server/test_service_research_expiry.py:85-94`). The counters go up at the start of a round (`tests/server/test_service_research_expiry.py:78-83`), before the work of that round ends. The wait of the probe loop after its last round can therefore set `_Run._done` while the expiry loop is still in its last round, before its error log line is written. The first test of the file uses the same helper and has the same race. The required check `Tests & Coverage` failed this way on 2026-12-31.

## What Changes

- In `tests/server/test_service_research_expiry.py`, count the waits of the two loops (`CONST_SERVICE_RESEARCH_EXPIRY_SECONDS` and `CONST_SERVICE_JOB_PROBE_SECONDS`) in `_Run._sleep`, and set `_Run._done` only when both loops are in the wait after their last round.
- Keep the `expiries` and `probes` round counters for the assertions of the tests.
- Change no product code.
- Add no test. The edit changes only a test helper, and `docs/TESTING.md` ("Which change gets a test") excludes test-only edits and helpers that only tests use. The proof is the existing test file and a repeatable check with a 50 ms delay.
- Set `skip_specs: true` in `.openspec.yaml` because the change alters no behavior that a consumer observes (test-only edit).
- This change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- `tests/server/test_service_research_expiry.py`: the `_Run` test helper and its `_sleep` method.
- No path under `src/`, no API, no dependency and no system change.
- The tests of the file keep the same result on a loaded host.

## Feasibility

**Premise verdict:** holds

The premise is confirmed against the checkout. `tests/server/test_service_research_expiry.py:78-94` shows that `_count_expiry` increments `expiries` before it calls `_expire()`, and that `_sleep` sets `_done` from the `expiries` and `probes` counters. `src/devops_cli/server/service.py:420-428` shows that `_repeat` calls the step and then `sleep_func(seconds)` for each round, so each wait of a loop is the boundary after a finished round. `src/devops_cli/server/service.py:389-412` starts the job-probe and research-expiry tasks with that same `sleep_func`. The two tests in the issue use `_Run` (`tests/server/test_service_research_expiry.py:104-137`). On 2026-12-31, `uv run pytest -q tests/server/test_service_research_expiry.py` passes 8 tests in the checkout.

## Existing Tool Considered

No open, maintained tool or library covers this need. The alternatives check of #12328 records the verdict `none` and no tool. The change edits the existing test helper; the written cost is about 500 tokens to build, keep and fix this test code, and less than 1 hour of elapsed time.

Internal code that the change deletes: the counter-limit stop condition in `_Run._sleep` (`tests/server/test_service_research_expiry.py:87-93`). No product code is deleted.
