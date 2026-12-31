# Design

## Context

See `proposal.md` - Why. `_negotiated` wraps the client call in `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)` (`src/devops_cli/roadmap/brain_client.py:236`), a limit of 10.0 s (`src/devops_cli/config/defaults.py:1228`), and the server budget is 8.0 s (`src/devops_cli/config/defaults.py:1214`). The fake endpoint fixture (`tests/support/fakes/brain_endpoint.py:90-107`) builds the real endpoint app and its tests run each server tool command with `CliRunner().invoke` in the test process (`tests/commands/test_brain_endpoint_visibility.py:117-134`). Each call therefore pays the host load. Above 10 s `_send` raises `BrainEndpointUnavailableError` (`src/devops_cli/roadmap/brain_client.py:293-318`), `_endpoint_search` returns `_local_search(key)` (`src/devops_cli/roadmap/brain_remote.py:214-216`), and the search gives no entries because the local tier is empty.

The fake endpoint fixture is shared by 9 test files with 127 fixture references (`grep -rnE "brain_endpoint[[:space:]]*:|usefixtures\([^)]*brain_endpoint" tests --include="*.py"`). `tests/commands/test_brain_endpoint_visibility.py:177` is one of them. The client timeout test at `tests/roadmap/test_brain_client.py:216-235` sets its own 0.05 s value in the test body, after the fixture runs, and `test_the_client_limit_is_longer_than_the_budget_of_the_server` at `:238-247` reads `devops_cli.config.defaults` directly. `tests/commands/test_brain_memory_push.py:50-57` already sets the same 60 s value through its own autouse fixture.

## Goals / Non-Goals

**Goals:**

- Every test that requests the `brain_endpoint` fixture has `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` set to 60 s for that test.
- The production default stays 10.0 s; the spec limit in `openspec/specs/project-brain/service/spec.md:342` stays correct.
- A test that checks the client timeout keeps its own limit and still proves the timeout check.

**Non-Goals:**

- Change `src/devops_cli/roadmap/brain_client.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/roadmap/brain_remote.py`, the endpoint app or the fake endpoint transport.
- Change `tests/commands/test_brain_memory_push.py`, the memory push fixture or the push time-limit tests.
- Add a new test of the fixture, a pytest marker, a skip or an xfail.

## Decisions

### D1: Set the 60 s timeout in the shared `brain_endpoint` fixture

In `tests/support/fakes/brain_endpoint.py`, add `_CLIENT_TIMEOUT_SECONDS: Final = 60.0` beside the token constants and, in the `brain_endpoint` fixture after the three `monkeypatch.setenv` calls at lines 103-105, import `devops_cli.roadmap.brain_client` and call:

```python
monkeypatch.setattr(
    brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS", _CLIENT_TIMEOUT_SECONDS
)
```

`_negotiated` reads the module global at call time (`src/devops_cli/roadmap/brain_client.py:236`), and `brain_endpoint` already depends on `monkeypatch` (`tests/support/fakes/brain_endpoint.py:95`). `monkeypatch` restores 10.0 s at teardown, so no other test sees 60 s. 60 s is above the 10.5 s probe delay, leaves room for a loaded host, and stays below the 600 s pytest-timeout hang bound (`pyproject.toml:309`). One seam covers all 9 test files instead of one file at a time.

### D2: Keep the client timeout proof and production limit untouched

`tests/roadmap/test_brain_client.py:226-229` sets 0.05 s in the test body after the fixture runs, so the fixture's value does not weaken `test_a_server_that_never_answers_ends_at_the_limit_of_the_client`. `test_the_client_limit_is_longer_than_the_budget_of_the_server` reads `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` from `devops_cli.config.defaults`, not the patched module attribute, so it still reads 10.0 s. Existing memory push tests set the same 60 s in their own autouse fixture (`tests/commands/test_brain_memory_push.py:50-57`), so the shared fixture does not change their value.

### D3: No new test of the fixture

The change alters no behavior of the product; the fault is the test harness on a loaded host. `docs/TESTING.md`, section "Which change gets a test", gives no test to a test-only edit. The proof is the temporary 10.5 s delay probe in the `endpoint` fixture plus the existing test runs: base gives `1 failed in 15.54s` on `assert [] == [('entry:own-...r', 'public')]`, and with the fixture change it gives `1 passed in 14.99s`.

## Rejected alternatives

- **Fix product code or raise the production client timeout.** `openspec/specs/project-brain/service/spec.md:342` requires one call to take at most 10 s, and the server budget is 8.0 s (`src/devops_cli/config/defaults.py:1214`). The 10.5 s probe with the fixture change shows the product returns all four entries without a code change; the product limit is correct.
- **Add the 60 s fixture only to `tests/commands/test_brain_endpoint_visibility.py`.** The same in-process harness is in the shared fixture, and the census gives 127 fixture references in 9 test files; a per-file fix leaves the other files with the same host-load fault. The shared fixture still uses two lines and one constant.
- **Move the asyncio deadline with a clock fake.** Freezegun is rejected by ADR 0056 (`docs/adr/0056-tests-double-edges-and-ratchet-programs.md`) because its frozen monotonic clock hangs asyncio and tenacity waits; the recorded probe of `tests/support/fakes/clock.py:110-126` shows time-machine moved `asyncio` loop time by 0.0004 s, so it did not move the deadline.
- **Skip or xfail the failing test.** `AGENTS.md:11` forbids lowering a threshold, and the test asserts the documented behavior of a private session read.
- **Keep the memory push fixture as the only timeout fixture.** The incident is in `tests/commands/test_brain_endpoint_visibility.py`, which does not request that file's fixture; the shared fixture is the cause-level seam.

## Risks / Trade-offs

- A genuinely hung endpoint call in these tests now waits up to 60 s before the outage fallback. → The 600 s per-test hang bound (`pyproject.toml:309`) still ends a stuck run, and 60 s is above the 10.5 s probe with room for host load.
- A future test that requests `brain_endpoint` and checks the default 10 s limit could inherit 60 s. → A timeout test sets its own value in the test body, as `tests/roadmap/test_brain_client.py:229` does; the client-limit test run verifies that override still wins.
- The shared fixture changes the timeout for 9 test files. → All 127 references are test-only calls through the same fake endpoint, and the value is restored by `monkeypatch` after each test.

## Open Questions

None.
