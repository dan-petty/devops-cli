# Proposal: #12264

## Why

The required check `Tests & Coverage` failed on `main` at commit `2108686` because `tests/commands/test_brain_endpoint_visibility.py::test_a_private_session_reads_its_repository_and_the_owner_scope` observed `[]` instead of the four entries `entry:own-private`, `entry:own-public`, `entry:owner-private` and `entry:owner-public`. The test is right and the product is right: the fake endpoint fixture runs each server tool command with `CliRunner().invoke` in the test process (`tests/commands/test_brain_endpoint_visibility.py:117-134`), and each client call ends at `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)` (`src/devops_cli/roadmap/brain_client.py:236`), a limit of 10.0 s (`src/devops_cli/config/defaults.py:1228`). On a loaded host the in-process command can exceed 10 s, `_endpoint_search` takes its outage fallback to the empty local tier (`src/devops_cli/roadmap/brain_remote.py:214-216`), and the test sees `[]` with no product fault. The merged change in `openspec/changes/archive/2026-12-28-11964-keep-the-memory-push-tests-off/` fixed this same harness fault for `tests/commands/test_brain_memory_push.py`; the shared endpoint fixture still has the limit.

The issue's proposed design says to fix product code that selects entries. That premise is wrong: the probe in `## Feasibility` reproduces the exact `assert [] == [('entry:own-...r', 'public')]` failure by delaying the fake endpoint 10.5 s, and the same test passes with a 60 s test timeout. The 10 s client limit and the local fallback are the behavior that `openspec/specs/project-brain/service/spec.md:342` requires.

## What Changes

- In `tests/support/fakes/brain_endpoint.py`, add `_CLIENT_TIMEOUT_SECONDS: Final = 60.0` and set `brain_client.DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` to that value in the `brain_endpoint` fixture through the existing `monkeypatch`. `monkeypatch` restores the production value after each test.
- Cover every test that requests the `brain_endpoint` fixture through that one shared fixture: `grep -rnE "brain_endpoint[[:space:]]*:|usefixtures\([^)]*brain_endpoint" tests --include="*.py"` gives 127 references in 9 test files. The client timeout test at `tests/roadmap/test_brain_client.py:229` sets its own 0.05 s value in the test body and keeps it; `tests/commands/test_brain_memory_push.py:50-57` already sets the same 60 s value.
- No production code, document, setting, manifest or dependency changes. No new test of the fixture: this is a test-only edit, and the proof is the temporary 10.5 s delay probe and the existing test runs.
- Fits one pull request.

The repository records test-harness limits in capabilities (`openspec/specs/test-brain-memory-push/spec.md`, `openspec/specs/test-real-sleep-budget/spec.md`), so this change adds the capability `test-brain-endpoint`. The rules of `openspec/config.yaml` say that a test-only change sets `skip_specs: true`, but `openspec validate --strict` then prints an INFO line, which this job refuses. The change has no consumer-observable behavior change, and the spec delta holds only the test-harness requirement.

## Capabilities

### New Capabilities

- `test-brain-endpoint`: how tests that request the fake brain endpoint fixture stay off the real 10 s brain client timeout, while a client timeout test keeps its own limit and the production default stays 10 s.

### Modified Capabilities

None.

## Impact

- Changed: `tests/support/fakes/brain_endpoint.py`.
- Unchanged: `src/`, `tests/commands/test_brain_endpoint_visibility.py`, `tests/commands/test_brain_memory_push.py`, documents, settings, `DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS` (10.0 s), `DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS` (8.0 s), dependencies.
- Set census: 127 `brain_endpoint` fixture references in 9 test files from the grep in `What Changes`. Each test gets the 60 s value from the shared fixture; the client limit test overrides it to 0.05 s in its test body; the memory push file sets the same 60 s value in its own fixture.
- No path under `src/` changes.

## Feasibility

**Premise verdict:** holds

- Base test passes alone on this checkout: `uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py::test_a_private_session_reads_its_repository_and_the_owner_scope --durations=5 -q` gives `1 passed in 4.12s`, with a 1.07 s call. The failure is intermittent under host load, not a missing product path.
- Exact incident failure reproduced with a temporary `threading.Event().wait(10.5)` at the start of `run` in the `endpoint` fixture of `tests/commands/test_brain_endpoint_visibility.py:132-134`: `uv run pytest -n 0 tests/commands/test_brain_endpoint_visibility.py::test_a_private_session_reads_its_repository_and_the_owner_scope -q` gives `1 failed in 15.54s` with `AssertionError: assert [] == [('entry:own-...r', 'public')]` and `Right contains 4 more items, first extra item: ('entry:own-private', 'acme/widgets', 'private')`. The probe shifts line 177 to line 179 in the temporary file.
- Same 10.5 s probe with the proposed fixture change applied in a temporary edit: `1 passed in 14.99s`. The probe lines and the fixture edit were reverted; `git status --short` was empty.
- Cause in source: `tests/commands/test_brain_endpoint_visibility.py:117-119` runs the server command with `CliRunner().invoke` in the test process; `src/devops_cli/roadmap/brain_client.py:236` wraps the call in `asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS)`; `src/devops_cli/config/defaults.py:1228` gives 10.0 s; `src/devops_cli/roadmap/brain_remote.py:214-216` turns an outage into `_local_search(key)`, which is empty after `reset_local_searches()`. `src/devops_cli/roadmap/brain_client.py:293-318` maps the timeout to `BrainEndpointUnavailableError`, and the `_brain` helper asserts only exit status 0, so the empty fallback reaches line 177.
- `openspec/specs/project-brain/service/spec.md:342` requires one call to take at most 10 s, which is longer than the 8 s `roadmap.brain.server_budget_seconds`. The product limit is correct.
- Existing client limit tests pass on base: `uv run pytest -n 0 tests/roadmap/test_brain_client.py -k "limit" -q` gives `2 passed, 41 deselected in 3.16s`.
- The same class of fix is merged in `openspec/changes/archive/2026-12-28-11964-keep-the-memory-push-tests-off/proposal.md` and commit `cf2514d47`, which sets `_CLIENT_TIMEOUT_SECONDS = 60.0` in `tests/commands/test_brain_memory_push.py:44-57`.

## Existing Tool Considered

The alternatives check in the issue body recorded no open tool for a red CI test of the project's own brain endpoint test. No open tool covers a test-harness timing fixture. The repository's time fakes do not fit: ADR 0056 (`docs/adr/0056-tests-double-edges-and-ratchet-programs.md`) rejects freezegun because its frozen monotonic clock hangs asyncio and tenacity waits, and the recorded probe of `tests/support/fakes/clock.py:110-126` in `openspec/changes/archive/2026-12-28-11964-keep-the-memory-push-tests-off/design.md` shows time-machine moved `asyncio` loop time by 0.0004 s, so it does not move the `asyncio.timeout` deadline. Cost to build and keep: about 1,000 tokens and 10 minutes for one constant and one `monkeypatch.setattr` line. Internal code deleted: none; no file under `src/` changes.
