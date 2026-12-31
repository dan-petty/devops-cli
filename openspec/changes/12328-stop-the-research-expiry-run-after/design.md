# Design

## Context

See `proposal.md` for the motivation. `_Run` gives `ServiceManager` the `sleep_func` of both periodic tasks (`tests/server/test_service_research_expiry.py:66-76`). `ServiceManager._repeat` calls `step` and then `await self.sleep_func(seconds)` for each round (`src/devops_cli/server/service.py:420-428`). The race is between the two loops: the wait of one loop can read the counter of the other loop after that counter goes up and before the other loop completes its round. The wait count of a loop is the number of rounds that loop has completed.

## Goals / Non-Goals

**Goals:**

- Stop the run only when both loops have entered the wait after their last round.
- Keep the `expiries` and `probes` counters and the recorded sleeps that the tests assert.
- Keep the 50 ms delay between the count of a round and its log line harmless to the tests of the file.

**Non-Goals:**

- Change product code under `src/`.
- Add a new test of the `_Run` helper.
- Change the periodic tasks of `ServiceManager`.

## Decisions

- Count the waits of each loop in `_Run._sleep`. A wait with `seconds == CONST_SERVICE_RESEARCH_EXPIRY_SECONDS` increments the expiry wait count; a wait with `seconds == CONST_SERVICE_JOB_PROBE_SECONDS` increments the probe wait count. When both wait counts reach `self._runs`, set `self._done`. Return after `await asyncio.sleep(0)` only while the wait count of that loop is below `self._runs`. Await forever after the last wait of a loop until the other loop reaches its last wait.
- Keep `_count_probe` and `_count_expiry` as they are, so the assertions on `(run.probes, run.expiries)` do not change.

## Rejected alternatives

- Keep the stop condition on `expiries` and `probes` and move each increment after the work of its round. Evidence: `ServiceManager._repeat` catches an exception of `step` and still calls `sleep_func(seconds)` (`src/devops_cli/server/service.py:421-428`). A round that raises would not advance its counter, and the stop condition would miss that round. The wait counter counts every finished round, including a round that raised.
- Add a fixed delay or timeout to the helper instead of wait counters. Evidence: the acceptance criterion of #12328 asks the helper to stop when each loop is in the wait after its last round. A fixed delay does not guarantee that the log line is written on a loaded host, and it slows each run of the file.
- Change product code to make the test pass. Evidence: #12328 requires no product code changes, and `docs/TESTING.md` ("Which change gets a test") forbids product code that detects tests.

## Risks / Trade-offs

- [One loop waits forever before the other loop reaches its last wait] → `_Run.go` calls `drain_and_stop` in a `finally` block after `_done` is set (`tests/server/test_service_research_expiry.py:96-101`), which cancels the periodic tasks. The current helper has the same final wait.
- [A wait with another duration reaches `_sleep`] → `_Run` builds `ServiceManager` with no `windows`, so `_start_periodic_tasks` starts only the job-probe and research-expiry tasks (`src/devops_cli/server/service.py:389-412`). `_sleep` keeps the existing behavior of awaiting forever for another wait.

## Open Questions

None.
