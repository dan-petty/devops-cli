# Tasks

## 1. Stop the run at the final waits

Kind: other.

- [ ] 1.1 In `tests/server/test_service_research_expiry.py`, add wait counters to `_Run`, change `_Run._sleep` to count waits with `CONST_SERVICE_RESEARCH_EXPIRY_SECONDS` and `CONST_SERVICE_JOB_PROBE_SECONDS`, set `_Run._done` only when both wait counters reach `self._runs`, keep `expiries` and `probes` for the assertions, and update the class docstring.
  Verification: `$ uv run pytest -n 4 tests/server/test_service_research_expiry.py`
- [ ] 1.2 Run a repeatable check with a 50 ms delay: temporarily add `await asyncio.sleep(0.05)` after `self.expiries += 1` in `_Run._count_expiry`, run `uv run pytest -n 4 tests/server/test_service_research_expiry.py`, and remove the temporary line after the run passes.
  Verification: `$ uv run pytest -n 4 tests/server/test_service_research_expiry.py`
- [ ] 1.3 Confirm that no product code changed and that the branch changes only the test helper and the change folder.
  Verification: `$ git diff --name-only origin/main -- src/` (the command prints no path)

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/server/test_service_research_expiry.py` after the merge and post one comment on #12328 that the file passes.
